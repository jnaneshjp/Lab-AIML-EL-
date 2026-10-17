"""Quality gate: is this image good enough to be inspected at all?

Measures (thresholds in configs/default.yaml → preprocess):
- blur: variance of the Laplacian (sharp edges → high variance);
- exposure: fraction of clipped pixels (0 or 255);
- glare: fraction of the piece covered by the glare mask;
- blank: almost no intensity variation (lens cap, empty frame).
Flags that make the result untrustworthy become global REVIEW triggers in the decision.
"""

from __future__ import annotations

import cv2
import numpy as np

from jewelinspect.preprocess.glare import glare_mask


def quality_metrics(img: np.ndarray, cfg: dict, piece_mask: np.ndarray | None = None) -> dict[str, float]:
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    lap = cv2.Laplacian(gray, cv2.CV_64F)
    region = piece_mask > 0 if piece_mask is not None and piece_mask.any() else np.ones_like(gray, bool)
    g = glare_mask(img, cfg)
    return {
        "blur_var": float(lap[region].var()),
        "frac_dark_clip": float((gray <= 2).mean()),
        "frac_bright_clip": float((gray >= 253).mean()),
        "glare_frac_piece": float((g[region] > 0).mean()),
        "gray_std": float(gray.std()),
        "mean_brightness": float(gray.mean()),
    }


def quality_flags(m: dict[str, float], cfg: dict) -> list[str]:
    flags = []
    if m["gray_std"] < cfg.get("blank_std_max", 3.0):
        flags.append("blank")
    if m["blur_var"] < cfg.get("blur_var_very_low", 15.0):
        flags.append("very_blurry")
    elif m["blur_var"] < cfg.get("blur_var_min", 60.0):
        flags.append("blurry")
    clip = cfg.get("clip_frac_max", 0.08)
    if m["frac_bright_clip"] > clip:
        flags.append("overexposed")
    if m["frac_dark_clip"] > clip * 3:
        flags.append("underexposed")
    if m["glare_frac_piece"] > 0.08:
        flags.append("glare")
    return flags
