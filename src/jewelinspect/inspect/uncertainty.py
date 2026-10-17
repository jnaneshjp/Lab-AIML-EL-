"""Global uncertainty triggers: situations where *no* finding can be trusted, so a human must look.

Per-slot doubts (borderline offset, ambiguous detector confidence, glare in a slot, stage-2 margin)
are attached to the slot verdicts and handled by decision-relevant uncertainty. The triggers here
are about the whole image:
- image-quality flags (blank, very blurry, over-exposed, out of frame, two pieces);
- registration failed or is unreliable (residual too high / too few inliers);
- many detections that fit no slot (wrong design selected?);
- a large share of slots that could not be explained.
"""

from __future__ import annotations

from jewelinspect.schemas import Policy, Registration, SlotVerdict


def global_triggers(policy: Policy, quality_flags: list[str], reg: Registration, verdicts: list[SlotVerdict],
                    n_extra: int, expected: int) -> tuple[list[str], list[str]]:
    """Return (triggers that force REVIEW, notes)."""
    u = policy.uncertainty
    triggers, notes = [], []
    for f in quality_flags:
        if f in u.quality_flag_triggers:
            triggers.append(f"image quality: {f}")
        else:
            notes.append(f"image quality note: {f}")
    if not reg.ok:
        triggers.append(f"registration unreliable ({reg.method}: residual {reg.residual_norm:.2f}, "
                        f"inliers {reg.inlier_ratio:.0%})")
    if reg.ambiguous:
        notes.append("symmetric design: slot identities may be rotated (positions are still checked)")
    if n_extra > u.max_extra_detections:
        triggers.append(f"{n_extra} stone detections match no slot (wrong design selected?)")
    n_unverified = sum(v.status == "unverified" for v in verdicts)
    if expected and (n_unverified + n_extra) / expected > u.count_mismatch_frac:
        triggers.append(f"large count mismatch: {n_unverified} unexplained slots + {n_extra} extra detections "
                        f"for {expected} expected stones")
    return triggers, notes
