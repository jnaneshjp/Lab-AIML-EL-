"""Runs inspections for the API and remembers the most recent ones.

- One lock: an Inspector keeps per-photo state, so two inspections must never run through it at once.
- A small in-memory list of recent runs: an inspection is only written to the database when the operator
  presses Save, but its pictures and PDF must be available straight away. Only encoded pictures are kept
  (a few hundred KB per run), because the demo laptop has little free memory.
"""

from __future__ import annotations

import io
import threading
import time
import zipfile
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

from jewelinspect.api import pictures as pic
from jewelinspect.api.models import Images, Inspection, Stage
from jewelinspect.config import get_paths
from jewelinspect.designs.spec_io import load_spec
from jewelinspect.inspect.factory import build_inspector
from jewelinspect.inspect.pipeline import Artefacts, Inspector
from jewelinspect.policy import policy_path
from jewelinspect.schemas import InspectionResult
from jewelinspect.store import db
from jewelinspect.synth.demo_cases import cases_dir, load_cases
from jewelinspect.viz.overlays import draw_overlay

KEEP_RUNS = 20
# the pipeline's timers grouped into the seven stages shown on screen, in the order the code runs them
STAGES = {"quality": ("load", "aruco", "quality+segment"), "preprocess": ("preprocess",), "detect": ("detect",),
          "register": ("register",), "anomaly": ("anomaly",), "verify": ("verify",), "decide": ("aggregate", "decide")}
LAST_TIMER = {timers[-1]: stage for stage, timers in STAGES.items()}


@dataclass
class Run:
    result: InspectionResult
    files: dict[str, bytes] = field(default_factory=dict)  # "overlay.jpg" -> encoded picture
    anomaly_threshold: float | None = None  # the score is meaningless on screen without the alarm level
    cached: bool = False  # an earlier run of the same sample, shown because the live one failed


