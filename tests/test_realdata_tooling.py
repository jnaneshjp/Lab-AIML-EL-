"""Phase 3: real-data tooling — tray, capture, Label Studio config, importers, pre-labelling, agreement."""

from __future__ import annotations

import csv
import xml.etree.ElementTree as ET
from pathlib import Path

import cv2
import numpy as np
import pytest
from typer.testing import CliRunner

from jewelinspect.cli import app
from jewelinspect.data.agreement import box_f1, status_kappa
from jewelinspect.data.capture import capture_name, live_checks, parse_capture_name, save_capture
from jewelinspect.data.importers import (
    LS_RECT,
    LS_SLOT,
    LS_STATUS,
    BoxAnn,
    ImageAnn,
    read_coco,
    read_labelstudio,
    read_yolo,
    write_coco,
    write_labelstudio,
    write_yolo,
)
from jewelinspect.data.prelabel import model_prelabel, spec_prelabel, statuses_from_log
from jewelinspect.data.tray import tray_raster
from jewelinspect.designs.spec_io import load_spec
from jewelinspect.inspect.pipeline import ClassicalDetector
from jewelinspect.preprocess.aruco import SYNTH_FRAME_MM, tray_info
from jewelinspect.preprocess.register import apply_h
from jewelinspect.synth.camera import CameraParams
from jewelinspect.synth.cases import make_case

ROOT = Path(__file__).resolve().parents[1]


def test_printed_tray_markers_detected() -> None:
    page = tray_raster(dpi=150)
    info = tray_info(cv2.cvtColor(page, cv2.COLOR_GRAY2BGR))
    assert info.found_ids == [0, 1, 2, 3]
    assert abs(info.mm_per_px - 25.4 / 150) / (25.4 / 150) < 0.02
    assert abs(info.rotation_deg) < 1.0


def test_tray_markers_detected_in_synthetic_render() -> None:
    cam = CameraParams(rotation_deg=10.0, scale=0.85, tilt_deg=12.0, tilt_axis_deg=40.0, jpeg_quality=90)
    img, gt = make_case("pass", "HALO-01", background="tray", camera=cam)
    info = tray_info(img, frame_mm=SYNTH_FRAME_MM)
    assert len(info.found_ids) >= 3 and info.ok
    assert abs(info.rotation_deg - 10.0) < 3.0
    # The synthetic tray frame IS the design frame: its inverse homography must land on the true slots.
    H_design_to_img = np.linalg.inv(info.H_image_to_frame)
    pred = apply_h(H_design_to_img, np.array([(s.x, s.y) for s in load_spec("HALO-01").slots]))
    true = np.array([s["expected_xy"] for s in gt["slots"]])
    assert np.median(np.linalg.norm(pred - true, axis=1)) < 2.0


def test_capture_naming_and_metadata(tmp_path) -> None:
    assert capture_name("03", "2", "L1", "V2", 1) == "P03_S2_L1_V2_R1.jpg"
    assert parse_capture_name("P03_S2_L1_V2_R1.jpg") == {"piece": "03", "state": "2", "light": "1", "view": "2", "rep": "1"}
    assert parse_capture_name("random.jpg") is None
    img = cv2.cvtColor(tray_raster(dpi=72), cv2.COLOR_GRAY2BGR)
    ok, data = cv2.imencode(".jpg", img)
    p1, row1 = save_capture(data.tobytes(), tmp_path, "03", "2", "L1", "V2", operator="JJP")
    p2, _ = save_capture(data.tobytes(), tmp_path, "03", "2", "L1", "V2")
    assert p1.name == "P03_S2_L1_V2_R1.jpg" and p2.name == "P03_S2_L1_V2_R2.jpg"
    rows = list(csv.DictReader(open(tmp_path / "capture_metadata.csv", encoding="utf-8")))
    assert len(rows) == 2 and rows[0]["piece_id"] == "P03" and rows[0]["aruco_ids"] == "0 1 2 3"
    assert len(rows[0]["sha256"]) == 64
    with pytest.raises(ValueError):
        save_capture(b"garbage", tmp_path, "03", "2", "L1", "V2")


def test_live_checks_flag_blur() -> None:
    cam = CameraParams(scale=0.85, jpeg_quality=92)
    img, _ = make_case("pass", "HALO-01", background="tray", camera=cam)
    chk = live_checks(img, frame_mm=SYNTH_FRAME_MM)
    assert chk["ok"], chk["problems"]
    white_page = cv2.cvtColor(tray_raster(dpi=72), cv2.COLOR_GRAY2BGR)
    assert any("over-exposed" in p for p in live_checks(white_page)["problems"])  # pure white paper clips
    blurred = cv2.GaussianBlur(img, (0, 0), 6)
    assert any("blurry" in p for p in live_checks(blurred)["problems"])


