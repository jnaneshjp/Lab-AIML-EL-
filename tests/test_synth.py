"""Phase 1: JewelSynth outputs, validity and determinism."""

from __future__ import annotations

import json

import cv2
import numpy as np

from jewelinspect.data.validate import summarise, validate_dataset
from jewelinspect.synth.generator import generate
from jewelinspect.synth.outputs import read_manifest
from tests.conftest import TINY, TINY_SEED

HASH_COLS = ("sha256", "label_sha256", "mask_sha256", "meta_sha256")


def test_tiny_dataset_has_all_outputs(tiny_dataset) -> None:
    for name in ("manifest.csv", "datacard.md", "dataset.yaml", "generation_stats.json", "coco/train.json"):
        assert (tiny_dataset / name).exists(), name
    for d in ("SOL-01", "PAVE-01"):
        assert (tiny_dataset / "designs" / d / "spec.json").exists()
        assert (tiny_dataset / "designs" / d / "golden_L1.jpg").exists()
    rows = read_manifest(tiny_dataset)
    assert {r["split"] for r in rows} >= {"train", "val", "test", "test_unseen_design", "test_unseen_lighting",
                                         "test_corrupt"}
    assert list((tiny_dataset / "contact_sheets").glob("*.jpg"))
    img = cv2.imread(str(tiny_dataset / rows[0]["path"]))
    assert img.shape == (TINY["image_size"], TINY["image_size"], 3)


def test_tiny_dataset_validates_100_percent(tiny_dataset) -> None:
    checked, failed = summarise(validate_dataset(tiny_dataset))
    assert checked > 0 and failed == 0


def test_labels_match_ground_truth_geometry(tiny_dataset) -> None:
    """Each stone box must be centred on the true (rendered) stone centre from the metadata."""
    rows = [r for r in read_manifest(tiny_dataset) if r["split"] == "train"][:6]
    for r in rows:
        meta = json.loads((tiny_dataset / r["meta_path"]).read_text(encoding="utf-8"))
        true = {s["slot_id"]: s for s in meta["slots"]}
        for lab in meta["labels"]:
            if lab["cls"] != "stone" or lab["visible_frac"] < 1:
                continue
            x1, y1, x2, y2 = lab["bbox"]
            s = true[lab["slot_id"]]
            err = np.hypot((x1 + x2) / 2 - s["true_xy"][0], (y1 + y2) / 2 - s["true_xy"][1])
            assert err < 0.25 * s["true_diameter_px"] + 1.0


def test_same_seed_gives_identical_hashes_with_any_worker_count(tiny_dataset, tmp_path) -> None:
    """Determinism: regenerate with the same seed (and 2 worker processes) → byte-identical files."""
    again = generate("quick", seed=TINY_SEED, out=tmp_path / "ds2", designs_root=tmp_path / "designs",
                     overrides=TINY, workers=2)
    a = {r["image_id"]: tuple(r[c] for c in HASH_COLS) for r in read_manifest(tiny_dataset)}
    b = {r["image_id"]: tuple(r[c] for c in HASH_COLS) for r in read_manifest(again)}
    assert a == b


def test_different_seed_changes_images(tmp_path) -> None:
    small = dict(TINY, designs=["SOL-01"], pieces_per_heldout_design=1)
    d1 = generate("quick", seed=1, out=tmp_path / "a", designs_root=tmp_path / "designs", overrides=small)
    d2 = generate("quick", seed=2, out=tmp_path / "b", designs_root=tmp_path / "designs", overrides=small)
    h1 = {r["sha256"] for r in read_manifest(d1)}
    h2 = {r["sha256"] for r in read_manifest(d2)}
    assert h1.isdisjoint(h2)


def test_gt_decision_follows_policy(tiny_dataset) -> None:
    for r in read_manifest(tiny_dataset):
        meta = json.loads((tiny_dataset / r["meta_path"]).read_text(encoding="utf-8"))
        if not meta["defects"]:
            assert meta["gt_decision"] == "PASS"
        if any(d["type"] == "missing_stone" and d["role"] == "centre" for d in meta["defects"]):
            assert meta["gt_decision"] in ("REWORK", "REJECT")
