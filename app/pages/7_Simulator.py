"""Production-line simulator — always labelled SIMULATION. A JewelSynth stream is rendered and really
inspected piece by piece; a p-chart and a per-slot drift monitor watch the results."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cv2
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from components import design_ids, get_inspector, page, sidebar

page("Simulator", "🏭")
sel = sidebar()
st.title("🏭 Production-line simulator")
st.error("**SIMULATION** — synthetic pieces (JewelSynth) with an injected drift scenario. Data source: simulated-demo. "
         "Nothing on this page is a real production result.", icon="🧪")

from jewelinspect.designs.spec_io import load_spec  # noqa: E402
from jewelinspect.sim.line import LineSimulator  # noqa: E402

ids = [d for d in design_ids() if d not in ("PAVE-01", "MARQ-01")]
c1, c2, c3 = st.columns(3)
design = c1.selectbox("Design", ids, index=ids.index("HALO-01") if "HALO-01" in ids else 0)
spec = load_spec(design)
n = c1.slider("Pieces", 10, 120, 40, step=5)
rate = c2.slider("Background defect probability per piece", 0.0, 0.6, 0.15, step=0.05)
drift_slot = c2.selectbox("Drift at slot k", [s.slot_id for s in spec.slots],
                          index=min(1, len(spec.slots) - 1))
after = c3.slider("… after N pieces", 5, 60, 15, step=5)
drift_rate = c3.slider("Drift strength (probability the slot fails)", 0.1, 1.0, 0.8, step=0.1)
kind = c3.selectbox("Drift type", ["missing", "misaligned"])
subgroup = c1.number_input("p-chart subgroup size", 2, 10, 5)

if st.button("▶️ Start simulation", type="primary"):
    sim = LineSimulator(design, n_pieces=n, drift_slot=drift_slot, drift_after=after, drift_rate=drift_rate,
                        drift_kind=kind, defect_prob=rate, subgroup=int(subgroup), inspector=get_inspector(design))
    k1, k2, k3, k4 = st.columns(4)
    m1, m2, m3, m4 = k1.empty(), k2.empty(), k3.empty(), k4.empty()
    chart, alert_box, img_box = st.empty(), st.empty(), st.empty()
    bar = st.progress(0.0)
    state = {"first_alert": None}

    def on_piece(i, rec, s):
        dec = [r["decision"] for r in s.log]
        m1.metric("Pieces inspected", len(dec))
        m2.metric("First-pass yield", f"{dec.count('PASS') / len(dec):.0%}")
        m3.metric("Review rate", f"{dec.count('REVIEW') / len(dec):.0%}")
        m4.metric("Drift injected so far", sum(r["drift_injected"] for r in s.log))
        pts = s.pchart.points()
        lim = s.pchart.limits()
        fig = go.Figure()
        if pts:
            fig.add_scatter(x=[p["end_piece"] for p in pts], y=[p["p"] for p in pts], mode="lines+markers",
                            name="defective fraction", marker=dict(color=["#D22828" if p["out_of_control"] else "#1E6EC8" for p in pts]))
        if lim:
            for y, name in ((lim[0], "centre line p̄"), (lim[2], "UCL (3σ)"), (lim[1], "LCL")):
                fig.add_hline(y=y, line_dash="dash" if name != "centre line p̄" else "solid", annotation_text=name)
        fig.add_vline(x=after, line_dash="dot", annotation_text="drift starts")
        fig.update_layout(title="p-chart of the defective fraction (SIMULATION, data: simulated-demo)", height=330,
                          xaxis_title="piece", yaxis_title="share not PASS", yaxis_range=[0, 1.05])
        chart.plotly_chart(fig, use_container_width=True, key=f"pchart_{i}")
        if rec["alerts"]:
            a = rec["alerts"][0]
            if state["first_alert"] is None:
                state["first_alert"] = i + 1
            alert_box.error(f"🚨 ALERT (simulation): drift at slot **{a['slot_id']}** — {a['recent_defects']} defects in the "
                            f"last {a['window']} pieces vs baseline rate {a['baseline_rate']:.0%} (p = {a['p_value']:.1e}); "
                            f"first raised at piece {state['first_alert']}.")
        img_box.image(cv2.cvtColor(rec["image"], cv2.COLOR_BGR2RGB), width=260,
                      caption=f"piece {i + 1}: {rec['decision']} (GT {rec['gt_decision']}) — SIMULATION")
        bar.progress((i + 1) / n)

    summary = sim.run(on_piece)
    st.session_state["sim_summary"] = summary
    if summary["first_alert"]:
        st.success(f"Drift detected at slot {summary['first_alert']['slot_id']} after piece {summary['first_alert']['piece']} "
                   f"(injected at slot {drift_slot} from piece {after + 1}).")
    else:
        st.warning("No drift alert was raised in this run.")
    st.dataframe(pd.DataFrame(sim.log).drop(columns=["alerts"]), use_container_width=True, hide_index=True)
