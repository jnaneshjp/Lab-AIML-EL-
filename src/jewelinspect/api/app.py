"""HTTP routes of JewelInspect (``python -m jewelinspect serve``).

Every route is a thin wrapper: check the input, call the existing package, return a typed answer. Routes are
plain ``def`` functions, so FastAPI runs them in worker threads and a slow inspection does not freeze the app.
Long jobs answer with Server-Sent Events (text/event-stream), one JSON message per step.
"""

from __future__ import annotations

import logging
import mimetypes
import queue
import re
import tempfile
import threading
import zipfile
from collections.abc import Callable, Iterator
from datetime import datetime
from pathlib import Path
from typing import Annotated

import numpy as np
import pandas as pd
import yaml
from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response, StreamingResponse
from pydantic import BaseModel, ValidationError

from jewelinspect import __version__
from jewelinspect.api import evidence
from jewelinspect.api import models as m
from jewelinspect.api.analytics import analytics, review_stats
from jewelinspect.api.engine import Engine, Run, decode
from jewelinspect.api.pictures import data_url
from jewelinspect.config import get_paths
from jewelinspect.designs.spec_io import list_design_ids, load_spec
from jewelinspect.policy import apply_overrides, load_policy, policy_path
from jewelinspect.schemas import DataSource, Decision, Policy, ReviewRecord
from jewelinspect.store import db
from jewelinspect.synth.demo_cases import cases_dir, load_cases

log = logging.getLogger(__name__)
MAX_FILE_MB = 25
MAX_BATCH = 200
IMAGE_TYPES = (".jpg", ".jpeg", ".png", ".bmp")

# docs_url off: FastAPI's interactive docs load scripts from the internet, and the demo must stay offline
app = FastAPI(title="JewelInspect API", version=__version__, docs_url=None, redoc_url=None)
engine = Engine()


# --- helpers ---------------------------------------------------------------------------------
@app.exception_handler(Exception)
def friendly_error(request: Request, exc: Exception) -> JSONResponse:
    """The details go to the log; the screen gets a sentence, never a stack trace."""
    log.exception("%s %s failed", request.method, request.url.path, exc_info=exc)
    return JSONResponse({"detail": "Something went wrong on the server. Please try again."}, status_code=500)


