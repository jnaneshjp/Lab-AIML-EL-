"""Pre-labelling: give annotators a draft instead of a blank image.

1. **Spec-driven** (design-aware): register a top-view photo to its design, project every expected slot
   into the photo as a draft box with its slot id, and pre-fill the status from the team's defect log
   (e.g. "P03 state S2: slot H05 missing" → an ``empty_setting`` box with status ``missing``).
   Humans then only correct positions and statuses.
2. **Model-assisted**: run the (synthetic-trained) detector and import its boxes as predictions.

Both outputs are Label Studio "predictions", which the annotator accepts or edits.
"""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

from jewelinspect.data.importers import BoxAnn, ImageAnn
from jewelinspect.preprocess.register import apply_h, register_geometry
from jewelinspect.preprocess.segment import piece_mask
from jewelinspect.schemas import DesignSpec
from jewelinspect.synth.geometry import stone_outline

DEFECT_TO_STATUS = {"missing_stone": "missing", "missing": "missing", "misaligned_stone": "misaligned",
                    "misaligned": "misaligned", "tilted_stone": "tilted", "tilted": "tilted",
                    "wrong_stone": "wrong_stone", "prong_defect": "prong_defect"}


def read_defect_log(path: Path) -> list[dict]:
    """Defect log CSV with columns piece_id, state_id, slot_id, defect_type[, notes, photo]."""
    if not Path(path).exists():
        return []
    with open(path, encoding="utf-8") as fh:
        return [{k.strip(): (v or "").strip() for k, v in row.items()} for row in csv.DictReader(fh)]


def statuses_from_log(log_rows: list[dict], piece_id: str, state_id: str) -> dict[str, str]:
    out = {}
    for r in log_rows:
        if r.get("piece_id") == piece_id and r.get("state_id") == state_id and r.get("slot_id"):
            st = DEFECT_TO_STATUS.get(r.get("defect_type", "").lower())
            if st:
                out[r["slot_id"]] = st
    return out


def spec_prelabel(img: np.ndarray, spec: DesignSpec, image_name: str, statuses: dict[str, str] | None = None,
                  detector=None) -> tuple[ImageAnn, dict]:
    """Draft boxes for every slot of ``spec`` projected into ``img``. Returns (annotation, info)."""
    from jewelinspect.inspect.pipeline import ClassicalDetector

    statuses = statuses or {}
    det = detector or ClassicalDetector()
    pm, _ = piece_mask(img)
    dets = det.detect(img, spec, pm)
    h, w = img.shape[:2]
    reg = register_geometry(spec, dets, (w, h))
    info = {"registration_ok": reg.H is not None, "residual": reg.residual_norm, "inlier_ratio": reg.inlier_ratio,
            "n_detections": len(dets)}
    ann = ImageAnn(image_name, w, h)
    if reg.H is None:
        return ann, info
    for s in spec.slots:
        poly = apply_h(reg.H, stone_outline(s.shape, s.x, s.y, s.diameter, s.aspect, s.angle))
        x1, y1 = poly.min(axis=0)
        x2, y2 = poly.max(axis=0)
        status = statuses.get(s.slot_id, "ok")
        cls = "empty_setting" if status == "missing" else "stone"
        ann.boxes.append(BoxAnn(cls, (round(float(x1), 1), round(float(y1), 1), round(float(x2), 1),
                                      round(float(y2), 1)), s.slot_id, status, score=round(1.0 - min(1.0, reg.residual_norm), 3)))
    return ann, info


def model_prelabel(img: np.ndarray, spec: DesignSpec, image_name: str, detector) -> ImageAnn:
    """Detector boxes (any class) as draft annotations, with the detector confidence as score."""
    pm, _ = piece_mask(img)
    h, w = img.shape[:2]
    return ImageAnn(image_name, w, h, [BoxAnn(d.cls, tuple(round(float(v), 1) for v in d.bbox), score=round(d.conf, 3))
                                       for d in detector.detect(img, spec, pm)])
