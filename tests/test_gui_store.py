"""Phase 9: database, PDFs, SPC drift detection, golden-image registration and AppTest smoke tests of every page."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

APP = Path(__file__).resolve().parents[1] / "app"
PAGES = ["Home.py"] + sorted(p.name for p in (APP / "pages").glob("*.py"))


@pytest.fixture(scope="module")
def tmp_store(tmp_path_factory):
    """A temporary app store with two real inspections (PASS-like case and a REVIEW request)."""
    from jewelinspect.config import Paths
    from jewelinspect.inspect.pipeline import ClassicalDetector, Inspector
    from jewelinspect.store import db
    from jewelinspect.synth.cases import make_case
    from jewelinspect.viz.overlays import draw_overlay

    root = tmp_path_factory.mktemp("store")
    mp = pytest.MonkeyPatch()
    mp.setattr(db, "get_paths", lambda: Paths(root))
    insp = Inspector.for_design("HALO-01", detector=ClassicalDetector())
    ids = []
    for k, case in enumerate(("pass", "missing_accent")):
        img, _ = make_case(case)
        res, art = insp.inspect_full(img, data_source="simulated-demo", piece_id=f"T-{k}", batch_id="T-BATCH")
        ids.append(db.save_inspection(res, image=img, overlay=draw_overlay(img, res)))
    db.create_batch("T-BATCH", "test batch", "HALO-01", "simulated-demo")
    db.request_review(ids[1], "test", "simulated-demo")
    yield {"root": root, "ids": ids, "db": db}
    mp.undo()


def test_store_roundtrip_and_kpis(tmp_store):
    db = tmp_store["db"]
    df = db.inspections()
    assert len(df) == 2 and set(df["data_source"]) == {"simulated-demo"}
    res = db.get_result(tmp_store["ids"][0])
    assert res is not None and res.inspection_id == tmp_store["ids"][0]
    assert db.kpis()["inspections"] == 2
    assert tmp_store["ids"][1] in set(db.pending_reviews()["inspection_id"])


def test_reinspection_compare():
    from jewelinspect.inspect.pipeline import ClassicalDetector, Inspector
    from jewelinspect.store.db import compare
    from jewelinspect.synth.cases import make_case

    insp = Inspector.for_design("HALO-01", detector=ClassicalDetector())
    before = insp.inspect(make_case("missing_centre")[0])
    after = insp.inspect(make_case("pass")[0])
    c = compare(before, after)
    assert set(c) >= {"resolved", "remaining", "new"}
    assert len(c["resolved"]) >= 1  # the missing centre stone is fixed in the "after" photo


def test_piece_and_batch_pdfs_open(tmp_store, tmp_path):
    from jewelinspect.reports.pdf import batch_report, piece_report

    db = tmp_store["db"]
    res = db.get_result(tmp_store["ids"][1])
    p1 = piece_report(res, tmp_path / "piece.pdf", image=np.full((64, 64, 3), 200, np.uint8))
    p2 = batch_report("T-BATCH", tmp_path / "batch.pdf")
    for p in (p1, p2):
        data = p.read_bytes()
        assert data.startswith(b"%PDF") and len(data) > 1500


def test_spc_flags_injected_drift_and_names_the_slot():
    from jewelinspect.sim.spc import PChart, SlotDriftMonitor

    rng = np.random.default_rng(0)
    pc, mon = PChart(5, 20), SlotDriftMonitor(window=10, baseline_pieces=20)
    slots = [f"H{i:02d}" for i in range(1, 13)]
    for i in range(60):
        bad = {s: bool(rng.random() < 0.02) for s in slots}
        if i >= 20 and rng.random() < 0.8:
            bad["H07"] = True
        pc.add(any(bad.values()))
        mon.add(bad)
    alerts = mon.check()
    assert alerts and alerts[0]["slot_id"] == "H07"
    assert any(p["out_of_control"] for p in pc.points())


def test_spc_no_alert_without_drift():
    from jewelinspect.sim.spc import SlotDriftMonitor

    rng = np.random.default_rng(1)
    mon = SlotDriftMonitor(window=10, baseline_pieces=20)
    for _ in range(60):
        mon.add({f"S{i}": bool(rng.random() < 0.03) for i in range(8)})
    assert mon.check() == []


def test_golden_image_registration_proposes_valid_spec(tmp_path):
    import cv2

    from jewelinspect.config import get_paths
    from jewelinspect.designs.golden import build_spec, propose_slots, save_design
    from jewelinspect.designs.spec_io import load_spec, validate_spec

    g = cv2.imread(str(get_paths().designs / "TENN-01" / "golden_L1.jpg"))
    gc, table = propose_slots(g)
    assert len(table) >= 8  # TENN-01 has 10 stones
    spec, zm = build_spec("GOLD-TEST", "test", gc, table)
    assert validate_spec(spec) == []
    save_design(spec, gc, zm, root=tmp_path)
    assert load_spec("GOLD-TEST", tmp_path).source == "golden-image"


@pytest.mark.parametrize("page_file", PAGES)
def test_every_page_smoke(page_file, tmp_store):
    from streamlit.testing.v1 import AppTest

    path = APP / page_file if page_file == "Home.py" else APP / "pages" / page_file
    at = AppTest.from_file(str(path), default_timeout=120).run()
    assert not at.exception, f"{page_file}: {at.exception}"
