"""Design-spec storage, validation, versioning and import/export (S1).

Layout on disk: ``data/designs/<design_id>/spec.json``, ``golden_L1.jpg`` and ``zones.png``.
The SQLite ``designs`` table mirrors these files (see ``store/db.py``).

Why validation matters: the spec is the inspection *reference* (Gap 3). A spec with two slots on
top of each other or a zero tolerance would make every inspection of that design wrong, so we
refuse to save it.
"""

from __future__ import annotations

import csv
import io
import json
import math
from pathlib import Path

import numpy as np

from jewelinspect.config import get_paths
from jewelinspect.designs.zones import default_zones
from jewelinspect.schemas import DesignSpec, Slot

MAX_OVERLAP = 0.15  # allowed overlap of two stones as a fraction of the smaller diameter
CSV_FIELDS = ["slot_id", "role", "shape", "x", "y", "diameter", "aspect", "angle", "colour", "colour_name",
              "prong_count", "tol_offset", "tol_size", "zone_id"]


def designs_dir(root: Path | None = None) -> Path:
    return Path(root) if root else get_paths().designs


def spec_path(design_id: str, root: Path | None = None) -> Path:
    return designs_dir(root) / design_id / "spec.json"


def save_spec(spec: DesignSpec, root: Path | None = None, validate: bool = True) -> Path:
    """Write ``spec.json`` (validating first unless told not to)."""
    if validate:
        errors = validate_spec(spec)
        if errors:
            raise ValueError(f"invalid spec {spec.design_id}: " + "; ".join(errors))
    path = spec_path(spec.design_id, root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(spec.model_dump_json(indent=2), encoding="utf-8")
    return path


def load_spec(design_id: str, root: Path | None = None) -> DesignSpec:
    path = spec_path(design_id, root)
    if not path.exists():
        raise FileNotFoundError(f"no spec for design {design_id!r} at {path}")
    return DesignSpec.model_validate_json(path.read_text(encoding="utf-8"))


def list_design_ids(root: Path | None = None) -> list[str]:
    d = designs_dir(root)
    if not d.exists():
        return []
    return sorted(p.parent.name for p in d.glob("*/spec.json"))


def load_all_specs(root: Path | None = None) -> dict[str, DesignSpec]:
    return {i: load_spec(i, root) for i in list_design_ids(root)}


def bump_version(spec: DesignSpec) -> DesignSpec:
    """Every edit creates a new version; inspections store the version they used."""
    return spec.model_copy(update={"version": spec.version + 1})


def _layout_maps_to_itself(slots: list[Slot], order: int) -> bool:
    """Does rotating the slot layout by 360°/order map every slot onto a slot of the same role/size?"""
    if order <= 1 or len(slots) < 2:
        return True
    pts = np.array([(s.x, s.y) for s in slots])
    c = pts.mean(axis=0)
    a = 2 * math.pi / order
    rot = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
    moved = (pts - c) @ rot.T + c
    for i, s in enumerate(slots):
        d = np.hypot(*(pts - moved[i]).T)
        j = int(np.argmin(d))
        t = slots[j]
        if d[j] > 0.15 * s.diameter or t.role != s.role or abs(t.diameter - s.diameter) > 0.1 * s.diameter:
            return False
    return True


def validate_spec(spec: DesignSpec) -> list[str]:
    """Return a list of human-readable problems (empty list = valid)."""
    errors: list[str] = []
    ids = [s.slot_id for s in spec.slots]
    if len(ids) != len(set(ids)):
        dup = sorted({i for i in ids if ids.count(i) > 1})
        errors.append(f"duplicate slot ids {dup}")
    if not spec.slots:
        errors.append("spec has no slots")
    if not spec.zones:
        errors.append("spec has no zones")
    zone_ids = {z.zone_id for z in spec.zones}
    size = spec.canonical_size
    for s in spec.slots:
        r = s.diameter / 2
        if s.x - r < 0 or s.y - r < 0 or s.x + r > size or s.y + r > size:
            errors.append(f"slot {s.slot_id} lies outside the {size}px frame")
        if s.zone_id not in zone_ids:
            errors.append(f"slot {s.slot_id} uses unknown zone {s.zone_id}")
        if s.tol_offset <= 0 or s.tol_size <= 0:
            errors.append(f"slot {s.slot_id} has a non-positive tolerance")
    for i in range(len(spec.slots)):
        for j in range(i + 1, len(spec.slots)):
            a, b = spec.slots[i], spec.slots[j]
            dist = math.hypot(a.x - b.x, a.y - b.y)
            # use the minor extent for elongated stones so neighbouring petals are not flagged
            ra = a.diameter * (a.aspect if a.shape in ("oval", "marquise", "pear") else 1.0) / 2
            rb = b.diameter * (b.aspect if b.shape in ("oval", "marquise", "pear") else 1.0) / 2
            overlap = ra + rb - dist
            if overlap > MAX_OVERLAP * 2 * min(ra, rb):
                errors.append(f"slots {a.slot_id} and {b.slot_id} overlap too much")
    if spec.symmetry_order > 1 and not _layout_maps_to_itself(spec.slots, spec.symmetry_order):
        errors.append(f"symmetry_order={spec.symmetry_order} is not consistent with the slot layout")
    roles = {s.role for s in spec.slots}
    if not roles <= {"centre", "side", "accent"}:
        errors.append(f"invalid roles {roles}")
    return errors


# ---------------------------------------------------------------------------------------------
# Import / export (docs/DESIGN_SPEC_FORMAT.md)
# ---------------------------------------------------------------------------------------------
def export_json(spec: DesignSpec) -> str:
    return spec.model_dump_json(indent=2)


def import_json(text: str) -> DesignSpec:
    data = json.loads(text)
    data.setdefault("zones", [z.model_dump() for z in default_zones()])
    return DesignSpec.model_validate(data)


def export_slots_csv(spec: DesignSpec) -> str:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=CSV_FIELDS)
    writer.writeheader()
    for s in spec.slots:
        writer.writerow({k: getattr(s, k) for k in CSV_FIELDS})
    return buf.getvalue()


def import_slots_csv(text: str, design_id: str, name: str, family: str = "imported", category: str = "ring",
                     canonical_size: int = 1024, symmetry_order: int = 1, metal: str = "yellow_gold",
                     mm_per_px: float | None = None) -> DesignSpec:
    """Build a spec from a CAD-exported slot table (one row per slot)."""
    rows = list(csv.DictReader(io.StringIO(text)))
    slots = []
    for row in rows:
        clean = {k: v for k, v in row.items() if k in CSV_FIELDS and v not in (None, "")}
        for key in ("x", "y", "diameter", "aspect", "angle", "tol_offset", "tol_size"):
            if key in clean:
                clean[key] = float(clean[key])
        if "prong_count" in clean:
            clean["prong_count"] = int(float(clean["prong_count"]))
        clean.setdefault("zone_id", "Z_CS" if clean.get("role") == "centre" else "Z_SET")
        slots.append(Slot(**clean))
    return DesignSpec(design_id=design_id, name=name, family=family, category=category, source="cad-import",
                      canonical_size=canonical_size, symmetry_order=symmetry_order, metal=metal,
                      mm_per_px=mm_per_px, slots=slots, zones=default_zones())
