"""The simulated production line for the API, and one recorded run of it.

An alert needs more than twenty pieces, and every piece is really made and really inspected. On a slow laptop that can
take longer than a presenter can wait. ``demo start`` therefore keeps one complete run from the same computer. The
guided demo may show it when the live alert is late, always with the words "recorded run".
"""

from __future__ import annotations

import hashlib
import time
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel

from jewelinspect.api import models as m
from jewelinspect.api.engine import Engine
from jewelinspect.api.pictures import data_url
from jewelinspect.config import file_sha256, get_paths
from jewelinspect.policy import policy_path
from jewelinspect.sim.line import LineSimulator


def line_events(engine: Engine, setup: m.SimSetup) -> Iterator[tuple[str, BaseModel]]:
    """Every piece is really rendered and really inspected: one ``piece`` event each, then ``done``."""
    with engine.lock:
        inspector = engine.inspector(setup.design)
    sim = LineSimulator(setup.design, n_pieces=setup.pieces, drift_slot=setup.drift_slot, drift_after=setup.drift_after,
                        drift_rate=setup.drift_rate, drift_kind=setup.kind, defect_prob=setup.defect_prob,
                        subgroup=setup.subgroup, seed=setup.seed, inspector=inspector)
    first: tuple[int, str] | None = None
    for i in range(setup.pieces):
        engine.give_way()
        with engine.lock:  # released between pieces, so a live inspection can slip in
            rec = sim.step(i)
        if rec["alerts"] and first is None:
            first = (i + 1, rec["alerts"][0]["slot_id"])
        limits = sim.pchart.limits()
        yield "piece", m.SimEvent(
            piece=i + 1, total=setup.pieces, decision=rec["decision"], built_in_decision=rec["gt_decision"],
            drift_injected=rec["drift_injected"], quality_score=rec["quality_score"], thumbnail=data_url(rec["image"]),
            points=sim.pchart.points(), alerts=rec["alerts"],
            limits=None if limits is None else m.ChartLimits(centre=limits[0], lower=limits[1], upper=limits[2]))
    yield "done", m.SimDone(pieces=setup.pieces, drift_slot=setup.drift_slot, drift_after=setup.drift_after,
                            first_alert_piece=first[0] if first else None, first_alert_slot=first[1] if first else None)


def recording_path() -> Path:
    return get_paths().app_store / "fallback" / "line.json"


def fingerprint() -> str:
    """Changes with the rules or the models, so an old recording is never shown for a system that has changed since."""
    models = get_paths().models
    files = sorted((p.relative_to(models).as_posix(), p.stat().st_size) for p in models.rglob("*") if p.is_file())
    return hashlib.sha256(f"{file_sha256(policy_path())}{files}".encode()).hexdigest()


def record_line(engine: Engine, setup: m.SimSetup) -> m.SimRecording:
    """Run the line once and keep everything it reported, also when it raised no alert."""
    t0 = time.perf_counter()
    pieces = [event for name, event in line_events(engine, setup) if name == "piece"]
    recording = m.SimRecording(recorded_at=datetime.now(UTC).isoformat(timespec="seconds"), setup=setup, pieces=pieces,
                               seconds=round(time.perf_counter() - t0, 1), fingerprint=fingerprint())
    path = recording_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(recording.model_dump_json(), encoding="utf-8")
    return recording


def recorded_line() -> m.SimRecording | None:
    path = recording_path()
    if not path.exists():
        return None
    try:
        recording = m.SimRecording.model_validate_json(path.read_text(encoding="utf-8"))
    except ValueError:  # cut off while it was written, or from an older version
        return None
    return recording if recording.fingerprint == fingerprint() else None
