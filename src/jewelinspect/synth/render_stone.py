"""Stone, empty-seat and prong drawing for JewelSynth.

Faceted stones are drawn as triangles fanning out from the centre (each facet gets its own
brightness, which is what makes real stones sparkle), a brighter table in the middle, a dark
girdle outline and a few scintillation sparkles. Cabochons and pearls are smooth domes.
An empty setting is a dark cup with a black culet hole; its prongs are still there.

All drawing is in-place on float32 BGR canvases with anti-aliased OpenCV primitives at 2× the
output resolution; the generator downsamples afterwards.
"""

from __future__ import annotations

import math

import cv2
import numpy as np

SHIFT = 4
_S = 1 << SHIFT


def _ipts(pts: np.ndarray) -> np.ndarray:
    return np.round(np.asarray(pts) * _S).astype(np.int32)


def fill_poly(canvas: np.ndarray, pts: np.ndarray, colour) -> None:
    cv2.fillPoly(canvas, [_ipts(pts)], tuple(float(c) for c in np.broadcast_to(colour, (canvas.shape[2],))),
                 cv2.LINE_AA, SHIFT)


def fill_poly_mask(mask: np.ndarray, pts: np.ndarray, value: float = 1.0) -> None:
    cv2.fillPoly(mask, [_ipts(pts)], float(value), cv2.LINE_AA, SHIFT)


def circle(canvas: np.ndarray, c, r: float, colour, thickness: int = -1) -> None:
    col = tuple(float(v) for v in np.broadcast_to(colour, (canvas.shape[2],))) if canvas.ndim == 3 else float(colour)
    cv2.circle(canvas, (int(round(c[0] * _S)), int(round(c[1] * _S))), max(1, int(round(r * _S))), col, thickness,
               cv2.LINE_AA, SHIFT)


def _facet_brightness(n: int, light_az: float, contrast: float, rng: np.random.Generator) -> np.ndarray:
    """Brightness per facet: a directional term (facets facing the light are brighter) plus randomness."""
    ang = np.linspace(0, 2 * np.pi, n, endpoint=False)
    directional = 0.5 + 0.5 * np.cos(2 * (ang - light_az))
    rnd = rng.uniform(0, 1, n)
    b = 0.5 + contrast * (0.55 * directional + 0.45 * rnd - 0.5)
    b[::2] *= 0.8  # alternating pavilion facets
    return np.clip(b, 0.02, 1.4)


def draw_faceted(canvas: np.ndarray, alpha: np.ndarray, outline: np.ndarray, centre, body_bgr: np.ndarray,
                 diam_px: float, rng: np.random.Generator, *, light_az: float, contrast: float, brightness: float,
                 sparkle_rate: float, ring_light: bool, table_offset=(0.0, 0.0), mode: str = "normal") -> None:
    """Draw a faceted stone. ``mode`` is normal | glare_washout | dark_reflection (hard negatives)."""
    c = np.asarray(centre, dtype=np.float64)
    n_out = len(outline)
    small = diam_px < 14
    n_fac = 8 if small else 16
    idx = np.linspace(0, n_out, n_fac, endpoint=False).astype(int)
    verts = outline[idx]
    is_white = float(body_bgr.min()) > 0.8
    if mode == "glare_washout":
        contrast, brightness = 0.12, 1.35
    elif mode == "dark_reflection":
        contrast, brightness = 0.25, 0.22
    bvals = _facet_brightness(n_fac, light_az, contrast, rng)
    base = body_bgr * (0.55 if is_white else 0.75)
    fill_poly(canvas, outline, np.clip(base * brightness, 0, 2))
    fill_poly_mask(alpha, outline, 1.0)
    for i in range(n_fac):
        tri = np.array([c, verts[i], verts[(i + 1) % n_fac]])
        if is_white:
            col = np.clip((0.15 + 0.95 * bvals[i]) * brightness, 0, 2) * np.array([1.0, 0.99, 0.97], np.float32)
            col = col * (0.85 + 0.15 * body_bgr)
        else:
            col = np.clip(body_bgr * (0.35 + 0.9 * bvals[i]) * brightness, 0, 2)
        fill_poly(canvas, tri, col)
    if not small:
        table = (outline - c) * 0.52 + c + np.asarray(table_offset)
        tcol = np.clip((body_bgr * 0.25 + 0.72) * brightness if is_white else body_bgr * 1.05 * brightness, 0, 2)
        if mode == "dark_reflection":
            tcol = body_bgr * 0.08
        fill_poly(canvas, table, tcol)
        if ring_light and mode == "normal":
            circle(canvas, c + np.asarray(table_offset), 0.17 * diam_px, np.clip(tcol * 1.4, 0, 2),
                   thickness=max(1, int(round(0.025 * diam_px))))
    # girdle: dark outline that separates the stone from the metal
    th = max(1, int(round(0.035 * diam_px)))
    cv2.polylines(canvas, [_ipts(outline)], True, tuple(float(v) for v in body_bgr * 0.12), th, cv2.LINE_AA, SHIFT)
    if mode != "dark_reflection":
        n_sp = int(rng.poisson(sparkle_rate * (1.0 if small else 2.5)))
        for _ in range(n_sp):
            r = rng.uniform(0, 0.38) * diam_px
            a = rng.uniform(0, 2 * np.pi)
            p = c + r * np.array([math.cos(a), math.sin(a)])
            ln = rng.uniform(0.08, 0.22) * diam_px
            col = (1.6, 1.6, 1.6)
            for ang in (0.0, math.pi / 2):
                d = ln * np.array([math.cos(ang + a), math.sin(ang + a)])
                cv2.line(canvas, tuple(int(v) for v in np.round((p - d) * _S)), tuple(int(v) for v in np.round((p + d) * _S)),
                         col, 1, cv2.LINE_AA, SHIFT)
            circle(canvas, p, max(0.6, 0.035 * diam_px), col)
    if mode == "glare_washout":
        # bloom: a soft white halo spilling over the girdle
        bloom = np.zeros(canvas.shape[:2], np.float32)
        circle(bloom, c, 0.6 * diam_px, 1.0)
        k = max(3, int(diam_px * 0.3) | 1)
        bloom = cv2.GaussianBlur(bloom, (k, k), 0)
        canvas += 0.8 * bloom[..., None]


