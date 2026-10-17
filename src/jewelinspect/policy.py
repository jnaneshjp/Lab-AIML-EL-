"""Load, validate and update ``configs/policy.yaml``.

Why a separate module: the policy is read by the severity/decision engine, the calibration
command, the generator (ground-truth decisions) and the GUI Settings page. All of them must see
the same validated object, and only ``calibrate`` (or a validated GUI edit) may write it.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

from jewelinspect.config import get_paths, load_yaml, save_yaml
from jewelinspect.schemas import Policy


def policy_path() -> Path:
    return get_paths().configs / "policy.yaml"


def load_policy(path: Path | str | None = None) -> Policy:
    """Read and validate the policy; raises ``pydantic.ValidationError`` on a bad file."""
    return Policy.model_validate(load_yaml(path or policy_path()))


def policy_dict(policy: Policy) -> dict[str, Any]:
    return policy.model_dump(mode="json")


def save_policy(policy: Policy, path: Path | str | None = None) -> None:
    """Write a validated policy back to YAML (keeps the documented key order)."""
    save_yaml(policy_dict(policy), path or policy_path())


def write_calibrated(values: dict[str, Any], data_source: str, split: str,
                     path: Path | str | None = None) -> Policy:
    """Store calibrated thresholds in the ``calibrated:`` block with date and data source.

    Why: the spec requires calibrated values to be traceable — when, on what data, which split.
    """
    target = Path(path or policy_path())
    raw = load_yaml(target)
    block = dict(values)
    block["date"] = date.today().isoformat()
    block["data_source"] = data_source
    block["split"] = split
    raw["calibrated"] = block
    policy = Policy.model_validate(raw)  # validate before writing
    save_yaml(raw, target)
    return policy
