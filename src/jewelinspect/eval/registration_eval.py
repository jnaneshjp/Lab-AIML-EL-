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


def _errors(H_est: np.ndarray | None, H_true: np.ndarray, xy: np.ndarray, d: np.ndarray) -> tuple[float, float]:
    if H_est is None:
        return float("nan"), float("nan")
    p_est, p_true = apply_h(H_est, xy), apply_h(H_true, xy)
    err = np.linalg.norm(p_est - p_true, axis=1)
    diam = d * local_scale(H_true, xy)
    return float(err.mean()), float((err / diam).mean())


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
    H_true = np.array(meta["H_design_to_image"], float)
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
        px, frac = _errors(H, H_true, xy, d)
        out[f"{name}_err_px"] = px
        out[f"{name}_err_frac"] = frac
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
                         "failure_rate": float(g[f"{s}_fail"].mean())})
    return pd.DataFrame(rows)
