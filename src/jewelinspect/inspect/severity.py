"""Role-aware severity and the quality score (Gap 5).

severity = clip(base[type] × role_weight[role] × zone_weight[zone] × extent, 0, 1)

Why multiply: each factor answers one question — how bad is this *type* of defect, how important
is the *stone* it affects (a centre stone is the reason the piece is bought), how visible is the
*place* it is in, and how *large* it is. Multiplying keeps the result in [0, 1] and makes any
factor near zero switch the defect off. All numbers come from ``configs/policy.yaml``.

quality_score = 100 × Π(1 − severity_i): several small defects compound, so three minor scratches
can still drop a piece below the PASS threshold.
"""

from __future__ import annotations

from collections import defaultdict

from jewelinspect.schemas import Defect, Policy

STONE_DEFECTS = {"missing_stone", "misaligned_stone", "wrong_stone", "tilted_stone", "prong_defect"}


def role_weight(policy: Policy, role: str | None) -> float:
    """Defects without a stone (scratch, surface anomaly) use weight 1."""
    return 1.0 if role is None else float(policy.role_weight[role])


def zone_weight(policy: Policy, zone_kind: str | None) -> float:
    return float(policy.zone_weight[zone_kind or "metal_front"])


def extent_misaligned(offset_norm: float, tol_offset: float) -> float:
    """offset ÷ (2 × tolerance), capped at 1: just past tolerance = 0.5, twice tolerance = 1."""
    return float(min(1.0, max(0.0, offset_norm / (2.0 * tol_offset))))


def extent_scratch(length_design_px: float, canonical_size: float, policy: Policy) -> float:
    ref = policy.extent.scratch_ref_length * canonical_size
    return float(min(1.0, max(policy.extent.min_extent, length_design_px / ref)))


def extent_area(area_frac_of_piece: float, policy: Policy) -> float:
    return float(min(1.0, max(policy.extent.min_extent, area_frac_of_piece / policy.extent.anomaly_ref_area)))


def severity(dtype: str, role: str | None, zone_kind: str | None, extent: float, policy: Policy) -> float:
    base = policy.defects[dtype].base
    r = role_weight(policy, role if dtype in STONE_DEFECTS else None)
    s = base * r * zone_weight(policy, zone_kind) * extent
    return float(min(1.0, max(0.0, s)))


def level_of(sev: float, policy: Policy) -> str:
    if sev >= policy.levels.critical:
        return "critical"
    if sev >= policy.levels.major:
        return "major"
    return "minor"


def make_defect(defect_id: str, dtype: str, policy: Policy, *, role: str | None = None, zone_kind: str | None = None,
                slot_id: str | None = None, zone_id: str | None = None, extent: float = 1.0, confidence: float = 1.0,
                source_module: str = "slot_verification", bbox=None, uncertain: bool = False,
                evidence: str = "") -> Defect:
    """Build a Defect with its severity and level filled in from the policy."""
    sev = severity(dtype, role, zone_kind, extent, policy)
    return Defect(defect_id=defect_id, type=dtype, slot_id=slot_id, zone_id=zone_id or zone_kind,
                  role=role if dtype in STONE_DEFECTS else None, bbox=bbox, extent=float(extent), severity=sev,
                  level=level_of(sev, policy), confidence=float(min(1.0, max(0.0, confidence))),
                  source_module=source_module, reworkable=policy.defects[dtype].reworkable, uncertain=uncertain,
                  evidence=evidence)


def quality_score(defects: list[Defect]) -> float:
    q = 1.0
    for d in defects:
        q *= 1.0 - d.severity
    return float(round(100.0 * q, 2))


def apply_non_reworkable(defects: list[Defect], policy: Policy) -> list[str]:
    """Mark combinations listed in ``non_reworkable_if`` as non-reworkable; return the rule texts that fired."""
    fired = []
    by_slot: dict[str | None, list[Defect]] = defaultdict(list)
    for d in defects:
        by_slot[d.slot_id].append(d)
    for rule in policy.non_reworkable_if:
        groups = by_slot.items() if rule.same_slot else [(None, defects)]
        for slot_id, group in groups:
            if rule.same_slot and slot_id is None:
                continue
            types = {d.type for d in group}
            if not set(rule.all_of) <= types:
                continue
            if rule.role is not None and not any(d.role == rule.role for d in group if d.type in rule.all_of):
                continue
            for d in group:
                if d.type in rule.all_of:
                    d.reworkable = False
            fired.append(f"non-reworkable: {' + '.join(rule.all_of)}"
                         + (f" on {rule.role} slot {slot_id}" if rule.same_slot else ""))
    return fired
