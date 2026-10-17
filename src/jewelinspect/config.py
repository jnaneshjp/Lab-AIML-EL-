"""Configuration, paths, seeds and config hashing.

Why this module exists: every number we report must be reproducible. Reproducibility needs three
things that live here: (1) one place that knows where the repo's folders are, (2) YAML configs
loaded the same way everywhere, and (3) a short *config hash* stored with every result so that a
number can always be traced back to the exact settings that produced it.
"""

from __future__ import annotations

import copy
import hashlib
import json
import logging
import os
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import yaml

log = logging.getLogger(__name__)

MODES = ("quick", "standard", "full")


def _find_root() -> Path:
    """Locate the repository root.

    Why: the package is installed in editable mode from ``src/``, so the root is two levels up.
    ``JEWELINSPECT_ROOT`` overrides it, which lets tests run against a temporary folder.
    """
    env = os.environ.get("JEWELINSPECT_ROOT")
    if env:
        return Path(env).resolve()
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "pyproject.toml").exists() and (parent / "configs").exists():
            return parent
    return Path.cwd().resolve()


@dataclass(frozen=True)
class Paths:
    """All repository folders, derived from one root so nothing is hard-coded twice."""

    root: Path

    @property
    def configs(self) -> Path:
        return self.root / "configs"

    @property
    def data(self) -> Path:
        return self.root / "data"

    @property
    def designs(self) -> Path:
        return self.data / "designs"

    @property
    def synth(self) -> Path:
        return self.data / "synth"

    @property
    def real(self) -> Path:
        return self.data / "real"

    @property
    def processed(self) -> Path:
        return self.data / "processed"

    @property
    def app_store(self) -> Path:
        return self.data / "app_store"

    @property
    def models(self) -> Path:
        return self.root / "models"

    @property
    def demo_models(self) -> Path:
        return self.models / "demo"

    @property
    def results(self) -> Path:
        return self.root / "results"

    @property
    def reports(self) -> Path:
        return self.root / "reports"

    @property
    def figures(self) -> Path:
        return self.reports / "figures"

    @property
    def paper(self) -> Path:
        return self.root / "paper"

    @property
    def docs(self) -> Path:
        return self.root / "docs"

    @property
    def logs(self) -> Path:
        return self.root / "logs"


def get_paths() -> Paths:
    """Return the repository paths (re-evaluated each call so tests can change the env var)."""
    return Paths(_find_root())


def load_yaml(path: Path | str) -> dict[str, Any]:
    """Load a YAML file into a dict (empty dict for an empty file)."""
    with open(path, encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    return data or {}


def save_yaml(data: dict[str, Any], path: Path | str) -> None:
    """Write a dict as YAML, keeping key order so diffs stay readable."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        yaml.safe_dump(data, fh, sort_keys=False, allow_unicode=True)


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Recursively merge ``override`` into a copy of ``base``.

    Why: each config has shared settings plus a per-mode block (quick/standard/full); the mode
    block only needs to list what differs.
    """
    out = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def load_config(name: str, mode: str | None = None) -> dict[str, Any]:
    """Load ``configs/<name>.yaml`` and apply its ``modes.<mode>`` block if a mode is given."""
    cfg = load_yaml(get_paths().configs / f"{name}.yaml")
    modes = cfg.pop("modes", {}) or {}
    if mode is not None:
        if mode not in MODES:
            raise ValueError(f"unknown mode {mode!r}; expected one of {MODES}")
        cfg = deep_merge(cfg, modes.get(mode, {}) or {})
        cfg["mode"] = mode
    return cfg


def resolve_mode(quick: bool = False, standard: bool = False, full: bool = False,
                 default: str = "quick") -> str:
    """Turn the three CLI flags into one mode string; at most one flag may be set."""
    chosen = [m for m, flag in zip(MODES, (quick, standard, full)) if flag]
    if len(chosen) > 1:
        raise ValueError(f"choose only one of --quick/--standard/--full, got {chosen}")
    return chosen[0] if chosen else default


def config_hash(*configs: Any) -> str:
    """A short, stable SHA-256 hash of one or more config objects.

    Why: stored with every result row and inspection so a number can be traced to its settings.
    ``sort_keys`` makes the hash independent of dict ordering.
    """
    blob = json.dumps(configs, sort_keys=True, default=str, ensure_ascii=True)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:12]


def file_sha256(path: Path | str, chunk: int = 1 << 20) -> str:
    """SHA-256 of a file's bytes (used in dataset manifests and determinism tests)."""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            block = fh.read(chunk)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


def set_seed(seed: int) -> None:
    """Seed Python, NumPy and (if installed) PyTorch so runs are repeatable."""
    random.seed(seed)
    np.random.seed(seed)  # noqa: NPY002 - third-party code still uses the legacy global RNG
    os.environ["PYTHONHASHSEED"] = str(seed)
    try:
        import torch

        torch.manual_seed(seed)
    except ImportError:  # torch is optional for the light-weight parts of the package
        pass
