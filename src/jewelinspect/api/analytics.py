"""Numbers for the Home, Batch and Analytics screens, computed from the inspection database.

KPI definitions are the same as in ``store.db.kpis``; this module adds one filter that applies to every
chart at once, so two charts on one screen can never describe different sets of pieces.
"""

from __future__ import annotations

import pandas as pd

from jewelinspect.api import models as m
from jewelinspect.store import db


def review_stats(ids: set[str] | None = None) -> m.ReviewStats:
    """Agreement and override statistics, for all reviews or only those of the given inspections."""
    r = db.query("SELECT * FROM reviews")
    if ids is not None:
        r = r[r["inspection_id"].isin(ids)]
    if r.empty:
        return m.ReviewStats()
    queue = r[r["original_decision"] == "REVIEW"]
    auto = r[r["original_decision"] != "REVIEW"]
    overrides = int((auto["original_decision"] != auto["final_decision"]).sum())
    return m.ReviewStats(n_reviews=len(r), n_from_review_queue=len(queue), n_overrides_of_auto_decisions=overrides,
                         override_rate=overrides / len(auto) if len(auto) else None,
                         final_mix_of_reviewed=queue["final_decision"].value_counts().to_dict(),
                         data_sources=sorted(r["data_source"].unique()))


def analytics(source: str | None = None, design: str | None = None, batch: str | None = None) -> m.Analytics:
    df = db.inspections(source=source, design=design, batch=batch)
    ids = set(df["inspection_id"])
    first = df[df["parent_inspection_id"].isna()]  # first-pass yield ignores reinspections
    defects = db.query("SELECT d.inspection_id, d.type, i.design_id FROM defects d JOIN inspections i USING(inspection_id) "
                       "WHERE d.uncertain=0")
    defects = defects[defects["inspection_id"].isin(ids)]
    counts = defects["type"].value_counts()
    share = counts.cumsum() / max(counts.sum(), 1)
    by_design = defects.groupby(["design_id", "type"]).size()

    slots = db.query("SELECT s.inspection_id, i.design_id, s.slot_id, s.role, s.status FROM slot_results s "
                     "JOIN inspections i USING(inspection_id)")
    slots = slots[slots["inspection_id"].isin(ids)].assign(not_ok=lambda d: d["status"] != "ok")
    rates = slots.groupby(["design_id", "slot_id", "role"])["not_ok"].agg(["mean", "size"])

    trend = []
    if len(df):
        for day, g in df.groupby(pd.to_datetime(df["timestamp"]).dt.date.astype(str)):
            trend.append(m.TrendDay(day=day, n=len(g), pass_rate=float((g["decision"] == "PASS").mean()),
                                    decisions=g["decision"].value_counts().to_dict()))
    return m.Analytics(
        data_sources=sorted(df["data_source"].unique()),
        kpis=m.Kpis(inspections=len(df),
                    first_pass_yield=float((first["decision"] == "PASS").mean()) if len(first) else None,
                    review_rate=float((df["decision"] == "REVIEW").mean()) if len(df) else None,
                    top_defect=counts.index[0] if len(counts) else None),
        decision_mix=df["decision"].value_counts().to_dict(),
        pareto=[m.ParetoBar(type=t, n=int(n), cumulative_share=float(share[t])) for t, n in counts.items()],
        by_design=[m.DesignDefects(design_id=d, type=t, n=int(n)) for (d, t), n in by_design.items()],
        slot_rates=[m.SlotRate(design_id=d, slot_id=s, role=r, not_ok_rate=float(v["mean"]), n=int(v["size"]))
                    for (d, s, r), v in rates.iterrows()],
        trend=trend, reviews=review_stats(ids))
