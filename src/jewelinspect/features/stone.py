"""Per-stone features (S2): one row per expected slot per image.

The *same* function runs while building ``stone_features.csv`` for EDA/training and inside slot
verification at inspection time, so the stage-2 classifier always sees features computed by identical
code (no train/inference skew).

Groups (spec §5):
- observed geometry: matched, det_conf, x, y, diameter, aspect, ellipticity, offset_norm, offset_angle,
  diam_ratio — all relative to the slot projected through the registration;
- appearance: Lab means, ΔE2000 vs the spec colour, local contrast, glare fraction, dark fraction,
  sharpness, LBP entropy (micro-texture: facets vs a smooth empty seat), GLCM contrast;
- layout: nearest-neighbour spacing ÷ diameter and its deviation from the spec spacing.
"""

from __future__ import annotations

import math

import cv2
import numpy as np

# Numeric columns the stage-2 classical models use (order matters for saved models).
FEATURE_COLUMNS: tuple[str, ...] = (
    "matched", "det_conf", "is_empty_box", "aspect", "ellipticity", "offset_norm", "offset_norm_tol",
    "diam_ratio", "L_mean", "a_mean", "b_mean", "delta_e", "local_contrast", "glare_fraction",
    "dark_fraction", "centre_ratio", "sharpness", "lbp_entropy", "glcm_contrast", "nn_spacing_norm",
    "spacing_dev", "ring_score",
)


def _disc(shape: tuple[int, int], cx: float, cy: float, r: float) -> tuple[slice, slice, np.ndarray] | None:
    h, w = shape[:2]
    R = int(math.ceil(r))
    x0, x1, y0, y1 = max(0, int(cx) - R), min(w, int(cx) + R + 1), max(0, int(cy) - R), min(h, int(cy) + R + 1)
    if x1 - x0 < 2 or y1 - y0 < 2:
        return None
    yy, xx = np.mgrid[y0:y1, x0:x1]
    m = (xx - cx) ** 2 + (yy - cy) ** 2 <= r * r
    if not m.any():
        return None
    return slice(y0, y1), slice(x0, x1), m


