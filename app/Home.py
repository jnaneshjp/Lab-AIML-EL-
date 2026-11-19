"""JewelInspect — Home page (`streamlit run app/Home.py`)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import streamlit as st
from components import decision_badge, demo_banner, page, sidebar, sources_label

page("Home")
sel = sidebar()
st.title("💎 JewelInspect")
st.subheader("Design-aware AI for jewellery stone-setting defect inspection")
st.markdown(
    "Upload a photo of a stone-set piece, choose its design, and JewelInspect checks every stone slot against the "
    "stored design specification, scores the severity of each defect and decides **PASS / REVIEW / REWORK / REJECT** "
    "— sending uncertain cases to a human reviewer."
)

from jewelinspect.store.db import inspections, kpis  # noqa: E402

try:
    df = inspections()
    k = kpis()
except Exception as exc:  # noqa: BLE001 - a broken database must not break the home page
    st.error(f"The inspection database could not be read ({type(exc).__name__}). Run `python -m jewelinspect demo seed`.")
    st.stop()

demo_banner(df)
if df.empty:
    st.info("No inspections yet. Run `python -m jewelinspect demo seed` for simulated-demo data, or use the Inspect page.")
    st.stop()

c1, c2, c3, c4 = st.columns(4)
c1.metric("Inspections", k["inspections"])
c2.metric("First-pass yield", f"{k['first_pass_yield']:.0%}")
c3.metric("Review rate", f"{k['review_rate']:.0%}")
c4.metric("Top defect", k["top_defect"])
st.caption(f"KPIs computed from the inspection database — {sources_label(df)}")

import plotly.express as px  # noqa: E402

left, right = st.columns([1, 2])
with left:
    mix = df["decision"].value_counts().rename_axis("decision").reset_index(name="n")
    fig = px.pie(mix, names="decision", values="n", color="decision", hole=0.45,
                 color_discrete_map={"PASS": "#3CA03C", "REVIEW": "#FFB000", "REWORK": "#1E6EC8", "REJECT": "#D22828"},
                 title=f"Decision mix ({sources_label(df)})")
    st.plotly_chart(fig, use_container_width=True)
with right:
    st.markdown("#### Recent inspections")
    rec = df.head(12).copy()
    rec["decision"] = rec["decision"].map(lambda d: d)
    st.dataframe(rec[["timestamp", "design_id", "piece_id", "batch_id", "decision", "quality_score", "data_source"]],
                 use_container_width=True, hide_index=True)
    last = df.iloc[0]
    st.markdown(f"Latest: {decision_badge(last['decision'])} `{last['inspection_id']}` · {last['design_id']}",
                unsafe_allow_html=True)
st.markdown("**Pages:** Inspect · Review queue · Batch · History & reinspection · Analytics · Design library · "
            "Production-line simulator (SIMULATION) · Model & data · Settings")
