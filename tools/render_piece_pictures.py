"""Render the pictures of the designs on black velvet that the web app shows (web/public/pieces/<design>.jpg).

They are decoration for Home and the design choice, drawn by our own JewelSynth renderer, so nothing on screen
is a stock photo. They are synthetic and are labelled so in the app. Run again after adding a built-in design.
"""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from jewelinspect.designs.spec_io import list_design_ids, load_spec
from jewelinspect.synth.camera import CameraParams
from jewelinspect.synth.cases import make_case

OUT = Path(__file__).resolve().parents[1] / "web" / "public" / "pieces"
RENDER, SAVE = 2000, 900  # render large and crop, so the stones stay sharp


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for design_id in list_design_ids():
        if load_spec(design_id).source != "synthetic-cad":
            continue  # a design registered on this computer uses its own reference image
        camera = CameraParams(rotation_deg=-8, scale=1.0, tilt_deg=12, tilt_axis_deg=30, jpeg_quality=95)
        img, _ = make_case("pass", design_id, size=RENDER, background="black_velvet", camera=camera)
        ys, xs = np.nonzero(cv2.blur(img, (9, 9)).max(axis=2) > 90)  # the velvet is almost black
        # long rings are cropped to their head, otherwise the stones would be tiny
        side = int(min(max(np.ptp(xs), np.ptp(ys)) * 1.15, max(np.ptp(ys) * 1.7, 500)))
        cx, cy = (int((v.min() + v.max()) / 2) for v in (xs, ys))
        x0, y0 = (int(np.clip(c - side / 2, 0, RENDER - side)) for c in (cx, cy))
        crop = cv2.resize(img[y0:y0 + side, x0:x0 + side], (SAVE, SAVE), interpolation=cv2.INTER_AREA)
        (OUT / f"{design_id}.jpg").write_bytes(cv2.imencode(".jpg", crop, [cv2.IMWRITE_JPEG_QUALITY, 88])[1].tobytes())


if __name__ == "__main__":
    main()
