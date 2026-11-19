"""Batch inspection over a dataset split, for the full system, its ablations and the design-agnostic baseline.

Each image produces one compact row (ids, ground truth, prediction, per-slot and per-defect lists as JSON,
registration quality vs truth, latency). Every experiment in ``eval/experiments.py`` computes its metrics
from these rows, so one run feeds several experiments and every number is traceable to a run file in
``results/runs/``.

Variants (spec §8 ablations): no registration, no glare mask, no CLAHE, SAHI on/off, no stage-2,
registration A vs B, no empty_setting class, classical detector, and the design-agnostic baseline
(detector only: count stones, no registration, no slot identity, no role-aware severity).
"""

from __future__ import annotations

import json
import logging
import time
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

log = logging.getLogger(__name__)

VARIANTS: dict[str, dict] = {
    "full": {},
    "no_stage2": {"stage2": "none"},
    "no_anomaly": {"anomaly": "none"},
    "sahi": {"sahi": True},
    "no_registration": {"registration": "none"},
    "reg_A": {"registration": "A"},
    "reg_B": {"registration": "B"},
    "no_glare": {"use_glare": False},
    "no_clahe": {"use_clahe": False},
    "no_empty_class": {"drop_empty_class": True},
    "classical_detector": {"detector": "classical", "stage2": "none", "anomaly": "none"},
    "agnostic": {"agnostic": True},
}


@lru_cache(maxsize=24)
def _inspector(design_id: str, designs_root: str, variant_json: str):
    from jewelinspect.inspect.factory import build_inspector

    v = json.loads(variant_json)
    kw = {k: v[k] for k in ("registration", "use_glare", "use_clahe", "drop_empty_class") if k in v}
    return build_inspector(design_id, detector=v.get("detector", "auto"), stage2=v.get("stage2", "auto"),
                           anomaly=v.get("anomaly", "auto"), designs_root=Path(designs_root), sahi=v.get("sahi"), **kw)


def gt_summary(meta: dict) -> dict:
    slots = [{"slot_id": s["slot_id"], "role": s["role"], "status": s["status"], "offset_norm": s.get("offset_norm"),
              "diam_ratio": s.get("diam_ratio"), "hard_negative": s.get("hard_negative") or "",
              "true_diameter_px": s.get("true_diameter_px")} for s in meta.get("slots", [])]
    surf = [s.get("kind") for s in meta.get("surface_defects", [])]
    return {"gt_decision": meta.get("gt_decision"), "gt_defect_types": [d["type"] for d in meta.get("defects", [])],
            "gt_surface_kinds": surf, "gt_slots": slots,
            "gt_missing": sum(s["status"] == "missing" for s in slots),
            "gt_misaligned": sum(s["status"] == "misaligned" for s in slots)}


def agnostic_row(args: tuple) -> dict:
    """Design-agnostic baseline: detector only. Count stones; any shortfall → REWORK; a confident prong/scratch
    box → REWORK; otherwise PASS. No registration, no slot identity, no role-aware severity (E2)."""
    img_path, meta, designs_root, variant_json = args
    from jewelinspect.inspect.pipeline import load_image
    from jewelinspect.models.detector import load_default_detector

    insp = _inspector(meta["design_id"], designs_root, json.dumps({"stage2": "none", "anomaly": "none"}))
    det = load_default_detector() or insp.detector
    t0 = time.perf_counter()
    img = load_image(img_path)
    dets = det.detect(img, insp.spec, None) if img is not None else []
    conf = insp.cfg.get("inspect", {}).get("agnostic_conf", 0.5)
    stones = sum(1 for d in dets if d.cls == "stone" and d.conf >= conf)
    defect_boxes = sum(1 for d in dets if d.cls in ("prong_defect", "scratch") and d.conf >= conf)
    expected = insp.spec.expected_count
    decision = "REWORK" if (stones < expected or defect_boxes) else "PASS"
    return {"decision": decision, "found_count": stones, "expected_count": expected, "agnostic_missing_pred": stones < expected,
            "latency_ms": json.dumps({"total": round(1000 * (time.perf_counter() - t0), 1)}),
            "model_versions": json.dumps({"detector": f"{det.name}:{det.version}", "mode": "design-agnostic"})}


