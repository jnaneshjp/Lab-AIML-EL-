"""Inspect page: one image against one design spec."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # make app/components importable

import cv2
import numpy as np
import pandas as pd
import streamlit as st
from components import decision_badge, get_inspector, page, sidebar

page("Inspect", "🔍")
sel = sidebar()
st.title("🔍 Inspect")
if sel["design"] is None:
    st.stop()

from jewelinspect.synth.cases import CASES, make_case  # noqa: E402
from jewelinspect.viz.overlays import draw_overlay  # noqa: E402

col_in, col_opt = st.columns([2, 1])
with col_in:
    src = st.radio("Image source", ["Sample case (synthetic)", "Upload"], horizontal=True)
    img = None
    data_source = "synthetic"
    if src == "Upload":
        up = st.file_uploader("Photo of the piece", type=["jpg", "jpeg", "png", "bmp"])
        data_source = st.selectbox("Data source of this photo", ["real", "synthetic", "simulated-demo"])
        if up is not None:
            img = cv2.imdecode(np.frombuffer(up.read(), np.uint8), cv2.IMREAD_COLOR)
            if img is None:
                st.error("This file could not be read as an image.")
    else:
        case = st.selectbox("Case", list(CASES), index=0)
        img, _gt = make_case(case, sel["design"])
with col_opt:
    show_ids = st.checkbox("Slot ids", True)
    show_status = st.checkbox("Status markers", True)
    show_boxes = st.checkbox("Boxes", True)
    show_glare = st.checkbox("Glare mask", False)

if img is not None and st.button("Run inspection", type="primary"):
    insp = get_inspector(sel["design"])
    for w in getattr(insp, "warnings", []):
        st.warning(w)
    res, art = insp.inspect_full(img, data_source=data_source)
    st.session_state["last_result"] = res
    st.session_state["last_art"] = art

res = st.session_state.get("last_result")
art = st.session_state.get("last_art")
if res is not None and art is not None and art.image is not None:
    st.markdown(f"## {decision_badge(res.decision)} &nbsp; quality score **{res.quality_score:.0f}** / 100 &nbsp; "
                f"stones **{res.found_count} / {res.expected_count}** found &nbsp; · data source: `{res.data_source}`",
                unsafe_allow_html=True)
    ov = draw_overlay(art.image, res, boxes=show_boxes, slot_ids=show_ids, status=show_status,
                      glare=art.glare if show_glare else None)
    st.image(cv2.cvtColor(ov, cv2.COLOR_BGR2RGB), caption=f"Overlay ({res.data_source})", use_container_width=True)
    st.markdown("**Why:** " + " · ".join(res.decision_reasons))
    st.dataframe(pd.DataFrame([{"slot": v.slot_id, "role": v.role, "status": v.status, "uncertain": v.uncertain,
                                "offset/d": v.offset_norm, "size ratio": v.diam_ratio, "reasons": "; ".join(v.reasons)}
                               for v in res.slots]), use_container_width=True)
elif res is not None:
    st.error(res.error or "Inspection failed.")
