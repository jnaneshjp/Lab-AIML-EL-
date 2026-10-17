"""Phase 2 walking skeleton: end-to-end inspection on the 5 required synthetic cases (+ bad input)."""

from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np
import pytest
from typer.testing import CliRunner

from jewelinspect.cli import app
from jewelinspect.inspect.pipeline import ClassicalDetector, Inspector
from jewelinspect.synth.cases import make_case

APP = Path(__file__).resolve().parents[1] / "app"


@pytest.fixture(scope="module")
def halo() -> Inspector:
    return Inspector.for_design("HALO-01", detector=ClassicalDetector())


def _status(res, slot_id: str) -> str:
    return next(v.status for v in res.slots if v.slot_id == slot_id)


def test_pass_case(halo) -> None:
    img, gt = make_case("pass")
    res = halo.inspect(img)
    assert gt["gt_decision"] == "PASS"
    assert res.decision == "PASS", res.decision_reasons
    assert res.found_count == res.expected_count == 13
    assert res.registration.ok


def test_missing_accent_case(halo) -> None:
    img, gt = make_case("missing_accent")
    missing = next(s["slot_id"] for s in gt["slots"] if s["status"] == "missing")
    res = halo.inspect(img)
    assert _status(res, missing) == "missing"
    assert res.decision == "REWORK"
    assert any(d.type == "missing_stone" and d.slot_id == missing and d.level == "major" for d in res.defects)
    assert any(missing in a for a in res.actions)


def test_misaligned_case(halo) -> None:
    img, _ = make_case("misaligned")
    res = halo.inspect(img)
    assert _status(res, "C01") == "misaligned"
    assert res.decision in ("REWORK", "REVIEW")
    assert res.decision != "PASS"


def test_missing_centre_case(halo) -> None:
    img, _ = make_case("missing_centre")
    res = halo.inspect(img)
    assert _status(res, "C01") == "missing"
    assert any(d.slot_id == "C01" and d.level == "critical" for d in res.defects)
    assert res.decision in ("REWORK", "REJECT")


def test_glare_case_is_not_a_false_reject(halo) -> None:
    img, gt = make_case("glare")
    assert gt["gt_decision"] == "PASS"
    res = halo.inspect(img)
    assert res.decision in ("PASS", "REVIEW"), res.decision_reasons


def test_result_contract(halo) -> None:
    img, _ = make_case("pass")
    res = halo.inspect(img)
    for stage in ("quality+segment", "detect", "register", "verify", "decide", "total"):
        assert stage in res.latency_ms
    assert res.config_hash and res.model_versions["detector"].startswith("classical")
    assert res.data_source == "synthetic"


def test_corrupt_file_never_crashes(halo, tmp_path) -> None:
    bad = tmp_path / "broken.jpg"
    bad.write_bytes(b"not an image at all")
    res = halo.inspect(bad)
    assert res.decision == "REVIEW" and res.error


def test_blank_image_goes_to_review(halo) -> None:
    res = halo.inspect(np.full((640, 640, 3), 128, np.uint8))
    assert res.decision == "REVIEW"
    assert "blank" in res.quality_flags


def test_inspect_cli_writes_json_and_overlay(tmp_path) -> None:
    img, _ = make_case("missing_accent")
    p = tmp_path / "case.jpg"
    cv2.imwrite(str(p), img)
    out = tmp_path / "out"
    r = CliRunner().invoke(app, ["inspect", "--design", "HALO-01", "--image", str(p), "--out", str(out),
                                 "--detector", "classical"])
    assert r.exit_code == 0, r.output
    data = json.loads((out / "inspection.json").read_text(encoding="utf-8"))
    assert data["decision"] == "REWORK"
    assert (out / "overlay.png").exists()


def test_inspect_page_smoke() -> None:
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(APP / "pages" / "1_Inspect.py"), default_timeout=120)
    at.run()
    assert not at.exception
    at.button[0].click().run()
    assert not at.exception
    assert any("PASS" in m.value or "REVIEW" in m.value for m in at.markdown)


def test_home_page_smoke() -> None:
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(APP / "Home.py"), default_timeout=60)
    at.run()
    assert not at.exception
