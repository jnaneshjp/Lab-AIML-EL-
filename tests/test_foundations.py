"""Phase 0: CLI, config, schemas and policy load and validate."""

from __future__ import annotations

import copy

import pytest
from pydantic import ValidationError
from typer.testing import CliRunner

from jewelinspect.cli import app
from jewelinspect.config import config_hash, deep_merge, load_config, load_yaml, resolve_mode
from jewelinspect.policy import load_policy, policy_path
from jewelinspect.schemas import DesignSpec, Policy, Slot, Zone

runner = CliRunner()


def test_cli_help_lists_command_groups() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    for name in ("synth", "data", "train", "inspect", "calibrate", "evaluate", "demo", "tools", "notebooks",
                 "audit"):
        assert name in result.output


def test_default_config_loads() -> None:
    cfg = load_config("default")
    assert isinstance(cfg["seed"], int)
    assert "preprocess" in cfg


def test_resolve_mode() -> None:
    assert resolve_mode() == "quick"
    assert resolve_mode(standard=True) == "standard"
    with pytest.raises(ValueError):
        resolve_mode(quick=True, full=True)


def test_config_hash_is_order_independent() -> None:
    a = {"x": 1, "y": {"b": 2, "a": 3}}
    b = {"y": {"a": 3, "b": 2}, "x": 1}
    assert config_hash(a) == config_hash(b)
    assert config_hash(a) != config_hash({"x": 2})


def test_deep_merge_does_not_mutate() -> None:
    base = {"a": {"b": 1, "c": 2}}
    out = deep_merge(base, {"a": {"c": 5}})
    assert out == {"a": {"b": 1, "c": 5}}
    assert base == {"a": {"b": 1, "c": 2}}


def test_policy_loads_and_matches_spec_initial_values() -> None:
    pol = load_policy()
    assert pol.role_weight == {"centre": 1.0, "side": 0.75, "accent": 0.55}
    assert pol.defects["missing_stone"].base == 0.9
    assert pol.decision.max_critical_before_reject == 3
    assert pol.decision.pass_min_quality == 80
    assert pol.levels.major == 0.3 and pol.levels.critical == 0.7


def test_policy_rejects_bad_levels() -> None:
    raw = load_yaml(policy_path())
    bad = copy.deepcopy(raw)
    bad["levels"] = {"major": 0.8, "critical": 0.5}
    with pytest.raises(ValidationError):
        Policy.model_validate(bad)


def _slot(**kw) -> Slot:
    base = dict(slot_id="C1", role="centre", x=512, y=512, diameter=140, tol_offset=0.15, tol_size=0.15,
                zone_id="Z_centre")
    base.update(kw)
    return Slot(**base)


def test_slot_validation() -> None:
    assert _slot().colour == "#F2F4F8"
    with pytest.raises(ValidationError):
        _slot(role="huge")
    with pytest.raises(ValidationError):
        _slot(tol_offset=0)
    with pytest.raises(ValidationError):
        _slot(colour="red")


def test_design_spec_roundtrip() -> None:
    spec = DesignSpec(design_id="T-01", name="test", family="test", slots=[_slot()],
                      zones=[Zone(zone_id="Z_centre", kind="centre_setting", label_value=1)])
    again = DesignSpec.model_validate_json(spec.model_dump_json())
    assert again == spec
    assert again.expected_count == 1
