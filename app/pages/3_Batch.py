"""Batch inspection: many photos (files, a zip or a folder) → one batch with KPIs, Pareto, per-slot heatmap,
CSV and PDF export."""

from __future__ import annotations

import io
import sys
import zipfile
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cv2
import numpy as np
import plotly.express as px
import streamlit as st
from components import demo_banner, get_inspector, model_warnings, page, sidebar, sources_label

page("Batch", "📦")
sel = sidebar()
st.title("📦 Batch inspection")
if sel["design"] is None:
    st.stop()

from jewelinspect.store.db import create_batch, inspections, query, save_inspection, slot_defect_rates  # noqa: E402
from jewelinspect.viz.overlays import draw_overlay  # noqa: E402

c1, c2 = st.columns(2)
with c1:
    files = st.file_uploader("Photos or a .zip", type=["jpg", "jpeg", "png", "zip"], accept_multiple_files=True)
    folder = st.text_input("…or a folder on this computer", "")
with c2:
    batch_id = st.text_input("Batch id", value=f"B-{datetime.now(UTC).strftime('%Y%m%d-%H%M')}")
    source = st.selectbox("Data source of these photos", ["real", "synthetic", "simulated-demo"])
    st.caption(f"Design: **{sel['design']}** (change it in the sidebar)")


def _images() -> list[tuple[str, np.ndarray]]:
    out = []
    for f in files or []:
        data = f.read()
        if f.name.lower().endswith(".zip"):
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                for n in z.namelist():
                    if n.lower().endswith((".jpg", ".jpeg", ".png")):
                        im = cv2.imdecode(np.frombuffer(z.read(n), np.uint8), cv2.IMREAD_COLOR)
                        out.append((Path(n).name, im))
        else:
            out.append((f.name, cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)))
    if folder.strip():
        p = Path(folder.strip())
        if p.is_dir():
            for q in sorted(list(p.glob("*.jpg")) + list(p.glob("*.png")))[:500]:
                out.append((q.name, cv2.imdecode(np.fromfile(str(q), np.uint8), cv2.IMREAD_COLOR)))
        else:
            st.error(f"Folder not found: {p}")
    return out


if st.button("Run batch", type="primary"):
    ims = _images()
    if not ims:
        st.warning("Add photos, a zip or a folder first.")
    else:
        insp = get_inspector(sel["design"])
        model_warnings(insp)
        create_batch(batch_id, batch_id, sel["design"], source)
        bar = st.progress(0.0)
        for i, (name, im) in enumerate(ims):
            res, art = insp.inspect_full(im if im is not None else np.zeros((0, 0, 3), np.uint8), data_source=source,
                                         batch_id=batch_id, piece_id=Path(name).stem, image_path=name)
            ov = draw_overlay(art.image, res) if art.image is not None else None
            save_inspection(res, image=art.image, overlay=ov)
            bar.progress((i + 1) / len(ims), text=f"{name}: {res.decision}")
        st.session_state["active_batch"] = batch_id
        st.success(f"Batch {batch_id}: {len(ims)} images inspected and saved.")

batches = query("SELECT batch_id, name, design_id, created_at, data_source FROM batches ORDER BY created_at DESC")
if batches.empty:
    st.info("No batches yet.")
    st.stop()
cur = st.session_state.get("active_batch")
ids = batches["batch_id"].tolist()
bid = st.selectbox("Show batch", ids, index=ids.index(cur) if cur in ids else 0)
st.session_state["active_batch"] = bid
df = inspections(batch=bid)
demo_banner(df)
if df.empty:
    st.info("This batch has no inspections.")
    st.stop()
lab = sources_label(df)
first = df[df["parent_inspection_id"].isna()]
k1, k2, k3, k4 = st.columns(4)
k1.metric("Pieces", len(df))
k2.metric("First-pass yield", f"{(first['decision'] == 'PASS').mean():.0%}")
k3.metric("Review rate", f"{(df['decision'] == 'REVIEW').mean():.0%}")
k4.metric("REJECT", int((df["decision"] == "REJECT").sum()))
a, b = st.columns(2)
mix = df["decision"].value_counts().rename_axis("decision").reset_index(name="n")
a.plotly_chart(px.bar(mix, x="decision", y="n", color="decision", title=f"Decision mix ({lab})",
                      color_discrete_map={"PASS": "#3CA03C", "REVIEW": "#FFB000", "REWORK": "#1E6EC8", "REJECT": "#D22828"}),
               use_container_width=True)
d = query("SELECT d.type FROM defects d JOIN inspections i USING(inspection_id) WHERE i.batch_id=? AND d.uncertain=0", (bid,))
if len(d):
    vc = d["type"].value_counts().reset_index()
    vc.columns = ["defect", "n"]
    vc["cumulative share"] = vc["n"].cumsum() / vc["n"].sum()
    fig = px.bar(vc, x="defect", y="n", title=f"Defect Pareto ({lab})")
    fig.add_scatter(x=vc["defect"], y=vc["cumulative share"] * vc["n"].max(), mode="lines+markers", name="cumulative")
    b.plotly_chart(fig, use_container_width=True)
for design in df["design_id"].unique():
    r = slot_defect_rates(design, batch=bid)
    if len(r):
        st.plotly_chart(px.bar(r, x="slot_id", y="defect_rate", color="role", title=f"Per-slot defect rate — {design} ({lab})"),
                        use_container_width=True)
st.dataframe(df, use_container_width=True, hide_index=True)
e1, e2 = st.columns(2)
e1.download_button("⬇️ CSV", df.to_csv(index=False).encode(), file_name=f"{bid}.csv", mime="text/csv")
try:
    import tempfile

    from jewelinspect.reports.pdf import batch_report

    p = batch_report(bid, Path(tempfile.gettempdir()) / f"jewelinspect_{bid}.pdf")
    e2.download_button("📄 Batch PDF", p.read_bytes(), file_name=f"{bid}.pdf", mime="application/pdf")
except Exception as exc:  # noqa: BLE001
    e2.error(f"PDF could not be created: {exc}")