def draw_cabochon(canvas: np.ndarray, alpha: np.ndarray, outline: np.ndarray, centre, body_bgr: np.ndarray,
                  diam_px: float, *, light_az: float, brightness: float, steps: int = 7) -> None:
    """Smooth dome (pearl, coral, cat's eye): concentric shading plus a soft highlight."""
    c = np.asarray(centre, dtype=np.float64)
    fill_poly_mask(alpha, outline, 1.0)
    for i in range(steps):
        f = 1.0 - i / steps
        pts = (outline - c) * f + c
        shade = 0.55 + 0.5 * (1 - f)
        fill_poly(canvas, pts, np.clip(body_bgr * shade * brightness, 0, 2))
    hl = c + 0.18 * diam_px * np.array([-math.cos(light_az), -math.sin(light_az)])
    circle(canvas, hl, 0.12 * diam_px, np.clip(body_bgr * 0.4 + 0.75, 0, 1.6) * brightness)
    th = max(1, int(round(0.03 * diam_px)))
    cv2.polylines(canvas, [_ipts(outline)], True, tuple(float(v) for v in body_bgr * 0.35), th, cv2.LINE_AA, SHIFT)


def draw_empty_seat(canvas: np.ndarray, alpha: np.ndarray, centre, diam_px: float, metal_bgr: np.ndarray,
                    brightness: float, steps: int = 6, outline: np.ndarray | None = None) -> None:
    """A dark cup with a culet hole; this is the visual signature of a missing stone.

    The cup follows the slot's own outline (a marquise seat is lens-shaped, not round)."""
    c = np.asarray(centre, dtype=np.float64)
    if outline is None:
        t = np.linspace(0, 2 * np.pi, 48, endpoint=False)
        outline = c + 0.5 * diam_px * np.stack([np.cos(t), np.sin(t)], 1)
    fill_poly_mask(alpha, outline, 1.0)
    for i in range(steps):
        f = 1.0 - i / steps
        shade = 0.42 - 0.34 * (1 - f)
        fill_poly(canvas, (outline - c) * f + c, np.clip(metal_bgr * shade * brightness, 0, 1))
    circle(canvas, c, max(0.8, 0.13 * diam_px * min(1.0, _minor_frac(outline, c, diam_px))), (0.02, 0.02, 0.02))
    th = max(1, int(0.05 * diam_px))
    cv2.polylines(canvas, [_ipts((outline - c) * 0.96 + c)], True,
                  tuple(float(v) for v in np.clip(metal_bgr * 0.9 * brightness, 0, 1.3)), th, cv2.LINE_AA, SHIFT)


def _minor_frac(outline: np.ndarray, c: np.ndarray, diam_px: float) -> float:
    return float(2 * np.linalg.norm(outline - c, axis=1).min() / max(diam_px, 1e-6))


def prong_angles(n: int, base_deg: float) -> list[float]:
    """Where the prongs sit around a stone (degrees)."""
    if n <= 0:
        return []
    if n == 2:
        return [base_deg + 90.0, base_deg + 270.0]
    if n == 3:
        return [base_deg + 180.0, base_deg + 60.0, base_deg - 60.0]
    start = 45.0 if n == 4 else 30.0 if n == 6 else 0.0
    return [base_deg + start + 360.0 * i / n for i in range(n)]


def radius_along(outline: np.ndarray, centre, angle_deg: float) -> float:
    """Distance from the centre to the outline in a given direction (works for any star-shaped outline)."""
    v = outline - np.asarray(centre)
    ang = np.degrees(np.arctan2(v[:, 1], v[:, 0]))
    d = np.abs((ang - angle_deg + 180) % 360 - 180)
    return float(np.linalg.norm(v[int(np.argmin(d))]))