def test_capture_app_smoke() -> None:
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(ROOT / "tools" / "capture_app.py"), default_timeout=60)
    at.run()
    assert not at.exception


def test_labelstudio_config_matches_importer() -> None:
    tree = ET.parse(ROOT / "tools" / "labelstudio_config.xml")
    labels = [e.get("value") for e in tree.iter("Label")]
    assert labels == ["stone", "empty_setting", "prong_defect", "scratch"]
    names = {e.get("name") for e in tree.iter() if e.get("name")}
    assert {LS_RECT, LS_STATUS, LS_SLOT} <= names
    statuses = {e.get("value") for e in tree.find(".//Choices[@name='slot_status']")}
    assert statuses == {"ok", "missing", "misaligned", "tilted", "wrong_stone", "prong_defect", "unverified"}


def _sample() -> list[ImageAnn]:
    return [ImageAnn("a.jpg", 640, 480, [BoxAnn("stone", (10.0, 20.0, 40.0, 50.0), "H01", "ok"),
                                          BoxAnn("empty_setting", (100.0, 100.0, 130.0, 131.0), "H02", "missing"),
                                          BoxAnn("scratch", (200.5, 210.0, 260.0, 230.0))], "REWORK"),
            ImageAnn("b.jpg", 640, 480, [])]


def _boxes(anns):
    return [[(b.cls, tuple(round(v, 1) for v in b.bbox)) for b in a.boxes] for a in anns]


def test_yolo_roundtrip(tmp_path) -> None:
    ann = _sample()[0]
    write_yolo(ann, tmp_path / "a.txt")
    back = read_yolo(tmp_path / "a.txt", "a.jpg", 640, 480)
    assert _boxes([back]) == _boxes([ann])


def test_coco_roundtrip(tmp_path) -> None:
    write_coco(_sample(), tmp_path / "c.json")
    back = read_coco(tmp_path / "c.json")
    assert _boxes(back) == _boxes(_sample())
    assert [(b.slot_id, b.status) for b in back[0].boxes] == [("H01", "ok"), ("H02", "missing"), (None, None)]


@pytest.mark.parametrize("pred", [False, True])
def test_labelstudio_roundtrip(tmp_path, pred) -> None:
    write_labelstudio(_sample(), tmp_path / "ls.json", as_predictions=pred)
    back = read_labelstudio(tmp_path / "ls.json")
    assert _boxes(back[:1]) == _boxes(_sample()[:1])
    assert [(b.slot_id, b.status) for b in back[0].boxes] == [("H01", "ok"), ("H02", "missing"), (None, None)]
    assert back[0].decision == "REWORK"


def test_spec_driven_prelabel_on_fixture() -> None:
    img, gt = make_case("missing_accent", "HALO-01")
    missing = next(s["slot_id"] for s in gt["slots"] if s["status"] == "missing")
    log = [{"piece_id": "P01", "state_id": "S1", "slot_id": missing, "defect_type": "missing_stone"}]
    st = statuses_from_log(log, "P01", "S1")
    ann, info = spec_prelabel(img, load_spec("HALO-01"), "P01_S1_L1_V1_R1.jpg", st, ClassicalDetector())
    assert info["registration_ok"] and len(ann.boxes) == 13
    by_slot = {b.slot_id: b for b in ann.boxes}
    assert by_slot[missing].cls == "empty_setting" and by_slot[missing].status == "missing"
    assert sum(b.status == "ok" for b in ann.boxes) == 12
    true = {s["slot_id"]: s["expected_xy"] for s in gt["slots"]}
    err = [np.hypot((b.bbox[0] + b.bbox[2]) / 2 - true[b.slot_id][0], (b.bbox[1] + b.bbox[3]) / 2 - true[b.slot_id][1])
           for b in ann.boxes]
    assert np.median(err) < 3.0


def test_model_assisted_prelabel_returns_boxes() -> None:
    img, _ = make_case("pass", "HALO-01")
    ann = model_prelabel(img, load_spec("HALO-01"), "x.jpg", ClassicalDetector())
    assert len(ann.boxes) >= 10 and all(b.score is not None for b in ann.boxes)


def test_agreement_metrics() -> None:
    a = _sample()
    assert box_f1(a, a)["f1"] == 1.0
    assert status_kappa(a, a)["kappa"] == 1.0
    b = _sample()
    b[0].boxes[0] = BoxAnn("stone", (300.0, 300.0, 330.0, 330.0), "H01", "missing")
    assert box_f1(a, b)["f1"] < 1.0
    assert status_kappa(a, b)["raw_agreement"] < 1.0


def test_tray_cli_writes_pdf(tmp_path) -> None:
    r = CliRunner().invoke(app, ["tools", "tray", "--out", str(tmp_path / "tray.pdf")])
    assert r.exit_code == 0, r.output
    assert (tmp_path / "tray.pdf").read_bytes()[:4] == b"%PDF"
