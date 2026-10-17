"""Capture app for the real dataset (StoneSet-Real): `streamlit run tools/capture_app.py`.

Camera via st.camera_input (laptop webcam / phone browser), or upload a phone photo as a fallback.
Before saving, live checks report tray markers, sharpness and exposure so bad shots are retaken on the
spot. Files are named automatically (P{piece}_S{state}_L{light}_V{view}_R{rep}.jpg) and a metadata
CSV row is appended for every photo. Works offline.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import cv2
import numpy as np
import streamlit as st

from jewelinspect.data.capture import LIGHTS, VIEWS, capture_name, live_checks, next_rep, save_capture

st.set_page_config(page_title="JewelInspect · Capture", page_icon="📷", layout="wide")
st.title("📷 StoneSet-Real capture")
st.caption("Follow docs/CAPTURE_PROTOCOL.md. Data source of everything saved here: **real**.")

session = st.text_input("Session folder name", value="session01")
folder = ROOT / "data" / "real" / "raw" / session
c1, c2, c3, c4 = st.columns(4)
piece = c1.text_input("Piece (number)", value="01")
state = c2.text_input("State (0 = as bought, 1, 2 … see defect log)", value="0")
light = c3.selectbox("Light", list(LIGHTS), format_func=lambda k: f"{k} — {LIGHTS[k]}")
view = c4.selectbox("View", list(VIEWS), format_func=lambda k: f"{k} — {VIEWS[k]}")
operator = st.text_input("Operator initials", value="")
notes = st.text_input("Notes (optional)", value="")

mode = st.radio("Source", ["Camera", "Upload"], horizontal=True)
data = None
if mode == "Camera":
    shot = st.camera_input("Take a photo (keep all 4 tray markers in view)")
    data = shot.getvalue() if shot is not None else None
else:
    up = st.file_uploader("Phone photo", type=["jpg", "jpeg", "png"])
    data = up.getvalue() if up is not None else None

if data:
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        st.error("Not a readable image.")
        st.stop()
    chk = live_checks(img)
    left, right = st.columns([2, 1])
    left.image(cv2.cvtColor(img, cv2.COLOR_BGR2RGB), use_container_width=True)
    with right:
        st.metric("Tray markers found", f"{len(chk['aruco_ids'])}/4")
        st.metric("Sharpness (variance of Laplacian)", f"{chk['blur_var']:.0f}")
        st.metric("Clipped highlights", f"{chk['clip_bright']:.1%}")
        if chk["mm_per_px"]:
            st.metric("Scale", f"{chk['mm_per_px'] * 1000:.1f} µm / px")
        if chk["ok"]:
            st.success("All checks passed.")
        else:
            for p in chk["problems"]:
                st.warning(p)
        rep = next_rep(folder, piece, state, light, view)
        st.write("Will be saved as:", f"`{capture_name(piece, state, light, view, rep)}`")
        if st.button("Save photo", type="primary", disabled=not chk["ok"] and not st.checkbox("Save anyway")):
            path, row = save_capture(data, folder, piece, state, light, view, operator, notes)
            st.success(f"Saved {path.name} → {folder} (metadata row appended)")