def texture_features(gray: np.ndarray, cx: float, cy: float, r: float, size: int = 32) -> dict[str, float]:
    """LBP-histogram entropy and GLCM contrast of the stone crop (resized to ``size`` px).

    Facets create many different local patterns (high LBP entropy); an empty seat or a glare blob is
    smooth (low entropy). GLCM contrast measures how strongly neighbouring grey levels differ."""
    from skimage.feature import graycomatrix, graycoprops, local_binary_pattern

    R = max(2, int(round(r)))
    x0, y0 = int(round(cx)) - R, int(round(cy)) - R
    h, w = gray.shape[:2]
    if x0 < 0 or y0 < 0 or x0 + 2 * R > w or y0 + 2 * R > h:
        pad = cv2.copyMakeBorder(gray, R, R, R, R, cv2.BORDER_REFLECT)
        crop = pad[y0 + R:y0 + 3 * R, x0 + R:x0 + 3 * R]
    else:
        crop = gray[y0:y0 + 2 * R, x0:x0 + 2 * R]
    if crop.size == 0:
        return {"lbp_entropy": 0.0, "glcm_contrast": 0.0}
    crop = cv2.resize(crop, (size, size), interpolation=cv2.INTER_AREA)
    lbp = local_binary_pattern(crop, P=8, R=1, method="uniform")
    hist, _ = np.histogram(lbp, bins=np.arange(11), density=True)
    hist = hist[hist > 0]
    ent = float(-(hist * np.log2(hist)).sum())
    q = (crop // 16).astype(np.uint8)
    glcm = graycomatrix(q, distances=[1], angles=[0, np.pi / 2], levels=16, symmetric=True, normed=True)
    return {"lbp_entropy": ent, "glcm_contrast": float(graycoprops(glcm, "contrast").mean())}


def appearance_features(img: np.ndarray, lab: np.ndarray, gray: np.ndarray, glare: np.ndarray,
                        cx: float, cy: float, r: float, spec_lab: np.ndarray | None) -> dict[str, float]:
    """Colour, contrast, glare, darkness, sharpness and texture inside a disc of radius ``r``."""
    from jewelinspect.models.classical import ring_completeness, seat_emptiness
    from jewelinspect.preprocess.color import delta_e

    out = {"L_mean": 0.0, "a_mean": 0.0, "b_mean": 0.0, "delta_e": 0.0, "local_contrast": 0.0,
           "glare_fraction": 0.0, "dark_fraction": 0.0, "centre_ratio": 1.0, "sharpness": 0.0,
           "lbp_entropy": 0.0, "glcm_contrast": 0.0, "ring_score": 0.0}
    d = _disc(gray.shape, cx, cy, max(1.0, 0.6 * r))
    if d is None:
        return out
    ys, xs, m = d
    labd = lab[ys, xs][m]
    L, a, b = labd.mean(axis=0)
    out.update({"L_mean": float(L), "a_mean": float(a), "b_mean": float(b)})
    if spec_lab is not None:
        out["delta_e"] = delta_e(np.array([L, a, b]), spec_lab)
    g = gray[ys, xs].astype(np.float32)
    out["local_contrast"] = float(g[m].std())
    out["glare_fraction"] = float((glare[ys, xs][m] > 0).mean()) if glare is not None else 0.0
    lap = cv2.Laplacian(g, cv2.CV_32F)
    out["sharpness"] = float(lap[m].var())
    gf = gray.astype(np.float32) / 255.0
    _, dark, ratio = seat_emptiness(gf, cx, cy, r)
    out["dark_fraction"] = float(dark)
    out["centre_ratio"] = float(min(ratio, 5.0))
    out["ring_score"] = float(ring_completeness(gf, cx, cy, r))
    out.update(texture_features(gray, cx, cy, r))
    return out


def geometry_features(det, ref_xy: tuple[float, float], ref_size: float, dexp: float, size_bias: float,
                      expected_aspect: float, tol_offset: float) -> dict[str, float]:
    """Observed position/size of the matched box relative to the projected slot (nan-free)."""
    if det is None:
        return {"matched": 0.0, "det_conf": 0.0, "is_empty_box": 0.0, "obs_x": float("nan"), "obs_y": float("nan"),
                "obs_diameter": 0.0, "aspect": 1.0, "ellipticity": 0.0, "offset_px": 0.0, "offset_norm": 0.0,
                "offset_norm_tol": 0.0, "offset_angle": 0.0, "diam_ratio": 1.0}
    x1, y1, x2, y2 = det.bbox
    bw, bh = max(x2 - x1, 1e-6), max(y2 - y1, 1e-6)
    aspect = float(min(bw, bh) / max(bw, bh))
    cx, cy = det.centre
    off = math.hypot(cx - ref_xy[0], cy - ref_xy[1])
    on = off / max(dexp, 1e-6)
    return {"matched": 1.0, "det_conf": float(det.conf), "is_empty_box": float(det.cls == "empty_setting"),
            "obs_x": float(cx), "obs_y": float(cy), "obs_diameter": float(det.diameter), "aspect": aspect,
            "ellipticity": float(max(0.0, 1.0 - aspect / max(expected_aspect, 1e-6))),
            "offset_px": float(off), "offset_norm": float(on), "offset_norm_tol": float(on / max(tol_offset, 1e-6)),
            "offset_angle": float(math.degrees(math.atan2(cy - ref_xy[1], cx - ref_xy[0]))),
            "diam_ratio": float(det.diameter / max(ref_size, 1e-6) / max(size_bias, 1e-6))}


def layout_features(obs_xy: np.ndarray, matched: np.ndarray, proj_xy: np.ndarray, dexp: np.ndarray) -> list[dict]:
    """Nearest-neighbour spacing of each slot's stone (observed if matched, else projected) ÷ diameter,
    and its deviation from the spacing the spec predicts."""
    n = len(proj_xy)
    pos = np.where(matched[:, None], obs_xy, proj_xy)
    out = []
    for i in range(n):
        if n < 2:
            out.append({"nn_spacing_norm": 0.0, "spacing_dev": 0.0})
            continue
        dp = np.linalg.norm(pos - pos[i], axis=1)
        de = np.linalg.norm(proj_xy - proj_xy[i], axis=1)
        dp[i] = de[i] = np.inf
        out.append({"nn_spacing_norm": float(dp.min() / max(dexp[i], 1e-6)),
                    "spacing_dev": float((dp.min() - de.min()) / max(dexp[i], 1e-6))})
    return out


def feature_vector(f: dict[str, float]) -> np.ndarray:
    """Features in FEATURE_COLUMNS order (missing → 0)."""
    return np.array([float(f.get(c, 0.0)) if np.isfinite(f.get(c, 0.0)) else 0.0 for c in FEATURE_COLUMNS],
                    np.float32)
