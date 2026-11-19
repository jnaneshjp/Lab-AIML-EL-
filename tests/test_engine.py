"""Phase 7: inspection-engine edge cases, matching, calibration, policy overrides, determinism, batch runs."""

from __future__ import annotations

import json

import cv2
import numpy as np
import pytest

from jewelinspect.inspect.pipeline import ClassicalDetector, Inspector
from jewelinspect.synth.camera import CameraParams
from jewelinspect.synth.cases import make_case


@pytest.fixture(scope="module")
def halo() -> Inspector:
    return Inspector.for_design("HALO-01", detector=ClassicalDetector())


class NoDetections:
    name, version = "none", "0"

    def detect(self, img, spec, piece):
        return []


def test_all_stones_missing_is_never_pass(halo):
    img, gt = make_case("all_missing")
    res = halo.inspect(img)
    assert gt["gt_decision"] in ("REWORK", "REJECT")
    assert res.decision != "PASS"
    assert res.found_count <= 2


def test_no_detections_is_never_pass():
    insp = Inspector.for_design("HALO-01", detector=NoDetections())
    img, _ = make_case("pass")
    res = insp.inspect(img)
    assert res.decision != "PASS"
    assert res.found_count == 0


def test_wrong_design_selected_goes_to_review():
    img, _ = make_case("pass", "HALO-01")
    res = Inspector.for_design("TENN-01", detector=ClassicalDetector()).inspect(img)
    assert res.decision == "REVIEW", res.decision_reasons


def test_symmetric_design_rotated_clean_piece_is_not_rejected(halo):
    cam = CameraParams(rotation_deg=20.0, scale=1.0, tilt_deg=5.0, tilt_axis_deg=10.0, jpeg_quality=92)
    img, _ = make_case("pass", camera=cam)
    res = halo.inspect(img)
    assert res.decision in ("PASS", "REVIEW"), res.decision_reasons


def test_piece_partly_out_of_frame_goes_to_review(halo):
    cam = CameraParams(rotation_deg=0.0, scale=1.0, tx_frac=0.42, tilt_deg=0.0, jpeg_quality=92)
    img, _ = make_case("pass", camera=cam)
    res = halo.inspect(img)
    assert "out_of_frame" in res.quality_flags
    assert res.decision == "REVIEW"


def test_two_pieces_in_frame_goes_to_review(halo):
    a, _ = make_case("pass")
    b, _ = make_case("pass", "TRIO-01")
    two = np.hstack([cv2.resize(a, (320, 640)), cv2.resize(b, (320, 640))])
    two = cv2.resize(two, (640, 640))
    res = halo.inspect(two)
    assert res.decision == "REVIEW"
    assert "multiple_pieces" in res.quality_flags or res.uncertainty.triggers


def test_hungarian_matching_gates_far_and_implausible_detections():
    from jewelinspect.preprocess.register import match_slots

    H = np.eye(3)
    slots = np.array([[100.0, 100.0], [200.0, 100.0]])
    d = np.array([20.0, 20.0])
    dets = np.array([[102.0, 101.0], [400.0, 400.0], [200.0, 100.0]])
    det_d = np.array([20.0, 20.0, 3.0])  # third detection is far too small for the slot
    si, di, cost = match_slots(H, slots, d, dets, gate=0.6, det_d=det_d)
    pairs = dict(zip(si.tolist(), di.tolist()))
    assert pairs == {0: 0}
    assert cost[0] < 0.2


def test_policy_overrides_and_comment_preserving_calibration_write(tmp_path):
    from jewelinspect.config import get_paths
    from jewelinspect.policy import apply_overrides, load_policy, write_calibrated

    src = get_paths().configs / "policy.yaml"
    dst = tmp_path / "policy.yaml"
    dst.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    pol = write_calibrated({"overrides": {"uncertainty.geometry_band": 0.31}, "status": "test"}, "synthetic", "val", dst)
    text = dst.read_text(encoding="utf-8")
    assert "# Severity = clip" in text  # documented assumptions survive
    assert pol.uncertainty.geometry_band == pytest.approx(0.31)
    assert load_policy(dst).uncertainty.geometry_band == pytest.approx(0.31)
    assert load_policy(dst, apply_calibration=False).uncertainty.geometry_band != pytest.approx(0.31)
    assert apply_overrides({"a": {"b": 1}}, {"a.b": 2, "c.d": 3}) == {"a": {"b": 2}, "c": {"d": 3}}


def test_reinspect_with_other_policy_reuses_front_half(halo):
    from jewelinspect.policy import load_policy

    img, _ = make_case("misaligned")
    res, art = halo.inspect_full(img)
    strict = load_policy().model_copy(deep=True)
    strict.decision.pass_min_quality = 100.0
    res2 = halo.reinspect(art, strict)
    assert res2.found_count == res.found_count and len(res2.slots) == len(res.slots)
    assert res2.registration.method == res.registration.method


def test_calibrate_never_uses_test(tmp_path):
    from jewelinspect.inspect.calibrate import calibrate

    with pytest.raises(ValueError):
        calibrate(tmp_path, split="test")


def test_calibrate_grid_on_tiny_val(tiny_dataset, monkeypatch, tmp_path):
    from jewelinspect import config
    from jewelinspect.inspect.calibrate import calibrate

    monkeypatch.setattr(config.Paths, "results", property(lambda self: tmp_path))
    grid = {"uncertainty.geometry_band": [0.1, 0.3], "uncertainty.stage2_margin_min": [0.2]}
    s = calibrate(tiny_dataset, "val", workers=1, limit=3, grid=grid, write=False)
    assert len(s["grid"]) == 2 and s["chosen"]["overrides"]
    assert (tmp_path / "calibration_val.json").exists()


def test_results_are_deterministic(halo):
    img, _ = make_case("missing_accent")
    a, b = halo.inspect(img), halo.inspect(img)
    keep = lambda r: json.loads(r.model_dump_json(exclude={"inspection_id", "timestamp", "latency_ms"}))  # noqa: E731
    assert keep(a) == keep(b)


def test_batch_run_over_a_split(tiny_dataset, monkeypatch, tmp_path):
    from jewelinspect import config
    from jewelinspect.inspect.batch import run_variant

    monkeypatch.setattr(config.Paths, "results", property(lambda self: tmp_path))
    df = run_variant(tiny_dataset, ["test"], "classical_detector", workers=1, limit=3)
    assert len(df) == 3 and set(df["data_source"]) == {"synthetic"}
    assert {"decision", "gt_decision", "slots", "defects", "latency_ms", "reg_err_frac"} <= set(df.columns)
    assert (tmp_path / "runs").exists()


def test_design_agnostic_baseline_row(tiny_dataset, monkeypatch, tmp_path):
    from jewelinspect import config
    from jewelinspect.inspect.batch import run_variant

    monkeypatch.setattr(config.Paths, "results", property(lambda self: tmp_path))
    df = run_variant(tiny_dataset, ["test"], "agnostic", workers=1, limit=2)
    assert set(df["decision"]) <= {"PASS", "REWORK"}  # no REVIEW/REJECT: no registration, no role-aware severity
    assert (df["found_count"] >= 0).all()
