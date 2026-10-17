"""Severity, quality score and decision rules (spec §7), including the spec's worked examples."""

from __future__ import annotations

from jewelinspect.inspect.decision import decide, decide_confident
from jewelinspect.inspect.severity import extent_misaligned, extent_scratch, make_defect, quality_score
from jewelinspect.policy import load_policy

POL = load_policy()


def test_spec_examples_missing_accent_major_centre_critical_short_scratch_minor() -> None:
    accent = make_defect("d1", "missing_stone", POL, role="accent", zone_kind="setting", slot_id="H01")
    centre = make_defect("d2", "missing_stone", POL, role="centre", zone_kind="centre_setting", slot_id="C01")
    short = make_defect("d3", "scratch", POL, zone_kind="metal_front", extent=extent_scratch(40, 1024, POL))
    assert accent.level == "major"
    assert centre.level == "critical"
    assert short.level == "minor"


def test_role_weight_is_one_for_defects_without_a_stone() -> None:
    a = make_defect("a", "scratch", POL, role="accent", zone_kind="metal_front", extent=1.0)
    b = make_defect("b", "scratch", POL, role=None, zone_kind="metal_front", extent=1.0)
    assert a.severity == b.severity == 0.6 * 0.6


def test_misalignment_extent() -> None:
    assert extent_misaligned(0.15, 0.15) == 0.5
    assert extent_misaligned(0.6, 0.15) == 1.0


def test_quality_score_compounds() -> None:
    d = [make_defect(f"s{i}", "scratch", POL, zone_kind="metal_front", extent=0.5) for i in range(3)]
    assert abs(quality_score(d) - 100 * (1 - 0.18) ** 3) < 0.01


def test_decision_rules() -> None:
    assert decide_confident([], POL)[0] == "PASS"
    minor = make_defect("m", "scratch", POL, zone_kind="metal_edge", extent=0.3)
    assert decide_confident([minor], POL)[0] == "PASS"
    accent = make_defect("a", "missing_stone", POL, role="accent", zone_kind="setting", slot_id="H01")
    assert decide_confident([accent], POL)[0] == "REWORK"
    crit = [make_defect(f"c{i}", "missing_stone", POL, role="centre", zone_kind="centre_setting", slot_id=f"C{i}")
            for i in range(3)]
    assert decide_confident(crit, POL)[0] == "REJECT"
    seat = [make_defect("x", "missing_stone", POL, role="centre", zone_kind="centre_setting", slot_id="C01"),
            make_defect("y", "prong_defect", POL, role="centre", zone_kind="centre_setting", slot_id="C01")]
    decision, reasons, _ = decide_confident(seat, POL)
    assert decision == "REJECT" and "non-reworkable" in reasons[0]
    many_minor = [make_defect(f"m{i}", "scratch", POL, zone_kind="metal_front", extent=0.45) for i in range(3)]
    assert all(d.level == "minor" for d in many_minor)
    assert decide_confident(many_minor, POL)[0] == "REWORK"  # quality < 80


def test_decision_relevant_uncertainty() -> None:
    unsure = make_defect("u", "missing_stone", POL, role="accent", zone_kind="setting", slot_id="H01", uncertain=True)
    decision, reasons, _, info = decide([unsure], POL)
    assert decision == "REVIEW"
    assert info["decision_if_defect"] == "REWORK" and info["decision_if_not_defect"] == "PASS"
    # uncertainty that cannot change the outcome is only a note
    sure = make_defect("s", "missing_stone", POL, role="centre", zone_kind="centre_setting", slot_id="C01")
    tiny = make_defect("t", "scratch", POL, zone_kind="metal_edge", extent=0.1, uncertain=True)
    decision, _, _, info = decide([sure, tiny], POL)
    assert decision == "REWORK" and info["notes"]
    assert decide([], POL, global_triggers=["image is blank"])[0] == "REVIEW"
