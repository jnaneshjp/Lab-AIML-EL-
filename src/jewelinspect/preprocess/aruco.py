"""ArUco capture tray: detection, millimetres per pixel, orientation and rectification.

The printed tray has four DICT_4X4_50 markers (ids 0–3) at the corners of a square capture area,
a 50 mm scale bar and a centre cross. Because the markers have a known physical size and known
positions, one photo gives us:
- **mm per pixel** (marker side in pixels vs millimetres) → stone sizes in mm;
- **orientation** (where marker 0 is) → which way is "up" for a symmetric design;
- a **rectifying homography** (photo → flat, top-down tray frame) that removes camera tilt.

Tray layout units: the tray frame is the same normalised layout as the 1024-px design frame
(marker centres at 150/874 px, marker side 120 px). The printed A4 tray is that layout at
``frame_mm = 128`` mm; the synthetic tray is the same layout at 40 mm (see DECISIONS D14).
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

FRAME_PX = 1024.0
MARKER_IDS = (0, 1, 2, 3)
MARKER_CENTRES_PX = {0: (150.0, 150.0), 1: (874.0, 150.0), 2: (874.0, 874.0), 3: (150.0, 874.0)}
MARKER_SIDE_PX = 120.0
PRINTED_FRAME_MM = 128.0  # A4 tray (tools tray)
SYNTH_FRAME_MM = 40.0  # JewelSynth tray replica


@dataclass
class TrayInfo:
    found_ids: list[int]
    mm_per_px: float | None  # millimetres per IMAGE pixel (near the markers)
    rotation_deg: float | None  # rotation of the tray in the image (0 = marker 0 top-left, upright)
    H_image_to_frame: np.ndarray | None  # photo → canonical tray/design frame (1024 px)

    @property
    def ok(self) -> bool:
        return self.H_image_to_frame is not None


def _detector() -> cv2.aruco.ArucoDetector:
    d = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    p = cv2.aruco.DetectorParameters()
    p.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    return cv2.aruco.ArucoDetector(d, p)


def detect_markers(img: np.ndarray) -> dict[int, np.ndarray]:
    """Return {marker id: 4×2 corner array (TL, TR, BR, BL in marker coordinates)} for tray ids."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    corners, ids, _ = _detector().detectMarkers(gray)
    out: dict[int, np.ndarray] = {}
    if ids is None:
        return out
    for c, i in zip(corners, ids.ravel()):
        if int(i) in MARKER_IDS:
            out[int(i)] = c.reshape(4, 2).astype(np.float64)
    return out


def tray_info(img: np.ndarray, frame_mm: float = PRINTED_FRAME_MM) -> TrayInfo:
    """Analyse the tray in a photo. Needs ≥ 1 marker for scale/orientation and ≥ 3 for rectification."""
    found = detect_markers(img)
    if not found:
        return TrayInfo([], None, None, None)
    marker_mm = MARKER_SIDE_PX / FRAME_PX * frame_mm
    sides = [np.mean([np.linalg.norm(c[(k + 1) % 4] - c[k]) for k in range(4)]) for c in found.values()]
    mm_per_px = float(marker_mm / np.mean(sides))
    # orientation from the top edge (TL → TR) of the markers
    angs = [np.degrees(np.arctan2(c[1, 1] - c[0, 1], c[1, 0] - c[0, 0])) for c in found.values()]
    rot = float(np.degrees(np.arctan2(np.mean(np.sin(np.radians(angs))), np.mean(np.cos(np.radians(angs))))))
    H = None
    if len(found) >= 3:
        src, dst = [], []
        half = MARKER_SIDE_PX / 2
        offs = np.array([(-half, -half), (half, -half), (half, half), (-half, half)])
        for i, c in found.items():
            src.extend(c.tolist())
            dst.extend((np.array(MARKER_CENTRES_PX[i]) + offs).tolist())
        H, _ = cv2.findHomography(np.array(src), np.array(dst), cv2.RANSAC, 3.0)
    return TrayInfo(sorted(found), mm_per_px, rot, H)


def rectify(img: np.ndarray, info: TrayInfo, size: int = 1024) -> np.ndarray | None:
    """Warp the photo to a flat, top-down view of the tray frame (``size`` × ``size`` px)."""
    if info.H_image_to_frame is None:
        return None
    S = np.diag([size / FRAME_PX, size / FRAME_PX, 1.0])
    return cv2.warpPerspective(img, S @ info.H_image_to_frame, (size, size), flags=cv2.INTER_LINEAR)


def marker_mask(img_shape: tuple[int, int], found: dict[int, np.ndarray], grow: float = 0.35) -> np.ndarray:
    """Mask of the marker squares (grown by ``grow`` × side for the white quiet zone)."""
    m = np.zeros(img_shape[:2], np.uint8)
    for c in found.values():
        ctr = c.mean(axis=0)
        quad = ctr + (c - ctr) * (1 + 2 * grow)
        cv2.fillConvexPoly(m, np.round(quad).astype(np.int32), 255)
    return m
