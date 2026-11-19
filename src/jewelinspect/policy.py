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


def apply_overrides(raw: dict[str, Any], overrides: dict[str, Any]) -> dict[str, Any]:
    """Apply dotted-key overrides such as ``{"uncertainty.geometry_band": 0.3}`` to a raw policy dict."""
    import copy

    out = copy.deepcopy(raw)
    for key, value in (overrides or {}).items():
        node = out
        parts = key.split(".")
        for k in parts[:-1]:
            node = node.setdefault(k, {})
        node[parts[-1]] = value
    return out


def load_policy(path: Path | str | None = None, apply_calibration: bool = True) -> Policy:
    """Read and validate the policy; raises ``pydantic.ValidationError`` on a bad file.

    The hand-written values are the documented *assumptions*; ``calibrated.overrides`` (written by
    ``calibrate``) replace some of them. ``apply_calibration=False`` returns the uncalibrated policy."""
    raw = load_yaml(path or policy_path())
    if apply_calibration:
        raw = apply_overrides(raw, (raw.get("calibrated") or {}).get("overrides", {}))
    return Policy.model_validate(raw)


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
    import yaml

    target = Path(path or policy_path())
    raw = load_yaml(target)
    block = dict(values)
    block["date"] = date.today().isoformat()
    block["data_source"] = data_source
    block["split"] = split
    raw["calibrated"] = block
    policy = Policy.model_validate(apply_overrides(raw, block.get("overrides", {})))  # validate before writing
    # Rewrite only the trailing `calibrated:` block so the documented assumptions (comments) survive.
    text = target.read_text(encoding="utf-8")
    idx = text.rfind("\ncalibrated:")
    head = text[: idx + 1] if idx >= 0 else text.rstrip("\n") + "\n"
    dumped = yaml.safe_dump({"calibrated": block}, sort_keys=False, allow_unicode=True, default_flow_style=None)
    target.write_text(head + dumped, encoding="utf-8")
    return policy
