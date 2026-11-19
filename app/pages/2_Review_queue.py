"""Review queue: a human makes the final call on REVIEW cases (and may override any decision)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cv2
import pandas as pd
import streamlit as st
from components import decision_badge, demo_banner, page, sidebar, sources_label

page("Review queue", "🧑‍⚖️")
sidebar()
st.title("🧑‍⚖️ Review queue")

from jewelinspect.schemas import ReviewRecord  # noqa: E402
from jewelinspect.store.db import (  # noqa: E402
    abs_path,
    get_result,
    inspections,
    pending_reviews,
    query,
    review_stats,
    save_review,
)

pend = pending_reviews()
demo_banner(pend)
st.caption(f"{len(pend)} pending item(s) — {sources_label(pend)}")
mode = st.radio("Work on", ["Pending REVIEW items", "Override any inspection"], horizontal=True)
if mode == "Pending REVIEW items":
    pool = pend
else:
    pool = inspections().head(200)
if pool.empty:
    st.success("Nothing to review.")
else:
    labels = [f"{r.inspection_id} · {r.design_id} · {r.timestamp[:16]}" for r in pool.itertuples()]
    pick = st.selectbox("Item", range(len(pool)), format_func=lambda i: labels[i])
    iid = pool.iloc[pick]["inspection_id"]
    res = get_result(iid)
    if res is None:
        st.error("This inspection could not be loaded.")
    else:
        left, right = st.columns([3, 2])
        row = query("SELECT overlay_path, image_path FROM inspections WHERE inspection_id=?", (iid,))
        ov = abs_path(row.iloc[0]["overlay_path"]) if len(row) else None
        if ov is not None and ov.exists():
            left.image(cv2.cvtColor(cv2.imread(str(ov)), cv2.COLOR_BGR2RGB), caption=f"Evidence overlay (data: {res.data_source})",
                       use_container_width=True)
        with right:
            st.markdown(f"System decision: {decision_badge(res.decision)} · quality {res.quality_score:.0f}",
                        unsafe_allow_html=True)
            st.markdown("**Why**")
            for r in res.decision_reasons[:8]:
                st.markdown(f"- {r}")
            if res.uncertainty.decision_if_defect:
                st.caption(f"If the uncertain findings are defects: {res.uncertainty.decision_if_defect}; if not: "
                           f"{res.uncertainty.decision_if_not_defect}")
            doubtful = [v for v in res.slots if v.uncertain or v.status != "ok"]
            if doubtful:
                st.dataframe(pd.DataFrame([{"slot": v.slot_id, "status": v.status, "uncertain": v.uncertain,
                                            "would be": v.uncertain_alt_status, "evidence": "; ".join(v.reasons[:2])}
                                           for v in doubtful]), hide_index=True, use_container_width=True)
            with st.form("review"):
                reviewer = st.text_input("Reviewer", value=st.session_state.get("reviewer", ""))
                final = st.radio("Final decision", ["PASS", "REWORK", "REJECT"], horizontal=True)
                note = st.text_area("Note")
                ok = st.form_submit_button("Save review", type="primary")
            if ok:
                if not reviewer.strip():
                    st.error("Please enter the reviewer's name.")
                else:
                    st.session_state["reviewer"] = reviewer
                    rev = ReviewRecord(inspection_id=iid, reviewer=reviewer.strip(), original_decision=res.decision,
                                       final_decision=final, note=note, data_source=res.data_source)
                    save_review(rev)
                    st.success(f"Saved review {rev.review_id}" + (" (override of an automatic decision)" if rev.is_override else ""))

st.markdown("### Agreement and override statistics")
stats = review_stats()
revs = query("SELECT * FROM reviews ORDER BY timestamp DESC")
if stats.get("n_reviews", 0) == 0:
    st.caption("No reviews stored yet.")
else:
    c1, c2, c3 = st.columns(3)
    c1.metric("Reviews", stats["n_reviews"])
    c2.metric("From the REVIEW queue", stats["n_from_review_queue"])
    c3.metric("Overrides of automatic decisions", stats["n_overrides_of_auto_decisions"])
    st.caption(f"Final decisions of reviewed REVIEW items: {stats['final_mix_of_reviewed']} — {sources_label(revs)}")
    st.dataframe(revs, use_container_width=True, hide_index=True)
