"""Shared fixtures: tiny datasets generated on the fly from fixed seeds (fast, never touch data/)."""

from __future__ import annotations

from pathlib import Path

import pytest

TINY = {
    "image_size": 192,
    "golden_size": 160,
    "pieces_per_seen_design": 3,
    "pieces_per_heldout_design": 1,
    "corrupt_base_images": 1,
    "captures_per_piece": [3, 3],
    "unseen_lighting_captures": [1, 1],
    "designs": ["SOL-01", "HALO-01", "NAVR-01", "PAVE-01"],
}
TINY_SEED = 12345


@pytest.fixture(scope="session")
def tiny_dataset(tmp_path_factory) -> Path:
    from jewelinspect.synth.generator import generate

    root = tmp_path_factory.mktemp("tiny")
    return generate("quick", seed=TINY_SEED, out=root / "ds", designs_root=root / "designs", overrides=TINY)
