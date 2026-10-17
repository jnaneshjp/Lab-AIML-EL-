"""Split rules and the leakage audit (spec §4c).

Rules we enforce:
- a piece belongs to exactly one *split group*: train, val, test or test_unseen_design;
  ``test_unseen_lighting`` and ``test_corrupt`` are derived from test pieces and belong to the test group;
- held-out designs (PAVE-01, MARQ-01) appear only in ``test_unseen_design``;
- held-out lighting (L3) appears only in ``test_unseen_lighting`` (never in train or val);
- for real data the same rules apply with *physical* piece ids.
"""

from __future__ import annotations

from collections import defaultdict

HELD_OUT_DESIGNS = ("PAVE-01", "MARQ-01")
HELD_OUT_LIGHTING = ("L3",)
SPLIT_GROUP = {"train": "train", "val": "val", "test": "test", "test_unseen_lighting": "test",
               "test_corrupt": "test", "test_unseen_design": "test_unseen_design"}
TRAINING_SPLITS = ("train", "val")


def leakage_report(rows: list[dict]) -> dict[str, list[str]]:
    """Check manifest rows (dicts with split, piece_id, design, lighting). Returns failures per rule."""
    groups_of_piece: dict[str, set[str]] = defaultdict(set)
    out = {"no_piece_in_two_split_groups": [], "held_out_designs_not_in_train_val": [],
           "held_out_lighting_not_in_train_val": [], "unknown_split": []}
    for r in rows:
        split = r["split"]
        if split not in SPLIT_GROUP:
            out["unknown_split"].append(f"{r.get('image_id')}: split {split}")
            continue
        groups_of_piece[r["piece_id"]].add(SPLIT_GROUP[split])
        if split in TRAINING_SPLITS and r["design"] in HELD_OUT_DESIGNS:
            out["held_out_designs_not_in_train_val"].append(f"{r.get('image_id')} ({r['design']}) in {split}")
        if split in TRAINING_SPLITS and r["lighting"] in HELD_OUT_LIGHTING:
            out["held_out_lighting_not_in_train_val"].append(f"{r.get('image_id')} ({r['lighting']}) in {split}")
        if split != "test_unseen_design" and r["design"] in HELD_OUT_DESIGNS:
            out["held_out_designs_not_in_train_val"].append(f"{r.get('image_id')} held-out design in {split}")
    for piece, groups in groups_of_piece.items():
        if len(groups) > 1:
            out["no_piece_in_two_split_groups"].append(f"{piece} in {sorted(groups)}")
    return out
