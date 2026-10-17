"""Overlay drawing for the CLI, GUI and PDF reports.

Colours follow the spec and are ALWAYS paired with a text label (colour-blind safe):
slots — ok green, missing red, misaligned orange, wrong purple, tilted yellow, prong magenta,
unverified grey; decisions — PASS green, REVIEW amber, REWORK blue, REJECT red.
"""

from __future__ import annotations

import cv2
import numpy as np

from jewelinspect.schemas import InspectionResult

# BGR
SLOT_COLOURS = {"ok": (60, 180, 75), "missing": (40, 40, 230), "misaligned": (0, 140, 255),
                "wrong_stone": (180, 60, 150), "tilted": (0, 215, 255), "prong_defect": (255, 0, 255),
                "unverified": (150, 150, 150)}
SLOT_HEX = {"ok": "#4BB43C", "missing": "#E62828", "misaligned": "#FF8C00", "wrong_stone": "#963CB4",
            "tilted": "#FFD700", "prong_defect": "#FF00FF", "unverified": "#969696"}
DECISION_COLOURS = {"PASS": (60, 160, 60), "REVIEW": (0, 176, 255), "REWORK": (200, 110, 30), "REJECT": (40, 40, 210)}
DECISION_HEX = {"PASS": "#3CA03C", "REVIEW": "#FFB000", "REWORK": "#1E6EC8", "REJECT": "#D22828"}
SHORT = {"ok": "OK", "missing": "MISS", "misaligned": "MIS", "wrong_stone": "WRONG", "tilted": "TILT",
         "prong_defect": "PRONG", "unverified": "?"}
DEFECT_BOX_COLOURS = {"prong_defect": (255, 0, 255), "scratch": (255, 200, 0), "surface_anomaly": (0, 255, 255)}


def heatmap_overlay(img: np.ndarray, amap: np.ndarray, alpha: float = 0.45) -> np.ndarray:
    a = amap.astype(np.float32)
    a = (a - a.min()) / (a.max() - a.min() + 1e-6)
    heat = cv2.applyColorMap((a * 255).astype(np.uint8), cv2.COLORMAP_JET)
    return cv2.addWeighted(img, 1 - alpha, heat, alpha, 0)


def draw_overlay(img: np.ndarray, res: InspectionResult, *, boxes: bool = True, slot_ids: bool = True,
                 status: bool = True, anomaly_map: np.ndarray | None = None, glare: np.ndarray | None = None,
                 banner: bool = True) -> np.ndarray:
    out = img.copy()
    if anomaly_map is not None:
        out = heatmap_overlay(out, anomaly_map)
    if glare is not None and glare.any():
        tint = out.copy()
        tint[glare > 0] = (255, 255, 0)
        out = cv2.addWeighted(out, 0.6, tint, 0.4, 0)
    h, w = out.shape[:2]
    fs = max(0.3, min(0.55, w / 1600))
    th = 1 if w < 900 else 2
    for v in res.slots:
        x, y = v.expected_xy
        r = max(3, int(round(v.expected_diameter / 2)))
        col = SLOT_COLOURS.get(v.status, (255, 255, 255))
        if status:
            cv2.circle(out, (int(round(x)), int(round(y))), r, col, th, cv2.LINE_AA)
            if v.uncertain:
                cv2.circle(out, (int(round(x)), int(round(y))), r + 3, (0, 176, 255), 1, cv2.LINE_AA)
        if boxes and v.observed is not None:
            x1, y1, x2, y2 = (int(round(c)) for c in v.observed.bbox)
            cv2.rectangle(out, (x1, y1), (x2, y2), (255, 255, 255), 1)
        label = ""
        if slot_ids:
            label = v.slot_id
        if status and v.status != "ok":
            label = f"{label}:{SHORT[v.status]}" if label else SHORT[v.status]
        if label and (v.status != "ok" or slot_ids and r > 8):
            cv2.putText(out, label, (int(x + r + 2), int(y - 2)), cv2.FONT_HERSHEY_SIMPLEX, fs, (0, 0, 0), th + 2,
                        cv2.LINE_AA)
            cv2.putText(out, label, (int(x + r + 2), int(y - 2)), cv2.FONT_HERSHEY_SIMPLEX, fs, col, th, cv2.LINE_AA)
    if boxes:
        for d in res.defects:
            if d.bbox is not None and d.type in DEFECT_BOX_COLOURS:
                x1, y1, x2, y2 = (int(round(c)) for c in d.bbox)
                cv2.rectangle(out, (x1, y1), (x2, y2), DEFECT_BOX_COLOURS[d.type], th)
                cv2.putText(out, d.type, (x1, max(10, y1 - 3)), cv2.FONT_HERSHEY_SIMPLEX, fs * 0.9,
                            DEFECT_BOX_COLOURS[d.type], 1, cv2.LINE_AA)
        for e in res.extra_detections:
            x1, y1, x2, y2 = (int(round(c)) for c in e.bbox)
            cv2.rectangle(out, (x1, y1), (x2, y2), (0, 176, 255), 1)
            cv2.putText(out, "extra", (x1, max(10, y1 - 2)), cv2.FONT_HERSHEY_SIMPLEX, fs * 0.8, (0, 176, 255), 1)
    if banner:
        col = DECISION_COLOURS[res.decision]
        bh = int(28 * max(1.0, w / 1000))
        cv2.rectangle(out, (0, 0), (w, bh), col, -1)
        txt = (f"{res.decision}  quality {res.quality_score:.0f}  stones {res.found_count}/{res.expected_count}  "
               f"[{res.data_source}]")
        cv2.putText(out, txt, (8, int(bh * 0.72)), cv2.FONT_HERSHEY_SIMPLEX, fs * 1.2, (255, 255, 255), th,
                    cv2.LINE_AA)
    return out


def side_by_side(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    h = max(a.shape[0], b.shape[0])
    a2 = cv2.resize(a, (int(a.shape[1] * h / a.shape[0]), h))
    b2 = cv2.resize(b, (int(b.shape[1] * h / b.shape[0]), h))
    return np.hstack([a2, b2])
