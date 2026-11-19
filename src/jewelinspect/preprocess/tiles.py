"""Geometry helpers shared by training and inspection: letterboxing, SAHI slice grid, slot crops.

- Letterbox: the detector wants a square input; resizing a non-square photo would squash round stones
  into ovals (and fake a "tilted" look), so we scale to fit and pad instead.
- Slices: tiny accent stones (1–2% of the image width) shrink below a detector's useful size at 640 px.
  SAHI [7] runs the detector on overlapping tiles at full resolution and merges the boxes; ``slice_grid``
  shows (and tests) exactly which tiles are used.
- Slot crops: the stage-2 classifier looks at a square of k × the *expected* diameter around each projected
  slot, resized to a fixed size, so every crop has the stone at the same scale whatever the photo size.
"""

from __future__ import annotations

import math

import cv2
import numpy as np


def letterbox(img: np.ndarray, size: int = 640, colour: tuple[int, int, int] = (114, 114, 114)
              ) -> tuple[np.ndarray, float, tuple[int, int]]:
    """Resize keeping the aspect ratio and pad to ``size``×``size``. Returns (image, scale, (pad_x, pad_y))."""
    h, w = img.shape[:2]
    s = size / float(max(h, w))
    nh, nw = int(round(h * s)), int(round(w * s))
    resized = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR)
    px, py = (size - nw) // 2, (size - nh) // 2
    out = np.full((size, size, 3), colour, np.uint8)
    out[py:py + nh, px:px + nw] = resized
    return out, s, (px, py)


def unletterbox_box(box: tuple[float, float, float, float], scale: float, pad: tuple[int, int]
                    ) -> tuple[float, float, float, float]:
    """Map a box from letterboxed coordinates back to the original image."""
    x1, y1, x2, y2 = box
    return ((x1 - pad[0]) / scale, (y1 - pad[1]) / scale, (x2 - pad[0]) / scale, (y2 - pad[1]) / scale)


def slice_grid(width: int, height: int, slice_size: int = 320, overlap: float = 0.2) -> list[tuple[int, int, int, int]]:
    """Overlapping tiles (x1, y1, x2, y2) covering the image, the same layout SAHI uses."""
    step = max(1, int(slice_size * (1 - overlap)))
    xs = list(range(0, max(1, width - slice_size) + 1, step))
    ys = list(range(0, max(1, height - slice_size) + 1, step))
    if xs[-1] + slice_size < width:
        xs.append(width - slice_size)
    if ys[-1] + slice_size < height:
        ys.append(height - slice_size)
    return [(x, y, min(x + slice_size, width), min(y + slice_size, height)) for y in ys for x in xs]


def slot_crop(img: np.ndarray, cx: float, cy: float, diameter: float, k: float = 2.0, size: int = 64) -> np.ndarray:
    """Square crop of side k × diameter centred on (cx, cy), reflected at borders, resized to ``size``."""
    half = max(2.0, 0.5 * k * diameter)
    pad = int(math.ceil(half)) + 2
    padded = cv2.copyMakeBorder(img, pad, pad, pad, pad, cv2.BORDER_REFLECT)
    x0, y0 = int(round(cx - half)) + pad, int(round(cy - half)) + pad
    side = max(2, int(round(2 * half)))
    crop = padded[y0:y0 + side, x0:x0 + side]
    if crop.size == 0:
        return np.zeros((size, size, 3), np.uint8)
    return cv2.resize(crop, (size, size), interpolation=cv2.INTER_AREA if side > size else cv2.INTER_LINEAR)
