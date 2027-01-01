"""Suggest the design of an uploaded photo by silhouette shape.

Hu moments of the segmented piece are compared with each design's zone mask. It is fast and needs no model;
the operator always confirms the choice (DECISIONS D65). Shared by the Streamlit app and the web API.
"""

from __future__ import annotations

import cv2
import numpy as np

from jewelinspect.config import get_paths
from jewelinspect.designs.spec_io import list_design_ids
from jewelinspect.preprocess.segment import piece_mask


def suggest_design(img: np.ndarray) -> list[tuple[str, float]]:
    """(design id, distance) pairs, closest first. Empty when no piece is found in the photo."""
    piece, _ = piece_mask(img)
    if not piece.any():
        return []
    out = []
    for design_id in list_design_ids():
        zones = cv2.imread(str(get_paths().designs / design_id / "zones.png"), cv2.IMREAD_GRAYSCALE)
        if zones is None:
            continue
        distance = cv2.matchShapes((piece > 0).astype(np.uint8), (zones > 0).astype(np.uint8), cv2.CONTOURS_MATCH_I1, 0)
        out.append((design_id, float(distance)))
    return sorted(out, key=lambda t: t[1])
