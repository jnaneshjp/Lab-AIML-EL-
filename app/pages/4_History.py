"""History & reinspection: filter past inspections, open one, reinspect a piece and compare before/after."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cv2
import numpy as np
import streamlit as st
from components import decision_badge, demo_banner, get_inspector, page, sidebar, sources_label

page("History & reinspection", "🕘")
sidebar()
st.title("🕘 History & reinspection")

from jewelinspect.store.db import abs_path, compare, get_result, inspections, query, save_inspection  # noqa: E402
from jewelinspect.viz.overlays import draw_overlay  # noqa: E402

all_df = inspections()
demo_banner(all_df)
if all_df.empty:
    st.info("No inspections yet. Run `python -m jewelinspect demo seed` or use the Inspect page.")
    st.stop()
f1, f2, f3, f4 = st.columns(4)
design = f1.selectbox("Design", ["(all)"] + sorted(all_df["design_id"].unique()))
decision = f2.selectbox("Decision", ["(all)", "PASS", "REVIEW", "REWORK", "REJECT"])
source = f3.selectbox("Data source", ["(all)"] + sorted(all_df["data_source"].unique()))
piece_q = f4.text_input("Piece id contains", "")
df = inspections(design=None if design == "(all)" else design, decision=None if decision == "(all)" else decision,
                 source=None if source == "(all)" else source)
if piece_q:
    df = df[df["piece_id"].fillna("").str.contains(piece_q, case=False)]
st.caption(f"{len(df)} inspections — {sources_label(df)}")
st.dataframe(df, use_container_width=True, hide_index=True, height=260)
if df.empty:
    st.stop()

pick = st.selectbox("Open inspection", df["inspection_id"].tolist(),
                    format_func=lambda i: f"{i} · {df.set_index('inspection_id').loc[i, 'piece_id']}")
res = get_result(pick)
if res is None:
    st.error("Could not load this inspection.")
    st.stop()
row = query("SELECT overlay_path FROM inspections WHERE inspection_id=?", (pick,))
st.markdown(f"{decision_badge(res.decision)} · quality {res.quality_score:.0f} · {res.found_count}/{res.expected_count} stones "
            f"· piece `{res.piece_id}` · data source `{res.data_source}`"
            + (f" · reinspection of `{res.parent_inspection_id}`" if res.parent_inspection_id else ""), unsafe_allow_html=True)
p = abs_path(row.iloc[0]["overlay_path"]) if len(row) else None
if p is not None and p.exists():
    st.image(cv2.cvtColor(cv2.imread(str(p)), cv2.COLOR_BGR2RGB), width=520, caption=f"data: {res.data_source}")

st.markdown("### Before / after")
children = query("SELECT inspection_id FROM inspections WHERE parent_inspection_id=?", (pick,))
parent = get_result(res.parent_inspection_id) if res.parent_inspection_id else None
pair = None
if parent is not None:
    pair = (parent, res)
elif len(children):
    pair = (res, get_result(children.iloc[0]["inspection_id"]))
up = st.file_uploader("Reinspect this piece: upload the photo taken after rework", type=["jpg", "jpeg", "png"])
if up is not None and st.button("Reinspect", type="primary"):
    img = cv2.imdecode(np.frombuffer(up.read(), np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        st.error("The file could not be read as an image.")
    else:
        insp = get_inspector(res.design_id)
        new, art = insp.inspect_full(img, data_source=res.data_source, piece_id=res.piece_id, batch_id=res.batch_id,
                                     parent_inspection_id=res.inspection_id)
        save_inspection(new, image=art.image, overlay=draw_overlay(art.image, new) if art.image is not None else None)
        pair = (res, new)
        st.success(f"Saved reinspection {new.inspection_id}")
if pair and pair[1] is not None:
    before, after = pair
    c = compare(before, after)
    a, b, d = st.columns(3)
    a.metric("Resolved", len(c["resolved"]))
    b.metric("Remaining", len(c["remaining"]))
    d.metric("New", len(c["new"]))
    st.markdown(f"Before: {decision_badge(before.decision)} → after: {decision_badge(after.decision)} "
                f"(data: {after.data_source})", unsafe_allow_html=True)
    st.json({"resolved": c["resolved"], "remaining": c["remaining"], "new": c["new"]})
else:
    st.caption("No reinspection linked to this inspection yet.")
