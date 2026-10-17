"""Piece segmentation: which pixels belong to the jewellery piece, not the background.

Method (simple and explainable): estimate the background colour from the image border, measure each
pixel's colour distance from it (Lab), threshold with Otsu, then clean up with morphology and keep
large connected components. This works on white, grey, black velvet, cloth and the tray because the
*border* tells us what the background looks like in this particular photo.

We also report how many large components there are (two pieces in frame?) and whether the piece
touches the image border (partly out of frame?). Both become quality flags.
"""

from __future__ import annotations

import cv2
import numpy as np


def piece_mask(img: np.ndarray, min_area_frac: float = 0.004,
               exclude: np.ndarray | None = None) -> tuple[np.ndarray, dict]:
    """``exclude``: pixels that are known not to be the piece (e.g. ArUco tray markers)."""
    h, w = img.shape[:2]
    small_scale = 320.0 / max(h, w)
    small = cv2.resize(img, (max(8, int(w * small_scale)), max(8, int(h * small_scale))), interpolation=cv2.INTER_AREA)
    lab = cv2.cvtColor(cv2.GaussianBlur(small, (5, 5), 0), cv2.COLOR_BGR2LAB).astype(np.float32)
    b = max(2, int(0.04 * small.shape[0]))
    border = np.concatenate([lab[:b].reshape(-1, 3), lab[-b:].reshape(-1, 3), lab[:, :b].reshape(-1, 3),
                             lab[:, -b:].reshape(-1, 3)])
    bg = np.median(border, axis=0)
    dist = np.linalg.norm(lab - bg[None, None, :], axis=2)
    # Local texture also separates metal/stones from smooth backgrounds.
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY).astype(np.float32)
    tex = cv2.GaussianBlur(np.abs(cv2.Laplacian(gray, cv2.CV_32F)), (5, 5), 0)
    border_tex = np.concatenate([tex[:b].ravel(), tex[-b:].ravel(), tex[:, :b].ravel(), tex[:, -b:].ravel()])
    score = dist + 0.5 * np.clip(tex - np.percentile(border_tex, 95), 0, None)
    s8 = np.clip(score * (255.0 / max(score.max(), 1e-6)), 0, 255).astype(np.uint8)
    thr, m = cv2.threshold(s8, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, k, iterations=2)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, k)
    if exclude is not None:
        ex = cv2.resize(exclude, (m.shape[1], m.shape[0]), interpolation=cv2.INTER_NEAREST) > 0
        m[ex] = 0
    n, lab_cc, stats, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    area_min = min_area_frac * m.size
    keep = np.zeros_like(m)
    comps = []
    for i in range(1, n):
        if stats[i, cv2.CC_STAT_AREA] >= area_min:
            keep[lab_cc == i] = 255
            comps.append(int(stats[i, cv2.CC_STAT_AREA]))
    # fill holes (stones/empty seats inside the metal are part of the piece)
    filled = keep.copy()
    cnts, _ = cv2.findContours(keep, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    cv2.drawContours(filled, cnts, -1, 255, -1)
    full = cv2.resize(filled, (w, h), interpolation=cv2.INTER_NEAREST)
    comps = sorted(comps, reverse=True)
    big = [c for c in comps if c >= 0.25 * comps[0]] if comps else []
    touches = bool(filled[0].any() or filled[-1].any() or filled[:, 0].any() or filled[:, -1].any())
    info = {"n_components": len(big), "area_frac": float((filled > 0).mean()), "touches_border": touches,
            "otsu_threshold": float(thr)}
    return full, info
