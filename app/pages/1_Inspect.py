"""Inspect page: one image against one design spec (spec §9, Inspect page)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # make app/components importable

import cv2
import numpy as np
import pandas as pd
import streamlit as st
from components import (
    decision_badge,
    design_ids,
    get_inspector,
    golden_rgb,
    model_warnings,
    page,
    sidebar,
    slot_badge,
    suggest_design,
)

page("Inspect", "🔍")
sel = sidebar()
st.title("🔍 Inspect")
if sel["design"] is None:
    st.stop()

from jewelinspect.synth.cases import CASES, make_case  # noqa: E402
from jewelinspect.viz.overlays import draw_overlay, heatmap_overlay  # noqa: E402

col_in, col_opt = st.columns([2, 1])
with col_in:
    src = st.radio("Image source", ["Sample case (synthetic)", "Upload", "Camera"], horizontal=True)
    img = None
    data_source = "synthetic"
    if src == "Upload":
        up = st.file_uploader("Photo of the piece", type=["jpg", "jpeg", "png", "bmp"])
        data_source = st.selectbox("Data source of this photo", ["real", "synthetic", "simulated-demo"])
        if up is not None:
            img = cv2.imdecode(np.frombuffer(up.read(), np.uint8), cv2.IMREAD_COLOR)
            if img is None:
                st.error("This file could not be read as an image (corrupt or unsupported format).")
    elif src == "Camera":
        cam = st.camera_input("Take a photo (top view, piece centred on the tray)")
        data_source = "real"
        if cam is not None:
            img = cv2.imdecode(np.frombuffer(cam.getvalue(), np.uint8), cv2.IMREAD_COLOR)
    else:
        case = st.selectbox("Case", list(CASES), index=0)
        img, _gt = make_case(case, sel["design"])
    design = sel["design"]
    if img is not None and src != "Sample case (synthetic)":
        ranked = suggest_design(img)
        if ranked:
            st.caption("Suggested designs (silhouette match, lower = closer): "
                       + ", ".join(f"{d} ({s:.2f})" for d, s in ranked[:3]))
            ids = design_ids()
            design = st.selectbox("Design to inspect against", ids, index=ids.index(ranked[0][0]))
with col_opt:
    st.markdown("**Overlay**")
    show_boxes = st.checkbox("Boxes", True)
    show_ids = st.checkbox("Slot ids", True)
    show_status = st.checkbox("Status markers", True)
    show_heat = st.checkbox("Anomaly heatmap", False)
    show_glare = st.checkbox("Glare mask", False)
    show_golden = st.checkbox("Golden reference side by side", True)
    use_sahi = st.checkbox("SAHI sliced detection (slower, small stones)", False)

if img is not None and st.button("Run inspection", type="primary"):
    try:
        insp = get_inspector(design, sahi=use_sahi)
        model_warnings(insp)
        with st.spinner("Inspecting…"):
            res, art = insp.inspect_full(img, data_source=data_source)
        st.session_state.update(last_result=res, last_art=art, saved_id=None)
    except Exception as exc:  # noqa: BLE001 - friendly message instead of a stack trace
        st.error(f"Inspection failed: {type(exc).__name__}: {exc}")

res = st.session_state.get("last_result")
art = st.session_state.get("last_art")
if res is None or art is None or art.image is None:
    if res is not None and res.error:
        st.error(res.error)
    st.stop()

st.markdown(f"## {decision_badge(res.decision)} &nbsp; quality score **{res.quality_score:.0f}** / 100 &nbsp; "
            f"stones **{res.found_count} / {res.expected_count}** found &nbsp; · data source: `{res.data_source}`",
            unsafe_allow_html=True)
ov = draw_overlay(art.image, res, boxes=show_boxes, slot_ids=show_ids, status=show_status,
                  anomaly_map=art.anomaly_map if show_heat else None, glare=art.glare if show_glare else None)
cols = st.columns(2 if show_golden else 1)
cols[0].image(cv2.cvtColor(ov, cv2.COLOR_BGR2RGB), caption=f"Overlay (data: {res.data_source})", use_container_width=True)
if show_golden:
    g = golden_rgb(res.design_id)
    if g is not None:
        cols[1].image(g, caption=f"Golden reference — {res.design_id} v{res.design_version}", use_container_width=True)
if show_heat and art.anomaly_map is None:
    st.info("No anomaly map for this inspection (no anomaly model loaded).")

import plotly.graph_objects as go  # noqa: E402

g1, g2 = st.columns([1, 2])
with g1:
    fig = go.Figure(go.Indicator(mode="gauge+number", value=res.quality_score, title={"text": "quality score"},
                                 gauge={"axis": {"range": [0, 100]},
                                        "steps": [{"range": [0, 80], "color": "#f3d0d0"}, {"range": [80, 100], "color": "#d6efd6"}]}))
    fig.update_layout(height=220, margin=dict(l=10, r=10, t=40, b=10))
    st.plotly_chart(fig, use_container_width=True)
with g2:
    st.markdown("#### Why")
    for r in res.decision_reasons:
        st.markdown(f"- {r}")
    if res.actions:
        st.markdown("#### Corrective actions")
        for a in res.actions:
            st.markdown(f"- {a}")
    notes = res.uncertainty.triggers + res.uncertainty.notes
    if notes:
        st.markdown("#### Uncertainty")
        for n in notes:
            st.markdown(f"- {n}")

st.markdown("#### Slots")
srows = [{"slot": v.slot_id, "role": v.role, "status": v.status, "uncertain": v.uncertain,
          "offset/d": None if v.offset_norm is None else round(v.offset_norm, 3),
          "size ratio": None if v.diam_ratio is None else round(v.diam_ratio, 3),
          "ΔE": None if v.delta_e is None else round(v.delta_e, 1),
          "stage-2": ", ".join(f"{k} {p:.2f}" for k, p in sorted(v.stage2_probs.items(), key=lambda t: -t[1])[:2]),
          "evidence": "; ".join(v.reasons[:2])} for v in res.slots]
st.dataframe(pd.DataFrame(srows), use_container_width=True, hide_index=True)
bad = [v for v in res.slots if v.status != "ok"]
if bad:
    st.markdown(" ".join(f"{v.slot_id} {slot_badge(v.status)}" for v in bad), unsafe_allow_html=True)
st.markdown("#### Defects")
if res.defects:
    st.dataframe(pd.DataFrame([{"id": d.defect_id, "type": d.type, "slot/zone": d.slot_id or d.zone_id, "level": d.level,
                                "severity": round(d.severity, 3), "uncertain": d.uncertain, "source": d.source_module,
                                "evidence": d.evidence} for d in res.defects]), use_container_width=True, hide_index=True)
else:
    st.caption("No defects.")
st.caption("Latency per stage (ms): " + ", ".join(f"{k} {v:.0f}" for k, v in res.latency_ms.items())
           + f" · registration {res.registration.method} (IoU {res.registration.silhouette_iou or 0:.2f})"
           + f" · models {res.model_versions} · config {res.config_hash}")
st.caption("A still image cannot prove a stone is loose; 'tilted' is a visible proxy only.")

b1, b2, b3 = st.columns(3)
from jewelinspect.store.db import request_review, save_inspection  # noqa: E402

heat = heatmap_overlay(art.image, art.anomaly_map) if art.anomaly_map is not None else None
if b1.button("💾 Save to database"):
    st.session_state["saved_id"] = save_inspection(res, image=art.image, overlay=ov, heatmap=heat)
    st.success(f"Saved {st.session_state['saved_id']}")
if b2.button("🧑‍⚖️ Send to review"):
    iid = st.session_state.get("saved_id") or save_inspection(res, image=art.image, overlay=ov, heatmap=heat)
    st.session_state["saved_id"] = iid
    request_review(iid, "sent by operator from the Inspect page", res.data_source)
    st.success(f"{iid} is in the review queue (the system decision {res.decision} is kept for the record).")
from jewelinspect.reports.pdf import piece_report  # noqa: E402

try:
    import tempfile

    pdf_path = Path(tempfile.gettempdir()) / f"jewelinspect_{res.inspection_id}.pdf"
    piece_report(res, pdf_path, image=art.image, overlay=ov, heatmap=heat)
    b3.download_button("📄 Download PDF", pdf_path.read_bytes(), file_name=f"{res.inspection_id}.pdf",
                       mime="application/pdf")
except Exception as exc:  # noqa: BLE001
    b3.error(f"PDF could not be created: {exc}")
