"""Defect aggregation: merge slot verdicts, detector defect boxes and anomaly regions into one list.

Each piece of evidence becomes a ``Defect`` attributed to a slot and/or zone, with severity from the
policy. Overlapping evidence for the same thing (e.g. a prong-defect box and a stage-2 "prong_defect"
verdict on the same slot) is de-duplicated, keeping the most confident one.
"""

from __future__ import annotations

import math

import numpy as np

from jewelinspect.designs.zones import VALUE_TO_KIND
from jewelinspect.inspect.severity import extent_area, extent_misaligned, extent_scratch, make_defect
from jewelinspect.preprocess.register import apply_h
from jewelinspect.schemas import STATUS_TO_DEFECT, Defect, DesignSpec, Detection, Policy, SlotVerdict


def _zone_kind(spec: DesignSpec, zone_id: str) -> str:
    return spec.zone(zone_id).kind


def slot_defects(verdicts: list[SlotVerdict], spec: DesignSpec, policy: Policy, start: int = 0) -> list[Defect]:
    out: list[Defect] = []
    n = start
    for v in verdicts:
        s = spec.slot(v.slot_id)
        zk = _zone_kind(spec, s.zone_id)
        status = v.status
        uncertain = v.uncertain
        if status == "ok":
            if not (v.uncertain and v.uncertain_alt_status and v.uncertain_alt_status != "ok"):
                continue
            status = v.uncertain_alt_status  # a doubtful OK: becomes a defect only in the pessimistic pass
            uncertain = True
        if status == "unverified":
            dtype = "missing_stone"
            uncertain = True
        else:
            dtype = STATUS_TO_DEFECT.get(status)
            if dtype is None:
                continue
        extent = 1.0
        if dtype == "misaligned_stone":
            extent = extent_misaligned(v.offset_norm or s.tol_offset * 1.1, s.tol_offset)
        conf = min(v.confidences.values()) if v.confidences else 0.5
        out.append(make_defect(f"D{n:02d}", dtype, policy, role=s.role, zone_kind=zk, slot_id=s.slot_id,
                               zone_id=s.zone_id, extent=extent, confidence=conf, uncertain=uncertain,
                               evidence="; ".join(v.reasons), bbox=v.observed.bbox if v.observed else None))
        n += 1
    return out


def design_point(H: np.ndarray, x: float, y: float) -> tuple[float, float]:
    p = apply_h(np.linalg.inv(H), np.array([[x, y]]))[0]
    return float(p[0]), float(p[1])


def box_defects(boxes: list[Detection], H: np.ndarray | None, spec: DesignSpec, zmask: np.ndarray | None,
                policy: Policy, slot_xy: dict[str, tuple[float, float, float]], start: int = 0) -> list[Defect]:
    """Detector boxes of class prong_defect / scratch → Defects attributed to a slot or zone."""
    out: list[Defect] = []
    lo, hi = policy.uncertainty.det_conf_band
    for k, b in enumerate(boxes):
        cx, cy = b.centre
        uncertain = b.conf < hi
        if b.cls == "prong_defect":
            best, bd = None, float("inf")
            for sid, (x, y, d) in slot_xy.items():
                dist = math.hypot(cx - x, cy - y) / max(d, 1e-6)
                if dist < bd:
                    best, bd = sid, dist
            if best is None or bd > 1.6:
                continue
            s = spec.slot(best)
            out.append(make_defect(f"D{start + k:02d}", "prong_defect", policy, role=s.role,
                                   zone_kind=_zone_kind(spec, s.zone_id), slot_id=best, zone_id=s.zone_id,
                                   confidence=b.conf, source_module="detector", bbox=b.bbox, uncertain=uncertain,
                                   evidence=f"prong_defect box conf {b.conf:.2f}"))
        elif b.cls == "scratch":
            zk = "metal_front"
            length_design = math.hypot(b.bbox[2] - b.bbox[0], b.bbox[3] - b.bbox[1])
            if H is not None:
                dx, dy = design_point(H, cx, cy)
                if zmask is not None:
                    xi, yi = int(round(dx)), int(round(dy))
                    if 0 <= yi < zmask.shape[0] and 0 <= xi < zmask.shape[1] and zmask[yi, xi] in VALUE_TO_KIND:
                        zk = VALUE_TO_KIND[int(zmask[yi, xi])]
                p1 = design_point(H, b.bbox[0], b.bbox[1])
                p2 = design_point(H, b.bbox[2], b.bbox[3])
                length_design = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
            if zk in ("centre_setting", "setting"):
                zk = "metal_front"  # a scratch is on metal even when it passes a setting
            ext = extent_scratch(length_design, spec.canonical_size, policy)
            out.append(make_defect(f"D{start + k:02d}", "scratch", policy, zone_kind=zk, zone_id=zk, extent=ext,
                                   confidence=b.conf, source_module="detector", bbox=b.bbox, uncertain=uncertain,
                                   evidence=f"scratch box conf {b.conf:.2f}, ~{length_design:.0f} design px"))
    return out


def anomaly_defects(regions: list[dict], policy: Policy, start: int = 0) -> list[Defect]:
    """Anomaly-map regions (already masked to metal/setting zones) → surface_anomaly defects."""
    out = []
    for k, r in enumerate(regions):
        ext = extent_area(r["area_frac"], policy)
        out.append(make_defect(f"D{start + k:02d}", "surface_anomaly", policy, zone_kind=r["zone_kind"],
                               zone_id=r["zone_kind"], slot_id=r.get("slot_id"), extent=ext,
                               confidence=float(min(1.0, r["score_norm"])), source_module="anomaly",
                               bbox=r["bbox"], uncertain=r.get("uncertain", False),
                               evidence=f"anomaly score {r['score']:.2f} (thr {r['threshold']:.2f}), "
                                        f"area {r['area_frac']:.3%} of piece"))
    return out


def deduplicate(defects: list[Defect]) -> list[Defect]:
    """One defect per (type, slot) for slot-bound types; keep the most confident, prefer certain ones."""
    best: dict[tuple, Defect] = {}
    rest: list[Defect] = []
    for d in defects:
        if d.slot_id is None or d.type == "surface_anomaly":
            rest.append(d)
            continue
        key = (d.type, d.slot_id)
        cur = best.get(key)
        if cur is None or (cur.uncertain and not d.uncertain) or (cur.uncertain == d.uncertain and
                                                                   d.confidence > cur.confidence):
            best[key] = d
    merged = list(best.values()) + rest
    for i, d in enumerate(merged):
        d.defect_id = f"D{i:02d}"
    return merged
