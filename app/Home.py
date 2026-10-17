"""JewelInspect — Home page (`streamlit run app/Home.py`)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import streamlit as st
from components import page, sidebar

page("Home")
sel = sidebar()
st.title("JewelInspect")
st.subheader("Design-aware AI for jewellery stone-setting defect inspection")
st.markdown(
    "Upload a photo of a stone-set piece, choose its design, and JewelInspect checks every stone "
    "slot against the stored design specification, scores the severity of each defect and decides "
    "**PASS / REVIEW / REWORK / REJECT** — sending uncertain cases to a human reviewer."
)
st.info("Walking skeleton (Phase 2): the Inspect page works with the classical detector. "
        "Dashboards, history and analytics arrive in Phase 9.")
