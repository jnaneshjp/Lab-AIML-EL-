"""Glare mask: specular highlights that hide what is underneath.

Glare pixels are very bright (high V in HSV) and nearly colourless (low S), because a mirror-like
reflection shows the white light source, not the material. A small morphological opening removes
single-pixel sparkles (those are normal facet scintillation, not glare).

Uses: anomaly scores are down-weighted under glare, and glare inside a slot makes that slot
*uncertain* (a washed-out stone can look like anything).
"""

from __future__ import annotations

import cv2
import numpy as np


def glare_mask(img: np.ndarray, cfg: dict | None = None) -> np.ndarray:
    cfg = cfg or {}
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    v_min = int(cfg.get("glare_v_min", 240))
    s_max = int(cfg.get("glare_s_max", 40))
    m = ((hsv[..., 2] >= v_min) & (hsv[..., 1] <= s_max)).astype(np.uint8) * 255
    k = int(cfg.get("glare_open_px", 2))
    if k > 0:
        ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * k + 1, 2 * k + 1))
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, ker)
        m = cv2.dilate(m, ker)
    return m


def glare_fraction_in_disc(gmask: np.ndarray, cx: float, cy: float, r: float) -> float:
    h, w = gmask.shape[:2]
    x0, x1 = max(0, int(cx - r)), min(w, int(cx + r) + 1)
    y0, y1 = max(0, int(cy - r)), min(h, int(cy + r) + 1)
    if x1 <= x0 or y1 <= y0:
        return 0.0
    yy, xx = np.mgrid[y0:y1, x0:x1]
    disc = (xx - cx) ** 2 + (yy - cy) ** 2 <= r * r
    if not disc.any():
        return 0.0
    return float((gmask[y0:y1, x0:x1][disc] > 0).mean())
