"""Corrective actions: turn each defect into a concrete instruction for the bench worker.

Templates live in ``configs/actions.yaml`` (one per defect type and role) so the workshop can reword
them without touching code.
"""

from __future__ import annotations

from functools import lru_cache

from jewelinspect.config import get_paths, load_yaml
from jewelinspect.schemas import Defect


@lru_cache(maxsize=1)
def _templates() -> dict:
    return load_yaml(get_paths().configs / "actions.yaml")


def action_for(defect: Defect) -> str:
    t = _templates().get(defect.type, {})
    tpl = t.get(defect.role or "", t.get("default", "Inspect {slot}."))
    return tpl.format(slot=defect.slot_id or "-", role=defect.role or "", zone=defect.zone_id or "metal")


def actions_for(defects: list[Defect], decision: str, review_reasons: list[str]) -> list[str]:
    out: list[str] = []
    if decision == "REVIEW":
        detail = "; ".join(r.removeprefix("REVIEW: ") for r in review_reasons[:3]) or "uncertain result"
        out.append(_templates()["review"].format(detail=detail))
    nonrework = [d for d in defects if not d.reworkable]
    if nonrework:
        detail = ", ".join(sorted({f"{d.type} at {d.slot_id}" for d in nonrework}))
        out.append(_templates()["non_reworkable"].format(detail=detail))
    for d in sorted(defects, key=lambda d: -d.severity):
        a = action_for(d)
        if d.uncertain:
            a = "(if confirmed) " + a
        if a not in out:
            out.append(a)
    return out
