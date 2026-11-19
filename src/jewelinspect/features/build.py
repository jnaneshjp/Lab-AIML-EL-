"""Build ``stone_features.csv``: one row per expected slot per image, plus rows for unassigned detections.

Each image goes through the real inspection front-end (quality gate → ArUco → segmentation → detector →
registration → slot verification), so the features are exactly what the inspector sees at run time —
including the effect of registration errors. The ground truth (status, offset, size ratio, hard
negatives) comes from the image's meta file and is used only as the *target* column, never as input.

Rows whose registration failed are kept but marked (``reg_ok = 0``, ``reg_err_frac``); training code
decides what to do with them and says so.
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

CONTEXT_COLUMNS = ("image_id", "piece_id", "design", "data_source", "split", "slot_id", "role", "zone_id",
                   "lighting", "view_bin", "shape", "background", "detector")


@lru_cache(maxsize=16)
def _inspector(design_id: str, designs_root: str, detector: str):
    from jewelinspect.inspect.factory import build_inspector

    return build_inspector(design_id, detector=detector, stage2="none", anomaly="none",
                           designs_root=Path(designs_root))


def image_rows(args: tuple[str, str, str, str, str]) -> list[dict]:
    """Feature rows of one image (slot rows first, then unassigned detections)."""
    return image_rows_and_crops(args)[0]


def image_rows_and_crops(args: tuple[str, str, str, str, str]) -> tuple[list[dict], np.ndarray]:
    """Feature rows plus one slot crop (k × expected diameter, as stage-2 sees it) per slot row."""
    img_path, meta_path, designs_root, detector, data_source = args[:5]
    from jewelinspect.config import load_config
    from jewelinspect.eval.registration_eval import true_slot_geometry
    from jewelinspect.preprocess.register import apply_h
    from jewelinspect.preprocess.tiles import slot_crop

    meta = json.loads(Path(meta_path).read_text(encoding="utf-8"))
    insp = _inspector(meta["design_id"], designs_root, detector)
    spec = insp.spec
    t0 = time.perf_counter()
    res, art = insp.inspect_full(img_path, data_source=data_source, piece_id=meta.get("piece_id"))
    dt = time.perf_counter() - t0
    gt = {s["slot_id"]: s for s in meta.get("slots", [])}
    xy = np.array([(s.x, s.y) for s in spec.slots], float)
    d = np.array([s.diameter for s in spec.slots], float)
    reg_err = float("nan")
    if art.H is not None and gt:
        p_true, d_true = true_slot_geometry(meta, xy, d)
        reg_err = float((np.linalg.norm(apply_h(art.H, xy) - p_true, axis=1) / d_true).mean())
    base = {"image_id": meta["image_id"], "piece_id": meta.get("piece_id"), "design": meta["design_id"],
            "data_source": data_source, "split": meta.get("split"), "lighting": meta.get("lighting"),
            "view_bin": meta.get("view_bin"), "background": meta.get("background"), "detector": insp.detector.name,
            "reg_method": res.registration.method, "reg_ok": int(res.registration.ok),
            "reg_err_frac": reg_err, "reg_silhouette_iou": res.registration.silhouette_iou,
            "image_decision": res.decision, "image_gt_decision": meta.get("gt_decision"),
            "inspect_seconds": round(dt, 3)}
    rows = []
    for v in res.slots:
        s = spec.slot(v.slot_id)
        g = gt.get(v.slot_id, {})
        r = dict(base)
        r.update({"slot_id": v.slot_id, "role": s.role, "zone_id": s.zone_id, "shape": s.shape,
                  "exp_colour": s.colour_name, "tol_offset": s.tol_offset, "tol_size": s.tol_size,
                  "pred_status": v.status, "pred_uncertain": int(v.uncertain)})
        r.update(v.features)
        r.update({"gt_status": g.get("status"), "gt_present": int(bool(g.get("present", True))),
                  "gt_offset_norm": g.get("offset_norm"), "gt_diam_ratio": g.get("diam_ratio"),
                  "gt_colour": g.get("colour_name"), "gt_axis_ratio": g.get("axis_ratio"),
                  "gt_hard_negative": g.get("hard_negative") or "",
                  "gt_prong_bad": int(any(p != "ok" for p in g.get("prongs", [])))})
        rows.append(r)
    pre = load_config("default")["preprocess"]
    k, size = float(pre.get("crop_k", 2.0)), int(pre.get("crop_size", 64))
    crops = (np.stack([slot_crop(art.image, v.expected_xy[0], v.expected_xy[1], v.expected_diameter, k, size)
                       for v in res.slots]) if res.slots and art.image is not None
             else np.zeros((0, size, size, 3), np.uint8))
    # unassigned detections (stone-like boxes that matched no slot)
    used = {(round(v.observed.centre[0], 1), round(v.observed.centre[1], 1)) for v in res.slots if v.observed}
    for det in art.detections:
        if det.cls not in ("stone", "empty_setting"):
            continue
        if (round(det.centre[0], 1), round(det.centre[1], 1)) in used:
            continue
        r = dict(base)
        r.update({"slot_id": "", "role": "", "zone_id": "", "shape": "", "pred_status": "unassigned",
                  "matched": 1.0, "det_conf": det.conf, "is_empty_box": float(det.cls == "empty_setting"),
                  "obs_x": det.centre[0], "obs_y": det.centre[1], "obs_diameter": det.diameter,
                  "gt_status": "unassigned"})
        rows.append(r)
    return rows, crops


def build_features(dataset: Path, out: Path | None = None, splits: list[str] | None = None, detector: str = "auto",
                   workers: int = 3, limit: int | None = None, data_source: str = "synthetic") -> Path:
    """Write ``data/processed/<dataset>/stone_features.csv`` (+ a JSON summary in results/)."""
    from jewelinspect.config import get_paths
    from jewelinspect.synth.outputs import read_manifest

    dataset = Path(dataset)
    rows = read_manifest(dataset)
    clean = get_paths().processed / dataset.name / "clean_manifest.csv"
    if clean.exists():  # use only images the cleaning step kept
        keep = set(pd.read_csv(clean).query("keep")["image_id"])
        rows = [r for r in rows if r["image_id"] in keep]
    if splits:
        rows = [r for r in rows if r["split"] in splits]
    if limit:
        rows = rows[:limit]
    args = [(str(dataset / r["path"]), str(dataset / r["meta_path"]), str(dataset / "designs"), detector, data_source)
            for r in rows]
    t0 = time.time()
    if workers > 1 and len(args) > 8:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            parts = list(ex.map(image_rows_and_crops, args, chunksize=4))
    else:
        parts = [image_rows_and_crops(a) for a in args]
    rows_all, crops_all = [], []
    n_crops = 0
    for rows_i, crops_i in parts:
        j = 0
        for r in rows_i:
            if r["slot_id"]:
                r["crop_idx"] = n_crops + j
                j += 1
            else:
                r["crop_idx"] = -1
            rows_all.append(r)
        crops_all.append(crops_i)
        n_crops += len(crops_i)
    df = pd.DataFrame(rows_all)
    out = Path(out) if out else get_paths().processed / dataset.name / "stone_features.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False)
    # slot crops for the stage-2 CNN, row-aligned through ``crop_idx``
    np.savez_compressed(out.with_name(out.stem.replace("stone_features", "slot_crops") + ".npz"),
                        crops=np.concatenate(crops_all) if crops_all else np.zeros((0, 64, 64, 3), np.uint8))
    slots = df[df["slot_id"] != ""]
    summary = {"data_source": data_source, "dataset": dataset.name, "n_images": len(rows), "n_rows": len(df),
               "n_slot_rows": int(len(slots)), "n_unassigned_rows": int((df["slot_id"] == "").sum()),
               "detector": sorted(df["detector"].dropna().unique().tolist()),
               "seconds": round(time.time() - t0, 1),
               "registration_ok_rate": float(slots.groupby("image_id")["reg_ok"].first().mean()) if len(slots) else 0.0,
               "gt_status_counts": slots["gt_status"].value_counts().to_dict(),
               "slot_accuracy_vs_gt": float((slots["pred_status"].replace({"unverified": "missing"})
                                             == slots["gt_status"]).mean()) if len(slots) else 0.0}
    res = get_paths().results
    res.mkdir(parents=True, exist_ok=True)
    (res / f"features_{dataset.name}.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    log.info("stone features: %d rows from %d images in %.0fs → %s", len(df), len(rows), time.time() - t0, out)
    return out