class Engine:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.runs: OrderedDict[str, Run] = OrderedDict()
        self._inspectors: dict[tuple, Inspector] = {}
        self._asked = 0  # inspections somebody is waiting for
        self._count = threading.Lock()

    def inspector(self, design_id: str) -> Inspector:
        """Cached per design; a changed policy file gives a new inspector."""
        key = (design_id, policy_path().stat().st_mtime_ns)
        if key not in self._inspectors:
            self._inspectors = {k: v for k, v in self._inspectors.items() if k[1] == key[1]}  # drop old policies
            self._inspectors[key] = build_inspector(design_id)
        return self._inspectors[key]

    def inspect(self, img: np.ndarray, design_id: str, data_source: str, *,
                on_stage: Callable[[str, float, np.ndarray | None], None] | None = None, **ids) -> Run:
        """Run the real pipeline. ``on_stage(stage, ms, picture)`` is called as each of the seven stages ends."""
        with self._count:
            self._asked += 1
        try:
            return self._inspect(img, design_id, data_source, on_stage, ids)
        finally:
            with self._count:
                self._asked -= 1

    def give_way(self) -> None:
        """Background work calls this before each piece: an inspection that a person waits for goes first."""
        while self._asked:
            time.sleep(0.02)

    def _inspect(self, img: np.ndarray, design_id: str, data_source: str, on_stage, ids: dict) -> Run:
        files: dict[str, bytes] = {}
        timers: dict[str, float] = {}

        with self.lock:
            insp = self.inspector(design_id)

            def watch(timer: str, ms: float, art: Artefacts) -> None:
                timers[timer] = ms
                stage = LAST_TIMER.get(timer)
                if stage is None:
                    return
                picture = pic.stage_picture(stage, art, insp)
                if picture is not None:
                    files[f"stage-{stage}.jpg"] = pic.jpg(pic.shrink(picture), 88)
                if on_stage is not None:
                    on_stage(stage, stage_ms(stage, timers), picture)

            result, art = insp.inspect_full(img, data_source=data_source, on_stage=watch, **ids)
            if img.size:  # an unreadable file in a batch still gets a REVIEW result, but has no pictures
                files["photo.jpg"] = pic.jpg(img, 95)
                files["overlay.jpg"] = pic.jpg(draw_overlay(img, result))
            if art.anomaly_map is not None:
                layer = pic.anomaly_layer(art.anomaly_map, insp.anomaly.thr_pixel)
                files["anomaly_layer.png"] = pic.png(layer)
                files["heatmap.jpg"] = pic.jpg(pic.blend(img, layer))
            if art.glare is not None:
                files["glare_layer.png"] = pic.png(pic.glare_layer(art.glare))
            if result.registration.H is not None:
                files["aligned.jpg"] = pic.jpg(pic.aligned(img, result.registration.H, insp.spec.canonical_size))
        run = Run(result, files, float(insp.anomaly.thr_image) if result.anomaly_score is not None else None)
        self._remember(run)
        return run

    def _remember(self, run: Run) -> None:
        self.runs[run.result.inspection_id] = run
        while len(self.runs) > KEEP_RUNS:
            self.runs.popitem(last=False)

    # --- the safety net of the demo: `demo start` keeps one real run of every sample on disk -------------
    def keep(self, sample_id: str, run: Run) -> None:
        path = fallback_path(sample_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("result.json", run.result.model_dump_json())
            z.writestr("threshold.txt", "" if run.anomaly_threshold is None else repr(run.anomaly_threshold))
            for name, data in run.files.items():
                z.writestr(f"files/{name}", data)

    def recall(self, sample_id: str) -> Run | None:
        """The run that ``keep`` stored, marked as cached so the screen can say so."""
        path = fallback_path(sample_id)
        if not path.exists():
            return None
        with zipfile.ZipFile(io.BytesIO(path.read_bytes())) as z:
            threshold = z.read("threshold.txt").decode()
            run = Run(InspectionResult.model_validate_json(z.read("result.json")),
                      {n.removeprefix("files/"): z.read(n) for n in z.namelist() if n.startswith("files/")},
                      float(threshold) if threshold else None, cached=True)
        self._remember(run)
        return run

    def warm_up(self) -> None:
        """Load the models and run one sample, so the first inspection in front of an audience is not the slow one.
        The run is thrown away: nobody asked for it, so it must not appear anywhere."""
        case = load_cases()[0]
        run = self.inspect(decode((cases_dir() / case["file"]).read_bytes()), case["design_id"], case["data_source"])
        self.runs.pop(run.result.inspection_id, None)

    # -----------------------------------------------------------------------------------------
    def save(self, inspection_id: str) -> None:
        """Write a recent run to the database (doing it twice changes nothing)."""
        if db.get_result(inspection_id) is None:
            run = self.runs[inspection_id]
            db.save_inspection(run.result, **{k: decode(run.files.get(f"{f}.jpg")) for k, f in
                                              (("image", "photo"), ("overlay", "overlay"), ("heatmap", "heatmap"))})

    def result(self, inspection_id: str) -> InspectionResult | None:
        stored = db.get_result(inspection_id)
        if stored is not None:
            return stored
        run = self.runs.get(inspection_id)
        return run.result if run else None

    def picture(self, inspection_id: str, name: str) -> bytes | None:
        """One picture by file name, from memory or from the store. ``name`` is only compared, never used as a path."""
        run = self.runs.get(inspection_id)
        if run is not None:
            return run.files.get(name)
        result = db.get_result(inspection_id)
        if result is None:
            return None
        stored = {"photo.jpg": "image", "overlay.jpg": "overlay", "heatmap.jpg": "heatmap"}
        if name in stored:
            path = db.abs_path(result.overlay_paths.get(stored[name]))
            return path.read_bytes() if path is not None and path.exists() else None
        if name == "aligned.jpg" and result.registration.H is not None:
            photo = decode(self.picture(inspection_id, "photo.jpg"))
            if photo is not None:
                size = load_spec(result.design_id).canonical_size
                return pic.jpg(pic.aligned(photo, result.registration.H, size))
        return None

    def view(self, inspection_id: str) -> Inspection | None:
        """The inspection with the URLs of every picture that exists."""
        result = self.result(inspection_id)
        if result is None:
            return None
        run = self.runs.get(inspection_id)
        if run is not None:
            names = set(run.files)
        else:
            stored = {"photo.jpg": "image", "overlay.jpg": "overlay", "heatmap.jpg": "heatmap"}
            names = {n for n, key in stored.items()
                     if (p := db.abs_path(result.overlay_paths.get(key))) is not None and p.exists()}
            if result.registration.H is not None and "photo.jpg" in names:
                names.add("aligned.jpg")
        urls = {n.split(".")[0]: picture_url(inspection_id, n) for n in names if not n.startswith("stage-")}
        stages = [Stage(name=s, ms=stage_ms(s, result.latency_ms),
                        image_url=picture_url(inspection_id, f"stage-{s}.jpg") if f"stage-{s}.jpg" in names else None)
                  for s in STAGES]
        return Inspection(result=result, images=Images(**urls), stages=stages,
                          saved=db.get_result(inspection_id) is not None,
                          anomaly_threshold=run.anomaly_threshold if run else None, cached=bool(run and run.cached))


def stage_ms(stage: str, timers: dict[str, float]) -> float | None:
    """Time of one on-screen stage; None if the pipeline stopped before finishing it."""
    if STAGES[stage][-1] not in timers:
        return None
    return round(sum(timers.get(t, 0.0) for t in STAGES[stage]), 1)


def fallback_path(sample_id: str) -> Path:
    return get_paths().app_store / "fallback" / f"{sample_id}.zip"


def picture_url(inspection_id: str, name: str) -> str:
    return f"/api/images/{inspection_id}/{name}"


def decode(data: bytes | None) -> np.ndarray | None:
    """Bytes of an image file → BGR array; None when it is missing, corrupt or not an image."""
    if not data:
        return None
    try:
        return cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    except cv2.error:
        return None
