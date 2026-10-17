"""Colour constancy and contrast normalisation (the same code runs in training and inspection).

- Gray-world: assumes the average colour of a scene is grey, so each channel is scaled to the
  common mean. It removes most of the warm/cool cast of different lights (L4 tungsten!) before we
  compare a stone's colour with the spec colour.
- CLAHE on the L channel of Lab: boosts local contrast (dark girdles, empty seats) without
  changing colours and without blowing up noise everywhere like global equalisation would.
"""

from __future__ import annotations

import cv2
import numpy as np


def gray_world(img: np.ndarray, mask: np.ndarray | None = None, clip: float = 3.0) -> np.ndarray:
    """Scale B, G, R so their means are equal (optionally computed only inside ``mask``)."""
    f = img.astype(np.float32)
    sel = f[mask > 0] if mask is not None and mask.any() else f.reshape(-1, 3)
    means = sel.mean(axis=0) + 1e-6
    gains = np.clip(means.mean() / means, 1 / clip, clip)
    return np.clip(f * gains[None, None, :], 0, 255).astype(np.uint8)


def clahe_l(img: np.ndarray, clip: float = 2.0, tile: int = 8) -> np.ndarray:
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
    clahe = cv2.createCLAHE(clipLimit=clip, tileGridSize=(tile, tile))
    lab[..., 0] = clahe.apply(lab[..., 0])
    return cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)


def normalise(img: np.ndarray, cfg: dict | None = None, use_clahe: bool = True,
              use_gray_world: bool = True) -> np.ndarray:
    """Gray-world then CLAHE (each step can be switched off for the ablation study)."""
    cfg = cfg or {}
    out = gray_world(img) if use_gray_world else img
    if use_clahe:
        out = clahe_l(out, cfg.get("clahe_clip", 2.0), int(cfg.get("clahe_tile", 8)))
    return out


def bgr_to_lab_float(bgr: np.ndarray) -> np.ndarray:
    """CIE Lab with L in [0, 100] (float), as skimage's deltaE functions expect."""
    from skimage.color import rgb2lab

    rgb = cv2.cvtColor(np.ascontiguousarray(bgr), cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
    return rgb2lab(rgb)


def hex_to_lab(hexstr: str) -> np.ndarray:
    h = hexstr.lstrip("#")
    bgr = np.array([[[int(h[4:6], 16), int(h[2:4], 16), int(h[0:2], 16)]]], dtype=np.uint8)
    return bgr_to_lab_float(bgr)[0, 0]


def delta_e(lab1: np.ndarray, lab2: np.ndarray) -> float:
    """CIEDE2000 colour difference (perceptual: ~2 is just noticeable, > 10 clearly different)."""
    from skimage.color import deltaE_ciede2000

    return float(deltaE_ciede2000(np.asarray(lab1, np.float64), np.asarray(lab2, np.float64)))
