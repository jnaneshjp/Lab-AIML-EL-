"""Backgrounds for JewelSynth: white, grey gradient, black velvet, beige cloth and the ArUco tray.

Backgrounds live on the same plane as the piece, so they are drawn in design coordinates and
warped with the same homography; the tray's ArUco markers therefore move exactly like a real
printed tray under the camera.

Speed: textures are generated once per process from fixed seeds and cached (deterministic), and
the background plane is rendered at half the piece resolution because it has no fine detail
(except the tray markers, which stay large enough to decode).
"""

from __future__ import annotations

from functools import lru_cache

import cv2
import numpy as np

from jewelinspect.synth.render_metal import hex_to_bgr

BG_PAD = 512.0  # background plane covers design coords [-512, 1536]
BG_SPAN = 1024.0 + 2 * BG_PAD
MM_PER_DESIGN_PX = 40.0 / 1024.0  # canonical frame = 40 mm wide (DATASHEET, datacard)
TRAY_MARKER_IDS = (0, 1, 2, 3)
TRAY_MARKER_SIDE = 120.0  # design px (= 4.69 mm)
TRAY_MARKER_CENTRES = ((150.0, 150.0), (874.0, 150.0), (874.0, 874.0), (150.0, 874.0))
TRAY_SCALE_BAR_MM = 10.0


@lru_cache(maxsize=16)
def _texture(kind: str, size: int, variant: int) -> np.ndarray:
    """Cached uint8 BGR texture of shape (size, size, 3)."""
    rng = np.random.default_rng([1000, variant, sum(map(ord, kind))])  # fixed seed: deterministic cache
    h = w = size
    if kind == "white":
        base = np.full((h, w, 3), 0.95, np.float32)
        base += cv2.GaussianBlur(rng.standard_normal((h, w)).astype(np.float32), (0, 0), size / 40)[..., None] * 0.15
    elif kind == "grey_gradient":
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32) / size
        ang = rng.uniform(0, 2 * np.pi)
        g = 0.35 + 0.4 * (np.cos(ang) * xx + np.sin(ang) * yy)
        base = np.repeat(g[..., None], 3, axis=2)
    elif kind == "black_velvet":
        n = rng.standard_normal((h, w)).astype(np.float32)
        fine = cv2.GaussianBlur(n, (0, 0), 0.8) * 0.025
        coarse = cv2.GaussianBlur(rng.standard_normal((h, w)).astype(np.float32), (0, 0), size / 30) * 0.4
        base = np.repeat((0.06 + fine + coarse * 0.03)[..., None], 3, axis=2)
        base[..., 2] += 0.008  # very slight warm tint
    elif kind == "beige_cloth":
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        period = max(3.0, size / 220)
        weave = 0.5 + 0.25 * np.sin(2 * np.pi * xx / period) * np.sin(2 * np.pi * yy / period)
        n = cv2.GaussianBlur(rng.standard_normal((h, w)).astype(np.float32), (0, 0), 1.2) * 0.05
        lum = 0.80 + 0.06 * weave + n
        beige = hex_to_bgr("#D8C7A6")
        base = lum[..., None] * beige[None, None, :] / beige.max()
    elif kind == "tray":
        base = _tray_plane(size)
    else:
        raise ValueError(f"unknown background {kind}")
    return (np.clip(base, 0, 1) * 255).astype(np.uint8)


def _tray_plane(size: int) -> np.ndarray:
    """The printed capture tray (scaled replica of `tools tray`): light paper, 4 ArUco markers,
    a centre alignment cross and a 10 mm scale bar with 1 mm ticks."""
    k = size / BG_SPAN
    paper = np.full((size, size, 3), 0.93, np.float32)
    dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    side_px = int(round(TRAY_MARKER_SIDE * k))
    for mid, (cx, cy) in zip(TRAY_MARKER_IDS, TRAY_MARKER_CENTRES):
        marker = cv2.aruco.generateImageMarker(dictionary, mid, side_px).astype(np.float32) / 255.0
        x0 = int(round((cx + BG_PAD) * k - side_px / 2))
        y0 = int(round((cy + BG_PAD) * k - side_px / 2))
        q = int(round(side_px * 0.12))  # white quiet zone
        paper[y0 - q:y0 + side_px + q, x0 - q:x0 + side_px + q] = 1.0
        paper[y0:y0 + side_px, x0:x0 + side_px] = marker[..., None]
    c = (512 + BG_PAD) * k
    t = max(1, int(round(2 * k)))
    cv2.line(paper, (int(c - 30 * k), int(c)), (int(c + 30 * k), int(c)), (0.6, 0.6, 0.6), t)
    cv2.line(paper, (int(c), int(c - 30 * k)), (int(c), int(c + 30 * k)), (0.6, 0.6, 0.6), t)
    bar_px = TRAY_SCALE_BAR_MM / MM_PER_DESIGN_PX
    x0, x1, yb = (512 - bar_px / 2 + BG_PAD) * k, (512 + bar_px / 2 + BG_PAD) * k, (985 + BG_PAD) * k
    cv2.line(paper, (int(x0), int(yb)), (int(x1), int(yb)), (0.1, 0.1, 0.1), max(1, int(3 * k)))
    for i in range(int(TRAY_SCALE_BAR_MM) + 1):
        x = x0 + (x1 - x0) * i / TRAY_SCALE_BAR_MM
        h = (12 if i % 5 == 0 else 7) * k
        cv2.line(paper, (int(x), int(yb - h)), (int(x), int(yb)), (0.1, 0.1, 0.1), max(1, int(1.5 * k)))
    return paper


def background_render(kind: str, variant: int, H_design_to_render: np.ndarray, render_size: int,
                      render_k: float, rng: np.random.Generator) -> np.ndarray:
    """Warp the cached background plane into render space and add per-image colour jitter.

    Warping the uint8 texture first and converting to float afterwards keeps memory low.
    """
    k_bg = render_k * 0.5
    size = int(round(BG_SPAN * k_bg))
    tex = _texture(kind, size, variant)
    canvas_to_design = np.array([[1 / k_bg, 0, -BG_PAD], [0, 1 / k_bg, -BG_PAD], [0, 0, 1]], dtype=np.float64)
    H = H_design_to_render @ canvas_to_design
    warped = cv2.warpPerspective(tex, H, (render_size, render_size), flags=cv2.INTER_LINEAR,
                                 borderMode=cv2.BORDER_REFLECT_101)
    out = warped.astype(np.float32) / 255.0
    if kind != "tray":
        amp = 0.015 if kind == "white" else 0.06  # a white sheet should stay (nearly) neutral
        jitter = (1.0 + rng.uniform(-amp, amp, 3)).astype(np.float32) * np.float32(rng.uniform(0.92, 1.05))
        out *= jitter[None, None, :]
    return out
