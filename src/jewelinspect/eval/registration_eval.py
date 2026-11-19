"""Registration evaluation on synthetic images with known homographies (spec §7).

For every image we compare the slot centres projected by the estimated homography with the slot centres
projected by the *true* homography stored in the metadata:
- error in pixels and in % of the true slot diameter (mean over the slots of the image);
- failure = mean error > 0.25 × diameter, or no transform found.
Reported per strategy (A appearance, B geometry, auto = what the pipeline picks), per lighting, view bin
and design. Data source: synthetic.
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

from jewelinspect.preprocess.register import apply_h, local_scale

log = logging.getLogger(__name__)
FAIL_FRAC = 0.25


@lru_cache(maxsize=16)
def _inspector(design_id: str, designs_root: str):
    from jewelinspect.inspect.pipeline import ClassicalDetector, Inspector

    return Inspector.for_design(design_id, designs_root=Path(designs_root), detector=ClassicalDetector())


def true_slot_geometry(meta: dict, xy: np.ndarray, d: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """True projected slot centres and diameters (image px).

    We use the per-slot ``expected_xy`` / ``expected_diameter_px`` written by the renderer, which were
    computed with the exact homography. (Datasets generated before the Phase-4 fix stored
    ``H_design_to_image`` rounded to 4 decimals, which corrupts its perspective terms.)"""
    if meta.get("slots") and all("expected_xy" in s for s in meta["slots"]):
        p = np.array([s["expected_xy"] for s in meta["slots"]], float)
        dd = np.array([s["expected_diameter_px"] for s in meta["slots"]], float)
        return p, dd
    H_true = np.array(meta["H_design_to_image"], float)
    return apply_h(H_true, xy), d * local_scale(H_true, xy)


def _errors(H_est: np.ndarray | None, p_true: np.ndarray, d_true: np.ndarray, xy: np.ndarray) -> tuple[float, float, float]:
    """(mean error px, mean error ÷ diameter, mean error ÷ diameter ignoring slot identity).

    The last one matches estimated to true positions with the Hungarian algorithm: if it is small while
    the identity-aware error is large, the layout was found but the slot *labels* are rotated (a
    symmetric-design ambiguity), not a geometric failure."""
    if H_est is None:
        return float("nan"), float("nan"), float("nan")
    from scipy.optimize import linear_sum_assignment

    p_est = apply_h(H_est, xy)
    err = np.linalg.norm(p_est - p_true, axis=1)
    C = np.linalg.norm(p_est[:, None] - p_true[None], axis=2) / d_true[None]
    r, c = linear_sum_assignment(C)
    return float(err.mean()), float((err / d_true).mean()), float(C[r, c].mean())


def evaluate_image(args: tuple[str, str, str, str]) -> dict:
    img_path, meta_path, designs_root, data_source = args
    import cv2

    from jewelinspect.preprocess.aruco import detect_markers, marker_mask, tray_info
    from jewelinspect.preprocess.register import register_geometry
    from jewelinspect.preprocess.segment import piece_mask

    meta = json.loads(Path(meta_path).read_text(encoding="utf-8"))
    insp = _inspector(meta["design_id"], designs_root)
    spec = insp.spec
    img = cv2.imread(img_path)
    xy = np.array([(s.x, s.y) for s in spec.slots], float)
    d = np.array([s.diameter for s in spec.slots], float)
    p_true, d_true = true_slot_geometry(meta, xy, d)
    t0 = time.perf_counter()
    found = detect_markers(img)
    rot = 0.0
    if found:
        ti = tray_info(img, 40.0 if data_source == "synthetic" else 128.0)
        rot = ti.rotation_deg or 0.0
    pm, _ = piece_mask(img, exclude=marker_mask(img.shape, found) if found else None)
    dets = insp.detector.detect(img, spec, pm)
    t_det = time.perf_counter() - t0
    insp._piece, insp._rotation_prior = pm, rot
    out = {"image_id": meta["image_id"], "split": meta["split"], "design": meta["design_id"],
           "lighting": meta["lighting"], "view_bin": meta["view_bin"], "background": meta["background"],
           "data_source": data_source, "n_slots": len(xy), "n_detections": len(dets), "t_detect_s": round(t_det, 3)}
    t = time.perf_counter()
    rb = register_geometry(spec, dets, (img.shape[1], img.shape[0]), appearance_score=insp._colour_score(img),
                           rotation_center_deg=rot)
    out["t_B_s"] = round(time.perf_counter() - t, 3)
    t = time.perf_counter()
    ra = insp.registrar_a.register(img, pm, dets, rot) if insp.registrar_a is not None else None
    out["t_A_s"] = round(time.perf_counter() - t, 3)
    auto = insp._register(img, dets)
    for name, r in (("B", rb), ("A", ra), ("auto", auto)):
        H = None if r is None else r.H
        px, frac, set_frac = _errors(H, p_true, d_true, xy)
        out[f"{name}_err_px"] = px
        out[f"{name}_err_frac"] = frac
        out[f"{name}_set_err_frac"] = set_frac
        out[f"{name}_label_permuted"] = bool(np.isfinite(frac) and frac > FAIL_FRAC and set_frac <= FAIL_FRAC)
        out[f"{name}_fail"] = bool(H is None or not np.isfinite(frac) or frac > FAIL_FRAC)
        out[f"{name}_method"] = None if r is None else r.method
        out[f"{name}_ambiguous"] = None if r is None else bool(r.ambiguous)
    return out


def run(dataset: Path, splits: list[str], designs_root: Path | None = None, workers: int = 3,
        data_source: str = "synthetic", limit: int | None = None) -> pd.DataFrame:
    from jewelinspect.synth.outputs import read_manifest

    dataset = Path(dataset)
    droot = str(designs_root or dataset / "designs")
    rows = [r for r in read_manifest(dataset) if r["split"] in splits]
    if limit:
        rows = rows[:limit]
    args = [(str(dataset / r["path"]), str(dataset / r["meta_path"]), droot, data_source) for r in rows]
    if workers > 1:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            out = list(ex.map(evaluate_image, args, chunksize=4))
    else:
        out = [evaluate_image(a) for a in args]
    return pd.DataFrame(out)


def summarise(df: pd.DataFrame, by: str) -> pd.DataFrame:
    rows = []
    for key, g in df.groupby(by):
        for s in ("A", "B", "auto"):
            ok = g[f"{s}_err_frac"].notna()
            rows.append({by: key, "strategy": s, "n_images": len(g),
                         "mean_err_px": float(g.loc[ok, f"{s}_err_px"].mean()) if ok.any() else float("nan"),
                         "median_err_pct_diam": float(100 * g.loc[ok, f"{s}_err_frac"].median()) if ok.any() else float("nan"),
                         "failure_rate": float(g[f"{s}_fail"].mean()),
                         "label_permuted_rate": float(g[f"{s}_label_permuted"].mean())
                         if f"{s}_label_permuted" in g else float("nan")})
    return pd.DataFrame(rows)