def inspect_row(args: tuple) -> dict:
    img_path, meta_path, designs_root, variant_json = args
    from jewelinspect.eval.registration_eval import true_slot_geometry
    from jewelinspect.preprocess.register import apply_h

    meta = json.loads(Path(meta_path).read_text(encoding="utf-8"))
    v = json.loads(variant_json)
    base = {"image_id": meta["image_id"], "split": meta["split"], "design": meta["design_id"],
            "lighting": meta["lighting"], "view_bin": meta["view_bin"], "piece_id": meta["piece_id"],
            "background": meta.get("background"), "state": meta.get("state"), "capture_kind": meta.get("capture_kind"),
            "tilt_deg": meta.get("camera", {}).get("tilt_deg"),
            "corruption": (f"{meta['corruption']['type']}{meta['corruption']['level']}" if meta.get("corruption") else ""),
            "data_source": meta.get("data_source", "synthetic")}
    gt = gt_summary(meta)
    row = {**base, **{k: (json.dumps(val) if isinstance(val, (list, dict)) else val) for k, val in gt.items()}}
    if v.get("agnostic"):
        row.update(agnostic_row((img_path, meta, designs_root, variant_json)))
        return row
    insp = _inspector(meta["design_id"], designs_root, variant_json)
    t0 = time.perf_counter()
    try:
        res, art = insp.inspect_full(img_path, data_source=base["data_source"], piece_id=meta["piece_id"])
    except Exception as exc:  # noqa: BLE001 - one bad image must not stop a batch; it is recorded
        log.exception("inspection failed on %s", img_path)
        row.update({"decision": "ERROR", "error": f"{type(exc).__name__}: {exc}"})
        return row
    wall = time.perf_counter() - t0
    spec = insp.spec
    reg_err = float("nan")
    if art.H is not None and meta.get("slots"):
        xy = np.array([(s.x, s.y) for s in spec.slots], float)
        d = np.array([s.diameter for s in spec.slots], float)
        p_true, d_true = true_slot_geometry(meta, xy, d)
        reg_err = float((np.linalg.norm(apply_h(art.H, xy) - p_true, axis=1) / d_true).mean())
    slots = [[sv.slot_id, sv.role, sv.status, bool(sv.uncertain), sv.uncertain_alt_status,
              None if sv.offset_norm is None else round(sv.offset_norm, 4),
              None if sv.diam_ratio is None else round(sv.diam_ratio, 4),
              round(float(sv.features.get("glare_fraction", 0.0)), 4),
              None if sv.observed is None else round(sv.observed.confidence, 3),
              {k: round(p, 4) for k, p in sv.stage2_probs.items()}] for sv in res.slots]
    defects = [[d.type, d.slot_id, d.role, d.zone_id, d.level, round(d.severity, 4), round(d.extent, 4), bool(d.uncertain),
                round(d.confidence, 3), d.source_module] for d in res.defects]
    row.update({
        "decision": res.decision, "decision_if_defect": res.uncertainty.decision_if_defect,
        "decision_if_not_defect": res.uncertainty.decision_if_not_defect, "quality_score": res.quality_score,
        "found_count": res.found_count, "expected_count": res.expected_count, "n_extra": len(res.extra_detections),
        "triggers": json.dumps(res.uncertainty.triggers), "quality_flags": json.dumps(res.quality_flags),
        "reg_method": res.registration.method, "reg_ok": res.registration.ok,
        "reg_iou": res.registration.silhouette_iou, "reg_err_frac": reg_err,
        "anomaly_score": res.anomaly_score, "slots": json.dumps(slots), "defects": json.dumps(defects),
        "latency_ms": json.dumps(res.latency_ms), "wall_s": round(wall, 3),
        "model_versions": json.dumps(res.model_versions), "config_hash": res.config_hash, "error": res.error or ""})
    return row


def run_variant(dataset: Path, splits: list[str], variant: str = "full", workers: int = 3, limit: int | None = None,
                designs_root: Path | None = None, save: bool = True, tag: str = "") -> pd.DataFrame:
    """Inspect every kept image of ``splits`` with one variant; saves ``results/runs/<ds>__<variant>__<splits>.csv.gz``."""
    from jewelinspect.config import get_paths
    from jewelinspect.synth.outputs import read_manifest

    dataset = Path(dataset)
    rows = [r for r in read_manifest(dataset) if r["split"] in splits]
    clean = get_paths().processed / dataset.name / "clean_manifest.csv"
    if clean.exists():
        keep = set(pd.read_csv(clean).query("keep")["image_id"])
        rows = [r for r in rows if r["image_id"] in keep]
    if limit:
        # deterministic subsample spread over designs (not just the first design alphabetically)
        rows = sorted(rows, key=lambda r: (hash_key(r["image_id"]), r["image_id"]))[:limit]
    vj = json.dumps(VARIANTS[variant], sort_keys=True)
    droot = str(designs_root or dataset / "designs")
    args = [(str(dataset / r["path"]), str(dataset / r["meta_path"]), droot, vj) for r in rows]
    t0 = time.time()
    if workers > 1 and len(args) > 4:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            out = list(ex.map(inspect_row, args, chunksize=2))
    else:
        out = [inspect_row(a) for a in args]
    df = pd.DataFrame(out)
    df["variant"] = variant
    log.info("variant %s on %s: %d images in %.0fs", variant, "+".join(splits), len(df), time.time() - t0)
    if save:
        d = get_paths().results / "runs"
        d.mkdir(parents=True, exist_ok=True)
        df.to_csv(d / f"{dataset.name}__{variant}__{'+'.join(splits)}{tag}.csv.gz", index=False)
    return df


def hash_key(s: str) -> str:
    import hashlib

    return hashlib.sha256(s.encode()).hexdigest()


def load_run(dataset_name: str, variant: str, splits: list[str], tag: str = "") -> pd.DataFrame | None:
    from jewelinspect.config import get_paths

    p = get_paths().results / "runs" / f"{dataset_name}__{variant}__{'+'.join(splits)}{tag}.csv.gz"
    return pd.read_csv(p) if p.exists() else None
