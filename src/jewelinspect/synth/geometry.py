"""Stone outlines and homography helpers for JewelSynth.

Why outlines as polygons: the same polygon is (1) filled to draw the stone, (2) transformed by
the camera homography to get an exact bounding box for the YOLO label. Using one polygon for both
guarantees the label matches the pixels.
"""

from __future__ import annotations

import math

import numpy as np

ELONGATED = ("oval", "marquise", "pear")


def unit_outline(shape: str, aspect: float = 1.0, n: int = 48) -> np.ndarray:
    """Outline of a stone with major axis length 1 along +x, centred at the origin."""
    t = np.linspace(0, 2 * np.pi, n, endpoint=False)
    a = 0.5
    b = 0.5 * (aspect if shape in ELONGATED else 1.0)
    if shape in ("round", "cabochon"):
        b = 0.5 * aspect if shape == "cabochon" else 0.5
        pts = np.stack([a * np.cos(t), b * np.sin(t)], 1)
    elif shape == "oval":
        pts = np.stack([a * np.cos(t), b * np.sin(t)], 1)
    elif shape == "marquise":
        # lens: two parabolic arcs meeting in points at x = +-a
        u = np.linspace(-1, 1, n // 2, endpoint=False)
        top = np.stack([a * u, -b * (1 - u ** 2)], 1)
        bot = np.stack([-a * u, b * (1 - u ** 2)], 1)
        pts = np.vstack([top, bot])
    elif shape == "pear":
        # teardrop: round at +x, pointed at -x
        x = np.cos(t)
        y = np.sin(t) * (1 + np.cos(t)) / 2
        y = y / (np.abs(y).max() + 1e-9)
        pts = np.stack([a * x, b * y], 1)
    elif shape == "princess":
        k = n // 4
        s = np.linspace(-1, 1, k, endpoint=False)
        edges = [np.stack([s, -np.ones(k)], 1), np.stack([np.ones(k), s], 1), np.stack([-s, np.ones(k)], 1),
                 np.stack([-np.ones(k), -s], 1)]
        pts = np.vstack(edges) * a
    else:
        raise ValueError(f"unknown shape {shape}")
    return pts.astype(np.float64)


def stone_outline(shape: str, cx: float, cy: float, diameter: float, aspect: float = 1.0, angle_deg: float = 0.0,
                  squash: float = 1.0, squash_angle_deg: float = 0.0, n: int = 48) -> np.ndarray:
    """Outline in canvas coordinates.

    ``squash`` < 1 compresses the stone along ``squash_angle_deg``; that is how a *tilted* stone
    looks from above (its round girdle projects to an ellipse).
    """
    pts = unit_outline(shape, aspect, n) * diameter
    pts = pts @ rot2(angle_deg).T
    if squash != 1.0:
        r = rot2(squash_angle_deg)
        pts = pts @ r  # into squash frame
        pts[:, 0] *= squash
        pts = pts @ r.T
    return pts + np.array([cx, cy])


def rot2(angle_deg: float) -> np.ndarray:
    a = math.radians(angle_deg)
    return np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])


def apply_h(H: np.ndarray, pts: np.ndarray) -> np.ndarray:
    """Apply a 3×3 homography to an (N, 2) array of points."""
    pts = np.asarray(pts, dtype=np.float64).reshape(-1, 2)
    hom = np.hstack([pts, np.ones((len(pts), 1))]) @ np.asarray(H, dtype=np.float64).T
    return hom[:, :2] / hom[:, 2:3]


def bbox_of(pts: np.ndarray) -> tuple[float, float, float, float]:
    return (float(pts[:, 0].min()), float(pts[:, 1].min()), float(pts[:, 0].max()), float(pts[:, 1].max()))


def local_scale(H: np.ndarray, x: float, y: float, eps: float = 1.0) -> float:
    """Average length scale of the homography around (x, y): design px → image px."""
    p = apply_h(H, np.array([[x, y], [x + eps, y], [x, y + eps]]))
    return float((np.linalg.norm(p[1] - p[0]) + np.linalg.norm(p[2] - p[0])) / (2 * eps))


def bezier(p0, p1, p2, p3, n: int = 64) -> np.ndarray:
    t = np.linspace(0, 1, n)[:, None]
    p0, p1, p2, p3 = (np.asarray(p, dtype=np.float64) for p in (p0, p1, p2, p3))
    return (1 - t) ** 3 * p0 + 3 * (1 - t) ** 2 * t * p1 + 3 * (1 - t) * t ** 2 * p2 + t ** 3 * p3


def polyline_length(pts: np.ndarray) -> float:
    return float(np.linalg.norm(np.diff(pts, axis=0), axis=1).sum())
