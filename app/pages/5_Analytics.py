"""Analytics: defect frequency + Pareto, design-wise distribution, position-wise patterns on the design image,
trend, decision mix, review/override rates. Every chart names its data source."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from components import demo_banner, golden_rgb, page, sidebar, sources_label
from PIL import Image

page("Analytics", "📊")
sel = sidebar()
st.title("📊 Analytics")

from jewelinspect.designs.spec_io import load_spec  # noqa: E402
from jewelinspect.store.db import inspections, query, review_stats, slot_defect_rates  # noqa: E402

df = inspections()
demo_banner(df)
if df.empty:
    st.info("No inspections yet. Run `python -m jewelinspect demo seed`.")
    st.stop()
src = st.selectbox("Data source", ["(all)"] + sorted(df["data_source"].unique()))
if src != "(all)":
    df = df[df["data_source"] == src]
lab = sources_label(df)
d = query("SELECT d.*, i.design_id AS design, i.timestamp FROM defects d JOIN inspections i USING(inspection_id)")
d = d[d["inspection_id"].isin(df["inspection_id"]) & (d["uncertain"] == 0)]

a, b = st.columns(2)
if len(d):
    vc = d["type"].value_counts().reset_index()
    vc.columns = ["defect", "n"]
    vc["cum"] = vc["n"].cumsum() / vc["n"].sum()
    fig = go.Figure([go.Bar(x=vc["defect"], y=vc["n"], name="count"),
                     go.Scatter(x=vc["defect"], y=vc["cum"], yaxis="y2", name="cumulative share", mode="lines+markers")])
    fig.update_layout(title=f"Defect frequency and Pareto ({lab})", yaxis2=dict(overlaying="y", side="right", range=[0, 1.05]))
    a.plotly_chart(fig, use_container_width=True)
    dd = d.groupby(["design", "type"]).size().reset_index(name="n")
    b.plotly_chart(px.bar(dd, x="design", y="n", color="type", title=f"Design-wise defect distribution ({lab})"),
                   use_container_width=True)
else:
    a.caption("No certain defects recorded.")

st.markdown("### Position-wise patterns")
design = st.selectbox("Design", sorted(df["design_id"].unique()),
                      index=sorted(df["design_id"].unique()).index(sel["design"]) if sel["design"] in set(df["design_id"]) else 0)
r = slot_defect_rates(design)
if len(r):
    spec = load_spec(design)
    pos = pd.DataFrame([{"slot_id": s.slot_id, "x": s.x, "y": s.y, "d": s.diameter} for s in spec.slots]).merge(r, on="slot_id")
    fig = go.Figure()
    g = golden_rgb(design)
    if g is not None:
        fig.add_layout_image(dict(source=Image.fromarray(g), xref="x", yref="y", x=0,
                                  y=0, sizex=spec.canonical_size, sizey=spec.canonical_size, sizing="stretch", opacity=0.6,
                                  layer="below"))
    fig.add_scatter(x=pos["x"], y=pos["y"], mode="markers+text", text=pos["slot_id"], textposition="top center",
                    marker=dict(size=(pos["d"] / 4).clip(8, 40), color=pos["defect_rate"], colorscale="Reds", cmin=0,
                                cmax=max(0.3, float(pos["defect_rate"].max())), showscale=True,
                                colorbar=dict(title="defect rate"), line=dict(color="black", width=1)),
                    hovertext=[f"{s}: {v:.0%} of {n} inspections" for s, v, n in zip(pos["slot_id"], pos["defect_rate"], pos["n"])])
    fig.update_xaxes(range=[0, spec.canonical_size], visible=False)
    fig.update_yaxes(range=[spec.canonical_size, 0], visible=False, scaleanchor="x")
    fig.update_layout(title=f"Per-slot defect rate drawn on {design} ({lab})", height=560)
    st.plotly_chart(fig, use_container_width=True)
else:
    st.caption("No slot results for this design.")

c, e = st.columns(2)
t = df.copy()
t["day"] = pd.to_datetime(t["timestamp"]).dt.date
trend = t.groupby("day").agg(n=("inspection_id", "count"), pass_rate=("decision", lambda s: (s == "PASS").mean())).reset_index()
c.plotly_chart(px.line(trend, x="day", y="pass_rate", markers=True, title=f"Trend: PASS rate per day ({lab})"),
               use_container_width=True)
mix = t.groupby(["day", "decision"]).size().reset_index(name="n")
e.plotly_chart(px.bar(mix, x="day", y="n", color="decision", title=f"Decision mix per day ({lab})",
                      color_discrete_map={"PASS": "#3CA03C", "REVIEW": "#FFB000", "REWORK": "#1E6EC8", "REJECT": "#D22828"}),
               use_container_width=True)
rs = review_stats()
st.markdown(f"**Review rate** {(df['decision'] == 'REVIEW').mean():.0%} · **reviews stored** {rs.get('n_reviews', 0)} · "
            f"**overrides of automatic decisions** {rs.get('n_overrides_of_auto_decisions', 0)} ({lab})")
