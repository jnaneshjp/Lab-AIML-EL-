"""Pictures the web app shows: one per pipeline stage, plus the layers of the interactive overlay.

They are drawn from the pipeline's own artefacts, so what the audience sees is what the code computed.
"""

from __future__ import annotations

import base64

import cv2
import numpy as np

from jewelinspect.inspect.pipeline import Artefacts, Inspector
from jewelinspect.preprocess.register import apply_h
from jewelinspect.viz.overlays import SLOT_COLOURS

MAX_SIDE = 1280  # stage pictures only; layers keep the photo's size so they line up with it
BOX_COLOURS = {"stone": (75, 208, 122)[::-1], "empty_setting": (255, 90, 90)[::-1],
               "prong_defect": (255, 107, 218)[::-1], "scratch": (255, 154, 60)[::-1]}


def jpg(img: np.ndarray, quality: int = 92) -> bytes:
    return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality])[1].tobytes()


def png(img: np.ndarray) -> bytes:
    return cv2.imencode(".png", img)[1].tobytes()


def shrink(img: np.ndarray, side: int = MAX_SIDE) -> np.ndarray:
    k = side / max(img.shape[:2])
    return img if k >= 1 else cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)


def data_url(img: np.ndarray, side: int = 240) -> str:
    return "data:image/jpeg;base64," + base64.b64encode(jpg(shrink(img, side), 80)).decode()


def anomaly_layer(amap: np.ndarray, threshold: float) -> np.ndarray:
    """Transparent one-colour heat layer. Strength is measured against the model's own alarm threshold: a min-max
    scale would paint the 'hottest' pixel of a perfect piece as if it were a defect."""
    strength = np.clip(amap / max(threshold, 1e-9), 0, 1.5) / 1.5
    out = np.zeros((*amap.shape, 4), np.uint8)
    out[:] = (218, 107, 255, 0)
    out[..., 3] = (strength**2 * 230).astype(np.uint8)
    return out


def glare_layer(glare: np.ndarray) -> np.ndarray:
    out = np.zeros((*glare.shape, 4), np.uint8)
    out[glare > 0] = (255, 200, 0, 150)
    return out


def blend(img: np.ndarray, layer: np.ndarray) -> np.ndarray:
    a = layer[..., 3:4].astype(np.float32) / 255
    return (img * (1 - a) + layer[..., :3] * a).astype(np.uint8)


def _thickness(img: np.ndarray) -> int:
    return max(1, round(max(img.shape[:2]) / 500))


def stage_picture(name: str, art: Artefacts, insp: Inspector) -> np.ndarray | None:
    """The intermediate image of one stage, or None if that stage has nothing to show."""
    if art.image is None:
        return None
    img, t = art.image.copy(), _thickness(art.image)
    if name == "quality":
        if art.glare is not None:
            img = blend(img, glare_layer(art.glare))
        if art.piece is not None:
            outline, _ = cv2.findContours((art.piece > 0).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            cv2.drawContours(img, outline, -1, (74, 162, 201), t, cv2.LINE_AA)
        return img
    if name == "preprocess":
        return art.normalised
    if name == "detect":
        for d in art.detections:
            x1, y1, x2, y2 = (int(round(v)) for v in d.bbox)
            cv2.rectangle(img, (x1, y1), (x2, y2), BOX_COLOURS[d.cls], t, cv2.LINE_AA)
        return img
    if name == "register" and art.reg is not None and art.reg.H is not None:
        if insp.zmask is not None:
            outline, _ = cv2.findContours((insp.zmask > 0).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            for c in outline:
                p = apply_h(art.reg.H, c[:, 0, :].astype(np.float64))
                cv2.polylines(img, [np.round(p).astype(np.int32)], True, (74, 162, 201), t, cv2.LINE_AA)
        xy = np.array([(s.x, s.y) for s in insp.spec.slots], np.float64)
        for x, y in apply_h(art.reg.H, xy):
            cv2.drawMarker(img, (int(round(x)), int(round(y))), (74, 162, 201), cv2.MARKER_CROSS, 8 * t, t, cv2.LINE_AA)
        return img
    if name == "anomaly" and art.anomaly_map is not None:
        return blend(img, anomaly_layer(art.anomaly_map, insp.anomaly.thr_pixel))
    if name == "verify":
        for v in art.extra.get("verdicts", []):
            centre = tuple(int(round(c)) for c in v.expected_xy)
            r = max(3, int(round(v.expected_diameter / 2)))
            cv2.circle(img, centre, r, SLOT_COLOURS[v.status], t, cv2.LINE_AA)
            if v.uncertain:
                cv2.circle(img, centre, r + 3 * t, (51, 178, 242), t, cv2.LINE_AA)
        return img
    return None


def aligned(img: np.ndarray, H: list[list[float]], size: int) -> np.ndarray:
    """The photo seen in the design frame, so a slot's crop has the same position as in the golden image."""
    flags = cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP
    return cv2.warpPerspective(img, np.array(H, np.float64), (size, size), flags=flags)
