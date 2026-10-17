"""PASS / REVIEW / REWORK / REJECT with decision-relevant uncertainty (O5, S4, Gap 5).

Rules (from configs/policy.yaml):
1. REJECT  if any defect is non-reworkable, or #critical ≥ max_critical_before_reject.
2. REWORK  if any defect is major or critical, or quality_score < pass_min_quality.
3. PASS    otherwise (minor findings are listed as notes).

Decision-relevant uncertainty: we decide twice — once treating every *uncertain* finding as a
real defect and once ignoring it. If the two answers differ, the doubt actually matters for the
outcome, so the piece goes to a human (REVIEW). If both answers agree, the doubt is irrelevant and
is only recorded as a note. Global triggers (bad image, failed registration, wrong design?) always
force REVIEW because then *no* finding can be trusted.
"""

from __future__ import annotations

import copy

from jewelinspect.inspect.severity import apply_non_reworkable, quality_score
from jewelinspect.schemas import Defect, Policy


def _rules(defects: list[Defect], policy: Policy) -> tuple[str, list[str], float]:
    defects = copy.deepcopy(defects)  # non-reworkable marking must not leak between the two passes
    reasons: list[str] = []
    fired = apply_non_reworkable(defects, policy)
    q = quality_score(defects)
    n_crit = sum(d.level == "critical" for d in defects)
    if fired:
        return "REJECT", fired, q
    if n_crit >= policy.decision.max_critical_before_reject:
        return "REJECT", [f"{n_crit} critical defects ≥ max_critical_before_reject "
                          f"({policy.decision.max_critical_before_reject})"], q
    serious = [d for d in defects if d.level in ("major", "critical")]
    if serious:
        for d in serious:
            where = f" slot {d.slot_id}" if d.slot_id else (f" zone {d.zone_id}" if d.zone_id else "")
            reasons.append(f"{d.level} {d.type}{where} (severity {d.severity:.2f})")
        return "REWORK", reasons, q
    if q < policy.decision.pass_min_quality:
        return "REWORK", [f"quality score {q:.1f} < pass_min_quality {policy.decision.pass_min_quality:g}"], q
    notes = [f"minor {d.type}" + (f" slot {d.slot_id}" if d.slot_id else "") for d in defects]
    return "PASS", (["no defects found"] if not defects else ["only minor findings: " + "; ".join(notes)]), q


def decide_confident(defects: list[Defect], policy: Policy) -> tuple[str, list[str], float]:
    """Apply the rules to a list of defects taken at face value (used for ground truth)."""
    return _rules(defects, policy)


def decide(defects: list[Defect], policy: Policy, global_triggers: list[str] | None = None
           ) -> tuple[str, list[str], float, dict]:
    """Full decision with decision-relevant uncertainty.

    Returns (decision, reasons, quality_score, info) where ``info`` holds both hypothetical
    decisions so the GUI and the PDF can explain *why* a piece went to REVIEW.
    """
    global_triggers = list(global_triggers or [])
    certain = [d for d in defects if not d.uncertain]
    d_if_defect, r_if_defect, q_if_defect = _rules(defects, policy)
    d_if_not, r_if_not, q_if_not = _rules(certain, policy)
    info = {"decision_if_defect": d_if_defect, "decision_if_not_defect": d_if_not, "notes": []}
    n_unc = len(defects) - len(certain)
    if global_triggers:
        reasons = [f"REVIEW: {t}" for t in global_triggers]
        return "REVIEW", reasons + r_if_not, q_if_not, info
    if d_if_defect != d_if_not:
        reasons = [f"REVIEW: decision depends on {n_unc} uncertain finding(s) "
                   f"({d_if_not} if not defects, {d_if_defect} if defects)"]
        reasons += [f"uncertain {d.type}" + (f" slot {d.slot_id}" if d.slot_id else "") + f": {d.evidence}"
                    for d in defects if d.uncertain]
        return "REVIEW", reasons, q_if_not, info
    if n_unc:
        info["notes"].append(f"{n_unc} uncertain finding(s) do not change the decision ({d_if_not}): "
                             + "; ".join(f"{d.type}" + (f" slot {d.slot_id}" if d.slot_id else "")
                                         for d in defects if d.uncertain))
    # Same decision either way: explain it with the certain findings only; the doubts are notes.
    return d_if_not, r_if_not, q_if_not, info
