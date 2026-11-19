"""Build an Inspector with the best available models (and graceful fallbacks).

Why a factory: the CLI, the GUI, batch inspection and the experiments all need "an inspector for
design X". Model files may be missing (fresh clone, offline demo); the factory then falls back to
the classical detector / no stage-2 / no anomaly model and records that in ``model_versions`` so the
GUI can show a visible warning instead of crashing.
"""

from __future__ import annotations

import logging
from pathlib import Path

from jewelinspect.inspect.pipeline import ClassicalDetector, Inspector

log = logging.getLogger(__name__)


def build_inspector(design_id: str, detector: str = "auto", stage2: str = "auto", anomaly: str = "auto",
                    designs_root: Path | None = None, sahi: bool | None = None, **kw) -> Inspector:
    det = ClassicalDetector()
    warnings: list[str] = []
    if detector in ("auto", "yolo"):
        try:
            from jewelinspect.models.detector import load_default_detector

            yolo = load_default_detector(sahi=sahi)
            if yolo is not None:
                det = yolo
            elif detector == "yolo":
                warnings.append("YOLO weights not found; using the classical detector")
        except Exception as exc:  # noqa: BLE001 - never crash because of an optional model
            warnings.append(f"YOLO detector unavailable ({type(exc).__name__}); using the classical detector")
    s2 = None
    if stage2 != "none":
        try:
            from jewelinspect.models.stage2 import load_default_stage2

            s2 = load_default_stage2(stage2)
        except Exception as exc:  # noqa: BLE001
            warnings.append(f"stage-2 classifier unavailable ({type(exc).__name__})")
    an = None
    if anomaly != "none":
        try:
            from jewelinspect.models.patchcore import load_default_anomaly

            an = load_default_anomaly(design_id, anomaly)
        except Exception as exc:  # noqa: BLE001
            warnings.append(f"anomaly model unavailable ({type(exc).__name__})")
    insp = Inspector.for_design(design_id, designs_root=designs_root, detector=det, stage2=s2, anomaly=an, **kw)
    insp.warnings = warnings
    for w in warnings:
        log.warning(w)
    return insp
