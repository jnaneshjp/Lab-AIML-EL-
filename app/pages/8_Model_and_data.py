"""Model & data: EDA highlights, evaluation tables/figures read from results/, model cards, datasheet, policy."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd
import streamlit as st
from components import page, sidebar

page("Model & data", "🧠")
sidebar()
st.title("🧠 Model & data")
st.caption("Everything on this page is read from files in `results/`, `reports/` and `docs/`; all evaluation numbers are "
           "**synthetic-data** results (JewelSynth) unless a table says otherwise.")

from jewelinspect.config import get_paths  # noqa: E402

P = get_paths()
t1, t2, t3, t4, t5 = st.tabs(["EDA highlights", "Evaluation", "Model cards", "Datasheet", "Policy"])
with t1:
    s = P.reports / "eda_summary.md"
    figs = sorted(P.figures.glob("eda_*.png"))
    if not figs:
        st.info("No EDA figures yet: run notebook 02 or `python -m jewelinspect evaluate --exp EDA`.")
    else:
        eda = {}
        ej = sorted(P.results.glob("eda_*.json"))
        if ej:
            eda = {f["key"]: f["insight"] for f in json.loads(ej[-1].read_text(encoding="utf-8")).get("figures", [])}
        pick = st.multiselect("Figures", [f.stem for f in figs], default=[f.stem for f in figs[:4]])
        for f in figs:
            if f.stem in pick:
                st.image(str(f), use_container_width=True)
                if f.stem in eda:
                    st.caption(eda[f.stem])
    if s.exists():
        with st.expander("Full EDA summary (reports/eda_summary.md)"):
            st.markdown(s.read_text(encoding="utf-8"))
with t2:
    r = P.reports / "results.md"
    if r.exists():
        st.markdown(r.read_text(encoding="utf-8"))
        for f in sorted(P.figures.glob("E*_*.png")) + sorted(P.figures.glob("ablations.png")):
            st.image(str(f), caption=f.name, use_container_width=True)
    else:
        st.info("No evaluation results yet: run `python -m jewelinspect evaluate --all`.")
with t3:
    cards = sorted(P.docs.glob("MODEL_CARD*.md"))
    if not cards:
        st.info("Model cards are written in docs/MODEL_CARD_*.md.")
    for c in cards:
        with st.expander(c.stem.replace("MODEL_CARD_", "").replace("_", " ")):
            st.markdown(c.read_text(encoding="utf-8"))
    reg = P.models / "registry.json"
    if reg.exists():
        st.markdown("**Registered models** (`models/registry.json`)")
        st.json(json.loads(reg.read_text(encoding="utf-8")))
with t4:
    ds = P.docs / "DATASHEET.md"
    st.markdown(ds.read_text(encoding="utf-8") if ds.exists() else "docs/DATASHEET.md is missing.")
with t5:
    from jewelinspect.policy import load_policy

    pol = load_policy()
    st.markdown("Policy values are **assumptions** (docs/POLICY.md), tuned on validation data where stated.")
    st.dataframe(pd.DataFrame({"role_weight": pol.role_weight}).T, use_container_width=True)
    st.dataframe(pd.DataFrame({"zone_weight": pol.zone_weight}).T, use_container_width=True)
    st.dataframe(pd.DataFrame({k: {"base": v.base, "reworkable": v.reworkable} for k, v in pol.defects.items()}).T,
                 use_container_width=True)
    st.json({"levels": pol.levels.model_dump(), "decision": pol.decision.model_dump(), "costs": pol.costs.model_dump(),
             "calibrated": pol.calibrated})