def sse(events: Iterator[tuple[str, BaseModel]]) -> StreamingResponse:
    """Send (event name, model) pairs as Server-Sent Events; a failure becomes an ``error`` event."""
    def lines() -> Iterator[str]:
        try:
            for name, data in events:
                yield f"event: {name}\ndata: {data.model_dump_json()}\n\n"
        except Exception:  # the answer has already started, so the status code can no longer say "failed"
            log.exception("stream failed")
            error = m.StreamError(detail="The run stopped because of an error. Please try again.")
            yield f"event: error\ndata: {error.model_dump_json()}\n\n"
    return StreamingResponse(lines(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


def from_worker(work: Callable[[Callable[[str, BaseModel], None]], None]) -> Iterator[tuple[str, BaseModel]]:
    """Run ``work(send)`` in a thread and yield what it sends, for code that reports progress through a callback."""
    inbox: queue.Queue = queue.Queue()

    def run() -> None:
        try:
            work(lambda name, data: inbox.put((name, data)))
            inbox.put(None)
        except Exception as exc:  # handed over so that ``sse`` can report it
            inbox.put(exc)

    threading.Thread(target=run, daemon=True).start()
    while (item := inbox.get()) is not None:
        if isinstance(item, Exception):
            raise item
        yield item


def need_design(design_id: str) -> str:
    """Only ids from the design list are accepted, so an id can never be used to reach another folder."""
    if design_id not in list_design_ids():
        raise HTTPException(404, f"There is no design called {design_id}.")
    return design_id


def read_upload(file: UploadFile) -> bytes:
    data = file.file.read(MAX_FILE_MB * 1024 * 1024 + 1)
    if len(data) > MAX_FILE_MB * 1024 * 1024:
        raise HTTPException(413, f"{file.filename} is larger than {MAX_FILE_MB} MB.")
    return data


def photo_from(file: UploadFile | None, sample_id: str | None, design_id: str | None,
               data_source: DataSource) -> tuple[np.ndarray, str, DataSource, str]:
    """Either a sample case or an uploaded photo → (image, design id, data source, name)."""
    if (file is None) == (sample_id is None):
        raise HTTPException(422, "Send either a photo or a sample case.")
    if sample_id is not None:
        case = next((c for c in load_cases() if c["id"] == sample_id), None)
        if case is None:
            raise HTTPException(404, f"There is no sample case called {sample_id}.")
        img = decode((cases_dir() / case["file"]).read_bytes())
        return img, need_design(design_id or case["design_id"]), case["data_source"], case["file"]
    if design_id is None:
        raise HTTPException(422, "Choose the design to check the photo against.")
    need_design(design_id)
    img = decode(read_upload(file))
    if img is None:
        raise HTTPException(422, "This file could not be read as an image.")
    return img, design_id, data_source, Path(file.filename or "photo").name


def need_result(inspection_id: str):
    result = engine.result(inspection_id)
    if result is None:
        raise HTTPException(404, "This inspection was not found. Unsaved inspections are only kept for a short time.")
    return result


def row_of(run: Run) -> m.InspectionRow:
    return m.InspectionRow(**run.result.model_dump(include=set(m.InspectionRow.model_fields)))


def records(df) -> list[dict]:
    """Table rows as dicts, with missing values as None (pandas would give NaN, which is not valid JSON)."""
    return df.astype(object).where(df.notna(), None).to_dict("records")


# --- status, designs, samples ------------------------------------------------------------------
@app.get("/api/health")
def health() -> m.Health:
    from jewelinspect.models.detector import default_weights
    from jewelinspect.models.patchcore import bundled_backbone_path, load_default_anomaly
    from jewelinspect.models.stage2 import load_default_stage2

    ids = list_design_ids()
    hub = get_paths().models / "pretrained" / "torch" / "hub" / "checkpoints"
    status = m.ModelStatus(detector=default_weights() is not None, stage2=load_default_stage2() is not None,
                           anomaly=bool(ids) and load_default_anomaly(ids[0], "auto") is not None,
                           anomaly_backbone=bundled_backbone_path("resnet18").exists() or any(hub.glob("resnet18*")))
    text = {"detector": "No trained detector: the classical detector is used.",
            "stage2": "No stage-2 classifier: only geometry and the empty-seat cue are used.",
            "anomaly": "No anomaly model: dents and stains are not checked.",
            "anomaly_backbone": "The anomaly backbone is missing: the anomaly stage would need the internet."}
    warnings = [text[k] for k, ok in status.model_dump().items() if not ok]
    if not ids:
        warnings.append("No designs found: run `python -m jewelinspect serve`, which creates them.")
    sources = db.query("SELECT DISTINCT data_source FROM inspections")["data_source"]
    return m.Health(status="degraded" if warnings else "ok", version=__version__, models=status, warnings=warnings,
                    designs=len(ids), sample_cases=len(load_cases()), data_sources=sorted(sources))


@app.get("/api/designs")
def designs() -> list[m.DesignSummary]:
    specs = [load_spec(i) for i in list_design_ids()]
    return [m.DesignSummary(design_id=s.design_id, name=s.name, category=s.category, stones=s.expected_count,
                            held_out=s.held_out, source=s.source, golden_url=f"/api/designs/{s.design_id}/golden.jpg")
            for s in specs]


@app.get("/api/designs/{design_id}")
def design(design_id: str) -> m.DesignDetail:
    return m.DesignDetail(spec=load_spec(need_design(design_id)), golden_url=f"/api/designs/{design_id}/golden.jpg")


@app.get("/api/designs/{design_id}/golden.jpg", response_class=FileResponse)
def golden(design_id: str) -> FileResponse:
    path = get_paths().designs / need_design(design_id) / "golden_L1.jpg"
    if not path.exists():
        raise HTTPException(404, "This design has no golden image.")
    return FileResponse(path)


@app.post("/api/designs/suggest")
def suggest(file: Annotated[UploadFile, File()]) -> list[m.DesignMatch]:
    """Designs ranked by silhouette, closest first. The operator still confirms."""
    from jewelinspect.designs.suggest import suggest_design

    img = decode(read_upload(file))
    if img is None:
        raise HTTPException(422, "This file could not be read as an image.")
    return [m.DesignMatch(design_id=d, distance=s) for d, s in suggest_design(img)]


def golden_photo(file: UploadFile) -> np.ndarray:
    img = decode(read_upload(file))
    if img is None:
        raise HTTPException(422, "This file could not be read as an image.")
    return img


@app.post("/api/designs/propose")
def propose_design(file: Annotated[UploadFile, File()]) -> m.DesignProposal:
    """First step of registering a design: find the stones on a photo of a good piece. Nothing is stored."""
    from jewelinspect.designs.golden import propose_slots

    canonical, table = propose_slots(golden_photo(file))
    return m.DesignProposal(image_url=data_url(canonical, canonical.shape[0]), canonical_size=canonical.shape[0],
                            slots=[m.SlotDraft(**{k: r[k] for k in m.SlotDraft.model_fields}) for r in records(table)])


@app.post("/api/designs", status_code=201)
def register_design(file: Annotated[UploadFile, File()], design: Annotated[str, Form()]) -> m.DesignDetail:
    """Second step: the same photo with the slots a person has checked (``design`` = a NewDesign as JSON)."""
    from jewelinspect.designs.golden import build_spec, save_design, to_canonical
    from jewelinspect.designs.spec_io import validate_spec

    try:
        new = m.NewDesign.model_validate_json(design)
    except ValidationError as exc:
        raise HTTPException(422, problems(exc)) from exc
    if new.design_id in list_design_ids():  # an existing reference must never be replaced by accident
        raise HTTPException(409, f"{new.design_id} already exists. Choose another id.")
    canonical = to_canonical(golden_photo(file))
    spec, zones = build_spec(new.design_id, new.name, canonical, pd.DataFrame([s.model_dump() for s in new.slots]),
                             category=new.category, symmetry_order=new.symmetry_order)
    errors = validate_spec(spec)
    if errors:
        raise HTTPException(422, "This design cannot be saved: " + "; ".join(errors) + ".")
    save_design(spec, canonical, zones)
    db.upsert_design(spec, data_source=new.data_source)
    return m.DesignDetail(spec=spec, golden_url=f"/api/designs/{spec.design_id}/golden.jpg")


@app.get("/api/samples")
def samples() -> list[m.SampleCase]:
    return [m.SampleCase(**{k: c[k] for k in ("id", "title", "design_id", "data_source", "built_in_defects",
                                              "policy_decision")}, image_url=f"/api/samples/{c['id']}.png")
            for c in load_cases()]


@app.get("/api/samples/{sample_id}.png", response_class=FileResponse)
def sample_image(sample_id: str) -> FileResponse:
    case = next((c for c in load_cases() if c["id"] == sample_id), None)
    if case is None:
        raise HTTPException(404, "There is no such sample case.")
    return FileResponse(cases_dir() / case["file"])


# --- inspect -------------------------------------------------------------------------------------
def run_or_recall(img: np.ndarray, design_id: str, source: DataSource, name: str, sample_id: str | None,
                  on_stage=None) -> Run:
    """Run the pipeline. If it fails on a sample, the run that ``demo start`` kept is used, and marked as cached."""
    try:
        return engine.inspect(img, design_id, source, image_path=name, piece_id=sample_id, on_stage=on_stage)
    except Exception:
        kept = engine.recall(sample_id) if sample_id else None
        if kept is None:
            raise
        log.exception("live inspection of %s failed; the cached run is shown", sample_id)
        return kept


PhotoFile = Annotated[UploadFile | None, File(description="Photo of the piece")]
SampleId = Annotated[str | None, Form(description="Id from /api/samples, instead of a photo")]
DesignId = Annotated[str | None, Form(description="Needed for a photo; a sample case knows its design")]
Source = Annotated[DataSource, Form(description="Where the photo comes from; ignored for sample cases")]


@app.post("/api/inspect")
def inspect(file: PhotoFile = None, sample_id: SampleId = None, design_id: DesignId = None,
            data_source: Source = "real") -> m.Inspection:
    """Run one inspection. It is not stored until it is saved."""
    img, design_id, source, name = photo_from(file, sample_id, design_id, data_source)
    run = run_or_recall(img, design_id, source, name, sample_id)
    return engine.view(run.result.inspection_id)


def stage_event(name: str, ms: float | None, picture: np.ndarray | None) -> m.StageEvent:
    """The picture travels inside the event: until the run has ended there is no inspection id to fetch it by."""
    return m.StageEvent(stage=m.Stage(name=name, ms=ms, image_url=None if picture is None else data_url(picture, 640)))


@app.post("/api/inspect/stream", responses={200: {"model": m.StageEvent}})
def inspect_stream(file: PhotoFile = None, sample_id: SampleId = None, design_id: DesignId = None,
                   data_source: Source = "real") -> StreamingResponse:
    """The same inspection, but each stage is reported when it finishes: ``stage`` events, then one ``result``."""
    img, design_id, source, name = photo_from(file, sample_id, design_id, data_source)

    def work(send: Callable[[str, BaseModel], None]) -> None:
        run = run_or_recall(img, design_id, source, name, sample_id,
                            on_stage=lambda s, ms, pic: send("stage", stage_event(s, ms, pic)))
        send("result", engine.view(run.result.inspection_id))
    return sse(from_worker(work))


@app.get("/api/images/{inspection_id}/{name}")
def image(inspection_id: str, name: str) -> Response:
    data = engine.picture(inspection_id, name)
    if data is None:
        raise HTTPException(404, "This picture is not available.")
    return Response(data, media_type="image/png" if name.endswith(".png") else "image/jpeg")


# --- inspections: list, open, save, reinspect ------------------------------------------------------
@app.get("/api/inspections")
def inspections(design: str | None = None, decision: Decision | None = None, source: DataSource | None = None,
                batch: str | None = None, piece: str | None = None, since: str | None = None,
                limit: Annotated[int, Query(ge=1, le=500)] = 50, offset: Annotated[int, Query(ge=0)] = 0
                ) -> m.InspectionPage:
    df = db.inspections(design=design, decision=decision, source=source, batch=batch, since=since)
    if piece:
        df = df[df["piece_id"].fillna("").str.contains(piece, case=False, regex=False)]
    return m.InspectionPage(total=len(df), items=records(df.iloc[offset:offset + limit]))


@app.get("/api/inspections/{inspection_id}")
def inspection(inspection_id: str) -> m.Inspection:
    need_result(inspection_id)
    return engine.view(inspection_id)


@app.post("/api/inspections/{inspection_id}/save")
def save(inspection_id: str) -> m.Inspection:
    need_result(inspection_id)
    engine.save(inspection_id)
    return engine.view(inspection_id)


@app.post("/api/inspections/{inspection_id}/send-to-review")
def send_to_review(inspection_id: str, body: m.SendToReviewIn) -> m.Inspection:
    """Saves the inspection if needed and puts it in the queue. The system's own decision is not changed."""
    result = need_result(inspection_id)
    engine.save(inspection_id)
    db.request_review(inspection_id, body.reason, result.data_source)
    return engine.view(inspection_id)


@app.post("/api/inspections/{inspection_id}/reinspect")
def reinspect(inspection_id: str, file: PhotoFile = None, sample_id: SampleId = None) -> m.Reinspection:
    """Inspect the reworked piece and compare. Both inspections are saved, linked by the parent id.

    The second look is not part of the batch: a batch summary describes the tray as it first came in."""
    before = need_result(inspection_id)
    # the new photo keeps the piece's data source, except that a sample case is always synthetic
    img, design_id, source, name = photo_from(file, sample_id, before.design_id, before.data_source)
    engine.save(inspection_id)
    run = engine.inspect(img, design_id, source, image_path=name, piece_id=before.piece_id,
                         parent_inspection_id=inspection_id)
    engine.save(run.result.inspection_id)
    return m.Reinspection(before=before, after=engine.view(run.result.inspection_id),
                          comparison=m.Comparison(**db.compare(before, run.result)))


# --- human review -----------------------------------------------------------------------------------
@app.get("/api/review")
def review_queue() -> m.ReviewQueue:
    return m.ReviewQueue(pending=records(db.pending_reviews()), stats=review_stats())


@app.post("/api/review/{inspection_id}")
def review(inspection_id: str, body: m.ReviewIn) -> ReviewRecord:
    """Store the reviewer's final decision. Works for queue items and for overriding any saved inspection."""
    result = db.get_result(inspection_id)
    if result is None:
        raise HTTPException(404, "Only saved inspections can be reviewed.")
    if not body.reviewer.strip():
        raise HTTPException(422, "Please enter the reviewer's name.")
    record = ReviewRecord(inspection_id=inspection_id, reviewer=body.reviewer.strip(), original_decision=result.decision,
                          final_decision=body.final_decision, note=body.note, data_source=result.data_source)
    db.save_review(record)
    return record


# --- batches -----------------------------------------------------------------------------------------
def batch_files(files: list[UploadFile]) -> list[tuple[str, bytes]]:
    """Photos from the uploads, with zip files unpacked in memory (nothing is written to disk)."""
    out: list[tuple[str, bytes]] = []
    for f in files:
        name = Path(f.filename or "photo").name
        if not name.lower().endswith(".zip"):
            out.append((name, read_upload(f)))
            continue
        try:
            with zipfile.ZipFile(f.file) as z:
                for info in z.infolist():
                    inner = Path(info.filename).name
                    if not inner.lower().endswith(IMAGE_TYPES) or info.filename.startswith("__MACOSX"):
                        continue
                    if info.file_size > MAX_FILE_MB * 1024 * 1024:
                        raise HTTPException(413, f"{inner} is larger than {MAX_FILE_MB} MB.")
                    out.append((inner, z.read(info)))
                    if len(out) > MAX_BATCH:
                        break
        except (zipfile.BadZipFile, RuntimeError) as exc:  # RuntimeError = password-protected
            raise HTTPException(422, f"{name} could not be opened as a zip file.") from exc
    if not out:
        raise HTTPException(422, "No photos were found in the upload.")
    if len(out) > MAX_BATCH:
        raise HTTPException(413, f"A batch can hold at most {MAX_BATCH} photos.")
    return out


@app.post("/api/batch", responses={200: {"model": m.BatchEvent | m.BatchDone}})
def batch(files: Annotated[list[UploadFile], File()], design_id: Annotated[str, Form()],
          batch_id: Annotated[str | None, Form()] = None, data_source: Source = "real") -> StreamingResponse:
    """Inspect and save every photo: one ``piece`` event each, then ``done``. Unreadable files go to REVIEW."""
    need_design(design_id)
    batch_id = batch_id or f"B-{datetime.now():%Y%m%d-%H%M%S}"
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", batch_id):
        raise HTTPException(422, "A batch name can use letters, digits, - and _ (at most 40).")
    if len(db.query("SELECT 1 FROM batches WHERE batch_id=?", (batch_id,))):
        raise HTTPException(409, f"Batch {batch_id} already exists. Choose another name.")
    photos = batch_files(files)

    def events() -> Iterator[tuple[str, BaseModel]]:
        db.create_batch(batch_id, batch_id, design_id, data_source)
        for i, (name, data) in enumerate(photos, 1):
            img = decode(data)
            run = engine.inspect(img if img is not None else np.zeros((0, 0, 3), np.uint8), design_id, data_source,
                                 batch_id=batch_id, piece_id=Path(name).stem, image_path=name)
            engine.save(run.result.inspection_id)
            yield "piece", m.BatchEvent(index=i, total=len(photos), file=name, row=row_of(run), problem=run.result.error,
                                        thumbnail=data_url(img) if img is not None else None)
        yield "done", m.BatchDone(batch_id=batch_id, total=len(photos))
    return sse(events())


@app.get("/api/batches")
def batches() -> list[m.BatchRow]:
    """Batches that hold at least one piece. The demo data can contain an empty one, which has nothing to show."""
    return records(db.query("SELECT b.batch_id, b.name, b.design_id, b.created_at, b.data_source, "
                            "COUNT(i.inspection_id) AS inspections FROM batches b JOIN inspections i USING(batch_id) "
                            "GROUP BY b.batch_id ORDER BY b.created_at DESC"))


@app.get("/api/batches/{batch_id}.csv", response_class=PlainTextResponse)
def batch_csv(batch_id: str) -> PlainTextResponse:
    df = db.inspections(batch=batch_id)
    if df.empty:
        raise HTTPException(404, "This batch has no inspections.")
    return PlainTextResponse(df.to_csv(index=False), media_type="text/csv",
                             headers={"Content-Disposition": 'attachment; filename="batch.csv"'})


# --- analytics and evidence ---------------------------------------------------------------------------
@app.get("/api/analytics")
def analytics_route(source: DataSource | None = None, design: str | None = None, batch: str | None = None) -> m.Analytics:
    return analytics(source, design, batch)


@app.get("/api/results")
def results() -> m.Results:
    return evidence.results()


@app.get("/api/eda")
def eda() -> m.Eda:
    data = evidence.eda()
    if data is None:
        raise HTTPException(404, "The EDA has not been run yet.")
    return data


@app.get("/api/eda/figures/{name}", response_class=FileResponse)
def eda_figure(name: str) -> FileResponse:
    data, url = evidence.eda(), f"/api/eda/figures/{name}"
    known = {f.image_url for f in data.figures} if data else set()
    if url not in known | {e.figure_url for e in evidence.results().experiments}:
        raise HTTPException(404, "There is no such figure.")
    return FileResponse(get_paths().figures / name)


# --- production-line simulator (always labelled SIMULATION) ----------------------------------------------
@app.get("/api/sim/stream", responses={200: {"model": m.SimEvent | m.SimDone}})
def simulate(design: str = "HALO-01", pieces: Annotated[int, Query(ge=5, le=200)] = 40, drift_slot: str = "H01",
             drift_after: Annotated[int, Query(ge=5, le=100)] = 15, drift_rate: Annotated[float, Query(ge=0, le=1)] = 0.8,
             kind: Annotated[str, Query(pattern="^(missing|misaligned)$")] = "missing",
             defect_prob: Annotated[float, Query(ge=0, le=1)] = 0.15,
             subgroup: Annotated[int, Query(ge=2, le=10)] = 5, seed: int = 7) -> StreamingResponse:
    """Every piece is really rendered and really inspected: one ``piece`` event each, then ``done``."""
    from jewelinspect.sim.line import LineSimulator

    spec = load_spec(need_design(design))
    if spec.held_out or spec.source != "synthetic-cad":
        raise HTTPException(422, "The simulator can only make the synthetic designs used in training.")
    if drift_slot not in {s.slot_id for s in spec.slots}:
        raise HTTPException(422, f"{design} has no slot {drift_slot}.")

    def events() -> Iterator[tuple[str, BaseModel]]:
        with engine.lock:
            inspector = engine.inspector(design)
        sim = LineSimulator(design, n_pieces=pieces, drift_slot=drift_slot, drift_after=drift_after, drift_rate=drift_rate,
                            drift_kind=kind, defect_prob=defect_prob, subgroup=subgroup, seed=seed, inspector=inspector)
        first: tuple[int, str] | None = None
        for i in range(pieces):
            with engine.lock:  # released between pieces, so a live inspection can slip in
                rec = sim.step(i)
            if rec["alerts"] and first is None:
                first = (i + 1, rec["alerts"][0]["slot_id"])
            limits = sim.pchart.limits()
            yield "piece", m.SimEvent(
                piece=i + 1, total=pieces, decision=rec["decision"], built_in_decision=rec["gt_decision"],
                drift_injected=rec["drift_injected"], quality_score=rec["quality_score"], thumbnail=data_url(rec["image"]),
                points=sim.pchart.points(), alerts=rec["alerts"],
                limits=None if limits is None else m.ChartLimits(centre=limits[0], lower=limits[1], upper=limits[2]))
        yield "done", m.SimDone(pieces=pieces, drift_slot=drift_slot, drift_after=drift_after,
                                first_alert_piece=first[0] if first else None, first_alert_slot=first[1] if first else None)
    return sse(events())


# --- settings: decision policy and demo data ---------------------------------------------------------------
def problems(exc: ValidationError) -> str:
    """Pydantic's error list as one readable sentence per field."""
    return " ".join(f"{'.'.join(map(str, e['loc'])) or 'file'}: {e['msg']}." for e in exc.errors()[:5])


def policy_view() -> m.PolicyView:
    path = policy_path()
    return m.PolicyView(text=path.read_text(encoding="utf-8"), policy=load_policy(), can_undo=policy_backup().exists())


def policy_backup() -> Path:
    return policy_path().with_suffix(".yaml.bak")  # the same file the Streamlit page writes


@app.get("/api/policy")
def get_policy() -> m.PolicyView:
    return policy_view()


@app.put("/api/policy")
def put_policy(body: m.PolicyIn) -> m.PolicyView:
    """Check the text first; only a valid policy replaces the file. The previous one is kept for undo."""
    try:
        raw = yaml.safe_load(body.text)
        if not isinstance(raw, dict):
            raise HTTPException(422, "The policy must be a list of names and values.")
        # the calibrated values replace some others when an inspection runs, so the result must be valid as well
        Policy.model_validate(apply_overrides(raw, (raw.get("calibrated") or {}).get("overrides", {})))
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        raise HTTPException(422, f"This is not valid YAML{f' (line {mark.line + 1})' if mark else ''}.") from exc
    except ValidationError as exc:
        raise HTTPException(422, problems(exc)) from exc
    path = policy_path()
    policy_backup().write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
    path.write_text(body.text, encoding="utf-8")
    return policy_view()


@app.post("/api/policy/undo")
def undo_policy() -> m.PolicyView:
    """Go back to the policy before the last change. The backup is used up, so undo works once per change."""
    backup = policy_backup()
    if not backup.exists():
        raise HTTPException(409, "There is no earlier policy to go back to.")
    policy_path().write_text(backup.read_text(encoding="utf-8"), encoding="utf-8")
    backup.unlink()
    return policy_view()


demo_lock = threading.Lock()


@app.post("/api/demo/reset", responses={200: {"model": m.DemoProgress | m.DemoDone}})
def reset_demo_data() -> StreamingResponse:
    """Replace the simulated-demo rows by fresh ones. Real and synthetic inspections are not touched."""
    from jewelinspect.store.demo import reset_demo, seed_demo

    if demo_lock.locked():
        raise HTTPException(409, "The demo data is already being made.")

    def work(send: Callable[[str, BaseModel], None]) -> None:
        with demo_lock:
            reset_demo()
            counts = seed_demo(progress=lambda share, text: send("progress", m.DemoProgress(share=share, text=text)))
            send("done", m.DemoDone(inspections=counts["inspections"], pending_reviews=counts["pending_reviews"]))
    return sse(from_worker(work))


# --- PDF reports ------------------------------------------------------------------------------------------
def pdf_response(build, filename: str) -> Response:
    """ReportLab writes to a file; it is made in a temporary folder and sent from memory."""
    with tempfile.TemporaryDirectory() as tmp:
        data = build(Path(tmp) / "report.pdf").read_bytes()
    return Response(data, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@app.get("/api/reports/batch/{batch_id}.pdf")
def batch_pdf(batch_id: str) -> Response:
    from jewelinspect.reports.pdf import batch_report

    if db.inspections(batch=batch_id).empty:
        raise HTTPException(404, "This batch has no inspections.")
    return pdf_response(lambda out: batch_report(batch_id, out), "batch.pdf")


@app.get("/api/reports/{inspection_id}.pdf")
def piece_pdf(inspection_id: str) -> Response:
    from jewelinspect.reports.pdf import piece_report

    result = need_result(inspection_id)
    photos = {k: decode(engine.picture(inspection_id, f"{f}.jpg"))
              for k, f in (("image", "photo"), ("overlay", "overlay"), ("heatmap", "heatmap"))}
    last = db.query("SELECT * FROM reviews WHERE inspection_id=? ORDER BY timestamp DESC LIMIT 1", (inspection_id,))
    reviewer = None if last.empty else last.iloc[0].to_dict()
    return pdf_response(lambda out: piece_report(result, out, reviewer=reviewer, **photos), f"{result.inspection_id}.pdf")


# --- the built web app --------------------------------------------------------------------------
@app.get("/api/{path:path}", include_in_schema=False)
def unknown_api(path: str) -> None:
    raise HTTPException(404, "There is no such address in the API.")


WEB = get_paths().root / "web" / "dist"
# Windows can have a wrong type for .js in its registry, and browsers refuse to run a script sent as plain text
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("font/woff2", ".woff2")
mimetypes.add_type("video/webm", ".webm")


@app.get("/{path:path}", include_in_schema=False)
def web_app(path: str) -> Response:
    """The built single-page app. Its screens (/inspect, /review …) are not files, so they all get index.html."""
    index = WEB / "index.html"
    if not index.exists():
        return PlainTextResponse("The JewelInspect API is running, but the web app is missing (web/dist).\n"
                                 "Build it with `npm run build` in web/, or use: streamlit run app/Home.py")
    file = (WEB / path).resolve()
    if file.is_file() and file.is_relative_to(WEB.resolve()):  # never serve anything outside web/dist
        return FileResponse(file)
    if path.startswith("assets/"):
        raise HTTPException(404, "There is no such file.")
    return FileResponse(index, headers={"Cache-Control": "no-cache"})
