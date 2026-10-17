"""Phase 1: design families, spec validation, zones and import/export."""

from __future__ import annotations

import numpy as np
import pytest

from jewelinspect.designs.families import HELD_OUT_DESIGNS, SEEN_DESIGNS, all_families
from jewelinspect.designs.spec_io import (
    export_json,
    export_slots_csv,
    import_json,
    import_slots_csv,
    load_spec,
    save_spec,
    validate_spec,
)
from jewelinspect.designs.zones import ZONE_VALUES, metal_mask, zone_mask
from jewelinspect.synth.generator import spec_from_family

EXPECTED_COUNTS = {"SOL-01": 1, "TRIO-01": 3, "HALO-01": 13, "ETER-01": 15, "CLUS-01": 7, "NAVR-01": 9,
                   "MANGO-01": 17, "TENN-01": 10, "PAVE-01": 30, "MARQ-01": 15}


def test_ten_families_with_spec_counts() -> None:
    fams = all_families()
    assert [f.design_id for f in fams] == list(EXPECTED_COUNTS)
    for f in fams:
        assert len(f.slots) == EXPECTED_COUNTS[f.design_id], f.design_id
    assert set(HELD_OUT_DESIGNS) == {"PAVE-01", "MARQ-01"}
    assert len(SEEN_DESIGNS) == 8


@pytest.mark.parametrize("fam", all_families(), ids=lambda f: f.design_id)
def test_every_family_spec_is_valid(fam) -> None:
    spec = spec_from_family(fam)
    assert validate_spec(spec) == []


def test_stone_sizes_follow_spec_table() -> None:
    by_id = {f.design_id: f for f in all_families()}
    frac = lambda s: s.diameter / 1024  # noqa: E731
    sol = by_id["SOL-01"].slots[0]
    assert 0.10 <= frac(sol) <= 0.18
    assert all(0.04 <= frac(s) <= 0.08 for s in by_id["TRIO-01"].slots if s.role == "side")
    assert all(0.018 <= frac(s) <= 0.03 for s in by_id["HALO-01"].slots if s.role == "accent")
    assert all(0.012 <= frac(s) <= 0.018 for s in by_id["PAVE-01"].slots)
    assert by_id["MARQ-01"].slots[0].shape == "marquise"


def test_navratna_colours_unique() -> None:
    navr = next(f for f in all_families() if f.design_id == "NAVR-01")
    assert len({s.colour for s in navr.slots}) == 9


def test_validator_catches_errors() -> None:
    spec = spec_from_family(all_families()[2])  # HALO-01
    dup = spec.model_copy(update={"slots": spec.slots + [spec.slots[1]]})
    assert any("duplicate" in e for e in validate_spec(dup))
    moved = spec.slots[0].model_copy(update={"x": 2000.0})
    assert any("outside" in e for e in validate_spec(spec.model_copy(update={"slots": [moved] + spec.slots[1:]})))
    overlap = spec.slots[1].model_copy(update={"slot_id": "X99", "x": spec.slots[1].x + 2})
    assert any("overlap" in e for e in validate_spec(spec.model_copy(update={"slots": spec.slots + [overlap]})))
    assert any("symmetry" in e for e in validate_spec(spec.model_copy(update={"symmetry_order": 5})))


def test_zone_mask_has_all_zone_kinds() -> None:
    fam = all_families()[2]
    z = zone_mask(fam.slots, metal_mask(fam.metal_prims))
    assert set(np.unique(z)) >= {0, *ZONE_VALUES.values()}


def test_spec_json_and_csv_roundtrip(tmp_path) -> None:
    spec = spec_from_family(all_families()[1])
    assert import_json(export_json(spec)) == spec
    csv_spec = import_slots_csv(export_slots_csv(spec), spec.design_id, spec.name, symmetry_order=2)
    assert [s.model_dump() for s in csv_spec.slots] == [s.model_dump() for s in spec.slots]
    assert csv_spec.source == "cad-import"
    save_spec(spec, tmp_path)
    assert load_spec(spec.design_id, tmp_path) == spec
