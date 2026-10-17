"""Leakage control (spec §4c): no piece in two split groups; hold-outs never reach train or val.

Checked three ways: on the full *plans* of the quick and standard datasets (every piece the
generator would ever create in those modes), on a generated tiny dataset, and on the generated
quick dataset in data/ when it exists.
"""

from __future__ import annotations

from collections import defaultdict

import pytest

from jewelinspect.config import get_paths, load_config
from jewelinspect.data.splits import HELD_OUT_DESIGNS, HELD_OUT_LIGHTING, leakage_report
from jewelinspect.designs.families import all_families
from jewelinspect.synth.generator import plan_jobs, spec_from_family
from jewelinspect.synth.outputs import read_manifest


def _rows_from_plan(mode: str) -> list[dict]:
    cfg = load_config("synth", mode)
    specs = {f.design_id: spec_from_family(f) for f in all_families()}
    jobs = plan_jobs(cfg, specs, int(cfg["seed"]))
    return [{"image_id": j.image_id, "split": j.split, "piece_id": j.piece.piece_id, "design": j.design_id,
             "lighting": j.lighting} for j in jobs]


def _assert_no_leakage(rows: list[dict]) -> None:
    report = leakage_report(rows)
    assert all(not v for v in report.values()), report
    by_split = defaultdict(set)
    for r in rows:
        by_split[r["split"]].add(r["piece_id"])
        if r["split"] in ("train", "val"):
            assert r["design"] not in HELD_OUT_DESIGNS
            assert r["lighting"] not in HELD_OUT_LIGHTING
        if r["lighting"] in HELD_OUT_LIGHTING:
            assert r["split"] == "test_unseen_lighting"
        if r["design"] in HELD_OUT_DESIGNS:
            assert r["split"] == "test_unseen_design"
    assert by_split["train"].isdisjoint(by_split["val"])
    assert by_split["train"].isdisjoint(by_split["test"])
    assert by_split["val"].isdisjoint(by_split["test"])
    assert by_split["test_unseen_lighting"] <= by_split["test"]
    assert by_split.get("test_corrupt", set()) <= by_split["test"]


@pytest.mark.parametrize("mode", ["quick", "standard"])
def test_generator_plan_has_no_leakage(mode: str) -> None:
    rows = _rows_from_plan(mode)
    assert len({r["split"] for r in rows}) == 5  # corrupt is derived after rendering
    _assert_no_leakage(rows)


def test_tiny_dataset_has_no_leakage(tiny_dataset) -> None:
    _assert_no_leakage(read_manifest(tiny_dataset))


def test_generated_quick_dataset_has_no_leakage() -> None:
    ds = get_paths().synth / "quick"
    if not (ds / "manifest.csv").exists():
        pytest.skip("data/synth/quick not generated")
    _assert_no_leakage(read_manifest(ds))


def test_leakage_audit_detects_violations() -> None:
    rows = [{"image_id": "a", "split": "train", "piece_id": "P1", "design": "SOL-01", "lighting": "L1"},
            {"image_id": "b", "split": "test", "piece_id": "P1", "design": "SOL-01", "lighting": "L2"},
            {"image_id": "c", "split": "val", "piece_id": "P2", "design": "PAVE-01", "lighting": "L1"},
            {"image_id": "d", "split": "train", "piece_id": "P3", "design": "SOL-01", "lighting": "L3"}]
    rep = leakage_report(rows)
    assert rep["no_piece_in_two_split_groups"]
    assert rep["held_out_designs_not_in_train_val"]
    assert rep["held_out_lighting_not_in_train_val"]
