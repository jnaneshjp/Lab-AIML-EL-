"""Metal masks and zone masks in the design frame.

Why zones: the same defect matters more in some places. A scratch on the visible front of the
metal is worse than one on the edge, and anything in the centre stone's setting is worst. The
zone mask turns that idea into pixels so severity can look up ``zone_weight[zone]``.
"""

from __future__ import annotations

import math

import cv2
import numpy as np

from jewelinspect.designs.families import MetalPrim
from jewelinspect.schemas import Slot, Zone

ZONE_VALUES = {"centre_setting": 1, "setting": 2, "metal_front": 3, "metal_edge": 4}
ZONE_IDS = {"centre_setting": "Z_CS", "setting": "Z_SET", "metal_front": "Z_MF", "metal_edge": "Z_ME"}
VALUE_TO_KIND = {v: k for k, v in ZONE_VALUES.items()}
EDGE_WIDTH = 16.0  # design-frame px treated as "metal edge"
SETTING_RADIUS = 0.62  # setting zone radius as a fraction of the stone diameter
SHIFT = 4  # cv2 sub-pixel drawing shift (coordinates × 16)


def default_zones() -> list[Zone]:
    return [Zone(zone_id=ZONE_IDS[k], kind=k, label_value=v) for k, v in ZONE_VALUES.items()]


def _pts(points, scale: float, offset: tuple[float, float] = (0.0, 0.0)) -> np.ndarray:
    arr = (np.asarray(points, dtype=np.float64) * scale + np.asarray(offset)) * (1 << SHIFT)
    return np.round(arr).astype(np.int32)


def draw_prim(mask: np.ndarray, prim: MetalPrim, scale: float = 1.0, value: int = 255,
              offset: tuple[float, float] = (0.0, 0.0)) -> None:
    """Rasterise one metal primitive into ``mask`` (in place) at ``scale`` px per design px."""
    p = prim.params
    ox, oy = offset
    if prim.kind == "circle":
        c = _pts([(p["cx"], p["cy"])], scale, offset)[0]
        cv2.circle(mask, tuple(int(v) for v in c), int(round(p["r"] * scale * (1 << SHIFT))), value, -1,
                   cv2.LINE_AA, SHIFT)
    elif prim.kind == "ellipse":
        cv2.ellipse(mask, ((p["cx"] * scale + ox, p["cy"] * scale + oy), (2 * p["a"] * scale, 2 * p["b"] * scale),
                           p.get("angle", 0.0)), value, -1, cv2.LINE_AA)
    elif prim.kind == "rect":
        r = p.get("r", 0.0)
        x0, y0, x1, y1 = p["x0"], p["y0"], p["x1"], p["y1"]
        pts = rounded_rect(x0, y0, x1, y1, r)
        cv2.fillPoly(mask, [_pts(pts, scale, offset)], value, cv2.LINE_AA, SHIFT)
    elif prim.kind == "poly":
        cv2.fillPoly(mask, [_pts(p["points"], scale, offset)], value, cv2.LINE_AA, SHIFT)
    elif prim.kind == "annulus_sector":
        a = np.radians(np.linspace(p["a0"], p["a1"], 120))
        outer = np.stack([p["cx"] + p["r_out"] * np.cos(a), p["cy"] + p["r_out"] * np.sin(a)], 1)
        inner = np.stack([p["cx"] + p["r_in"] * np.cos(a[::-1]), p["cy"] + p["r_in"] * np.sin(a[::-1])], 1)
        cv2.fillPoly(mask, [_pts(np.vstack([outer, inner]), scale, offset)], value, cv2.LINE_AA, SHIFT)
    elif prim.kind == "ring":
        c = tuple(int(v) for v in _pts([(p["cx"], p["cy"])], scale, offset)[0])
        r_mid = (p["r_out"] + p["r_in"]) / 2 * scale
        thick = max(1, int(round((p["r_out"] - p["r_in"]) * scale)))
        cv2.circle(mask, c, int(round(r_mid * (1 << SHIFT))), value, thick, cv2.LINE_AA, SHIFT)
    else:
        raise ValueError(f"unknown metal primitive {prim.kind}")


def rounded_rect(x0: float, y0: float, x1: float, y1: float, r: float, n: int = 8) -> np.ndarray:
    r = max(0.0, min(r, (x1 - x0) / 2, (y1 - y0) / 2))
    if r == 0:
        return np.array([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], dtype=np.float64)
    pts = []
    for cx, cy, a0 in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
        for k in range(n + 1):
            a = math.radians(a0 + 90 * k / n)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return np.array(pts, dtype=np.float64)


def metal_mask(prims: list[MetalPrim], size: int = 1024, scale: float = 1.0) -> np.ndarray:
    """Union of all metal primitives as a uint8 mask (0/255) of shape (size, size)."""
    mask = np.zeros((size, size), np.uint8)
    for prim in prims:
        draw_prim(mask, prim, scale)
    return mask


def slot_disc(mask: np.ndarray, slot: Slot, value: int, radius_frac: float = SETTING_RADIUS,
              scale: float = 1.0) -> None:
    """Draw the setting area of a slot (an ellipse for elongated stones)."""
    a = slot.diameter * radius_frac * scale
    b = a * (slot.aspect if slot.shape in ("oval", "marquise", "pear") else 1.0)
    b = max(b, a * 0.75)  # the seat is rounder than an elongated stone
    cv2.ellipse(mask, ((slot.x * scale, slot.y * scale), (2 * a, 2 * b), slot.angle), value, -1, cv2.LINE_AA)


def zone_mask(slots: list[Slot], metal: np.ndarray) -> np.ndarray:
    """Label every design-frame pixel with its zone value (0 = background).

    Order matters: metal front, then the edge band, then setting areas, then the centre setting
    on top, so a pixel near the centre stone always counts as the most important zone.
    """
    binary = (metal > 127).astype(np.uint8)
    out = np.zeros_like(binary)
    out[binary > 0] = ZONE_VALUES["metal_front"]
    dist = cv2.distanceTransform(binary, cv2.DIST_L2, 5)
    out[(binary > 0) & (dist < EDGE_WIDTH)] = ZONE_VALUES["metal_edge"]
    setting = np.zeros_like(binary)
    centre = np.zeros_like(binary)
    for s in slots:
        slot_disc(centre if s.role == "centre" else setting, s, 1)
    out[setting > 0] = ZONE_VALUES["setting"]
    out[centre > 0] = ZONE_VALUES["centre_setting"]
    return out


def zone_kind_at(zmask: np.ndarray, x: float, y: float, default: str = "metal_front") -> str:
    """Zone kind of the design-frame pixel (x, y)."""
    h, w = zmask.shape[:2]
    xi, yi = int(round(x)), int(round(y))
    if 0 <= xi < w and 0 <= yi < h:
        v = int(zmask[yi, xi])
        if v in VALUE_TO_KIND:
            return VALUE_TO_KIND[v]
    return default


def worst_zone_in(zmask: np.ndarray, mask: np.ndarray, default: str = "metal_front") -> str:
    """The most severe zone touched by a region (lower label value = more severe)."""
    vals = zmask[(mask > 0) & (zmask > 0)]
    if vals.size == 0:
        return default
    return VALUE_TO_KIND[int(vals.min())]
