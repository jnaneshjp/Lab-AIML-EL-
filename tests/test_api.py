"""U1: the web API. A temporary database is used; models, designs and results are the committed ones."""

from __future__ import annotations

import io
import json
import re
import zipfile

import cv2
import numpy as np
import pytest

from jewelinspect.config import Paths, get_paths
from jewelinspect.synth.demo_cases import cases_dir, load_cases


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    from fastapi.testclient import TestClient

    from jewelinspect.api.app import app
    from jewelinspect.store import db

    mp = pytest.MonkeyPatch()
    root = tmp_path_factory.mktemp("api_store")
    mp.setattr(db, "get_paths", lambda: Paths(root))
    # raise_server_exceptions=False: check what the browser would see
    yield TestClient(app, raise_server_exceptions=False)
    mp.undo()


@pytest.fixture(scope="module")
def missing_centre(client):
    r = client.post("/api/inspect", data={"sample_id": "missing_centre"})
    assert r.status_code == 200, r.text
    return r.json()


def sse(text: str) -> list[tuple[str, dict]]:
    return [(name, json.loads(data)) for name, data in re.findall(r"event: (\w+)\ndata: (.+)\n\n", text)]


def sample_bytes(case_id: str) -> bytes:
    return (cases_dir() / f"{case_id}.png").read_bytes()


# --- status and catalogue ------------------------------------------------------------------------
def test_health_reports_every_model(client):
    h = client.get("/api/health").json()
    assert h["status"] == "ok" and h["warnings"] == []
    assert all(h["models"].values())


def test_designs_and_golden_images(client):
    ds = client.get("/api/designs").json()
    assert {"HALO-01", "PAVE-01"} <= {d["design_id"] for d in ds}
    assert {d["design_id"] for d in ds if d["held_out"]} == {"PAVE-01", "MARQ-01"}
    d = client.get("/api/designs/HALO-01").json()
    assert len(d["spec"]["slots"]) == 13
    assert client.get(d["golden_url"]).headers["content-type"] == "image/jpeg"


@pytest.mark.parametrize("bad", ["NOPE", "..%2F..%2Fconfigs", "%2e%2e"])
def test_unknown_design_is_refused(client, bad):
    assert client.get(f"/api/designs/{bad}").status_code == 404


def test_samples_are_the_committed_files(client):
    from jewelinspect.config import file_sha256

    listed = client.get("/api/samples").json()
    assert len(listed) == len(load_cases()) == 10
    for c in load_cases():
        assert file_sha256(cases_dir() / c["file"]) == c["sha256"]
    assert client.get(listed[0]["image_url"]).status_code == 200


# --- inspect ---------------------------------------------------------------------------------------
def test_api_returns_exactly_what_the_pipeline_returns(missing_centre):
    """The API must never change an outcome: compare with a direct run of the package."""
    from jewelinspect.inspect.factory import build_inspector

    img = cv2.imdecode(np.frombuffer(sample_bytes("missing_centre"), np.uint8), cv2.IMREAD_COLOR)
    # the sample's id is its piece id, which groups its inspections in History
    direct = json.loads(build_inspector("HALO-01").inspect(img, data_source="synthetic", piece_id="missing_centre").model_dump_json())
    skip = {"inspection_id", "timestamp", "latency_ms", "image_path"}
    api = missing_centre["result"]
    assert {k: v for k, v in api.items() if k not in skip} == {k: v for k, v in direct.items() if k not in skip}


def test_inspection_has_pictures_and_real_timings(client, missing_centre):
    r = missing_centre
    assert r["saved"] is False and r["result"]["data_source"] == "synthetic"
    assert [s["name"] for s in r["stages"]] == ["quality", "preprocess", "detect", "register", "anomaly", "verify", "decide"]
    assert sum(s["ms"] for s in r["stages"]) == pytest.approx(r["result"]["latency_ms"]["total"], abs=1)
    assert all(r["images"].values()), r["images"]
    for url in [*r["images"].values(), *(s["image_url"] for s in r["stages"] if s["image_url"])]:
        img = client.get(url)
        assert img.status_code == 200 and len(img.content) > 200, url
    layer = cv2.imdecode(np.frombuffer(client.get(r["images"]["anomaly_layer"]).content, np.uint8), cv2.IMREAD_UNCHANGED)
    assert layer.shape == (640, 640, 4)


def test_aligned_photo_matches_the_golden_frame(client):
    """A slot's crop must sit at the spec position in the aligned photo, or the crop comparison would mislead."""
    r = client.post("/api/inspect", data={"sample_id": "pass"}).json()
    img = cv2.imdecode(np.frombuffer(client.get(r["images"]["aligned"]).content, np.uint8), cv2.IMREAD_GRAYSCALE)
    golden = cv2.imread(str(get_paths().designs / "HALO-01" / "golden_L1.jpg"), cv2.IMREAD_GRAYSCALE)
    c = next(s for s in client.get("/api/designs/HALO-01").json()["spec"]["slots"] if s["slot_id"] == "C01")
    box = (slice(int(c["y"]) - 60, int(c["y"]) + 60), slice(int(c["x"]) - 60, int(c["x"]) + 60))  # ring head
    a, b = (cv2.GaussianBlur(x[box], (0, 0), 3).astype(float).ravel() for x in (img, golden))
    shifted = cv2.GaussianBlur(np.roll(img, 40, axis=1)[box], (0, 0), 3).astype(float).ravel()
    assert np.corrcoef(a, b)[0, 1] > 0.6 > np.corrcoef(shifted, b)[0, 1]


def test_stream_reports_stages_in_order_then_the_result(client, missing_centre):
    r = client.post("/api/inspect/stream", data={"sample_id": "missing_centre"})
    assert r.headers["content-type"].startswith("text/event-stream")
    events = sse(r.text)
    assert [e[1]["stage"]["name"] for e in events[:-1]] == [s["name"] for s in missing_centre["stages"]]
    name, last = events[-1]
    assert name == "result" and last["result"]["decision"] == missing_centre["result"]["decision"]


def test_stream_carries_the_real_picture_of_each_stage(client):
    stages = [e[1]["stage"] for e in sse(client.post("/api/inspect/stream", data={"sample_id": "pass"}).text)[:-1]]
    with_picture = {s["name"] for s in stages if (s["image_url"] or "").startswith("data:image/jpeg;base64,")}
    assert with_picture == {"quality", "preprocess", "detect", "register", "anomaly", "verify"}  # deciding has no image


def test_warm_up_leaves_no_trace(client):
    from jewelinspect.api.app import engine

    before = list(engine.runs)
    engine.warm_up()
    assert list(engine.runs) == before


def test_anomaly_score_comes_with_its_alarm_level(client, missing_centre):
    from jewelinspect.api.app import engine

    assert missing_centre["anomaly_threshold"] == engine.inspector("HALO-01").anomaly.thr_image


def test_explanations_point_to_evidence_that_exists(client):
    """web/src/concepts.ts names result files, EDA figures and experiments; a renamed one would vanish silently."""
    text = (get_paths().root / "web" / "src" / "concepts.ts").read_text(encoding="utf-8")
    results, eda = client.get("/api/results").json(), client.get("/api/eda").json()
    files = set(re.findall(r"\bf\.([a-z]\w+)", text))
    assert files and files <= set(results["files"])
    assert set(re.findall(r'eda: "(\w+)"', text)) <= {f["key"] for f in eda["figures"]}
    experiments = {x["file"].split("/")[-1][:-5] for x in results["missing"]} | set(results["files"])
    assert set(re.findall(r'test: "(\w+)"', text)) <= experiments


def test_every_built_in_design_has_a_picture(client):
    for d in client.get("/api/designs").json():
        if d["source"] == "synthetic-cad":
            assert client.get(f"/pieces/{d['design_id']}.jpg").headers["content-type"] == "image/jpeg"


def test_upload_and_bad_input(client):
    good = {"file": ("ring.png", sample_bytes("pass"), "image/png")}
    r = client.post("/api/inspect", files=good, data={"design_id": "HALO-01", "data_source": "synthetic"})
    assert r.status_code == 200 and r.json()["result"]["image_path"] == "ring.png"
    assert client.post("/api/inspect", files=good).status_code == 422  # no design chosen
    assert client.post("/api/inspect").status_code == 422  # nothing sent
    broken = {"file": ("x.jpg", b"not an image", "image/jpeg")}
    r = client.post("/api/inspect", files=broken, data={"design_id": "HALO-01"})
    assert r.status_code == 422 and "could not be read" in r.json()["detail"]
    assert client.post("/api/inspect", data={"sample_id": "nope"}).status_code == 404


def test_blank_photo_goes_to_review_and_can_be_reopened(client):
    """A run that stops early has no registration; it must still save, reload and print."""
    blank = cv2.imencode(".png", np.full((400, 400, 3), 128, np.uint8))[1].tobytes()
    r = client.post("/api/inspect", files={"file": ("blank.png", blank, "image/png")}, data={"design_id": "HALO-01"}).json()
    assert r["result"]["decision"] == "REVIEW"
    assert [s["name"] for s in r["stages"] if s["ms"] is not None] == ["quality"]
    iid = r["result"]["inspection_id"]
    assert client.post(f"/api/inspections/{iid}/save").json()["saved"] is True
    assert client.get(f"/api/inspections/{iid}").status_code == 200
    assert client.get(f"/api/reports/{iid}.pdf").content.startswith(b"%PDF")


def test_suggest_design(client):
    r = client.post("/api/designs/suggest", files={"file": ("a.png", sample_bytes("pass"), "image/png")}).json()
    assert len(r) == 10 and [x["distance"] for x in r] == sorted(x["distance"] for x in r)


# --- save, review, reinspect ---------------------------------------------------------------------------
def test_save_review_override_and_reinspect(client, missing_centre):
    iid = missing_centre["result"]["inspection_id"]
    assert client.post(f"/api/review/{iid}", json={"reviewer": "A", "final_decision": "PASS"}).status_code == 404  # unsaved
    r = client.post(f"/api/inspections/{iid}/send-to-review", json={"reason": "please check"}).json()
    assert r["saved"] is True and r["result"]["decision"] == missing_centre["result"]["decision"]
    pending = client.get("/api/review").json()["pending"]
    assert next(p for p in pending if p["inspection_id"] == iid)["why"] == "please check"

    assert client.post(f"/api/review/{iid}", json={"reviewer": "  ", "final_decision": "PASS"}).status_code == 422
    rec = client.post(f"/api/review/{iid}", json={"reviewer": "Asha", "final_decision": "REJECT", "note": "seat bent"}).json()
    assert rec["original_decision"] == "REWORK" and rec["data_source"] == "synthetic"
    q = client.get("/api/review").json()
    assert iid not in {p["inspection_id"] for p in q["pending"]}
    assert q["stats"]["n_overrides_of_auto_decisions"] == 1 and q["stats"]["override_rate"] == 1.0

    r = client.post(f"/api/inspections/{iid}/reinspect", data={"sample_id": "pass"}).json()
    assert "C01" in r["comparison"]["resolved"]
    assert r["after"]["result"]["parent_inspection_id"] == iid and r["after"]["saved"] is True
    assert r["after"]["result"]["batch_id"] is None  # a reworked piece must not change the summary of its batch


def test_stored_inspection_keeps_its_pictures(client, missing_centre):
    """After a restart only the database is left; the pictures must come from there."""
    from jewelinspect.api.app import engine

    iid = missing_centre["result"]["inspection_id"]
    client.post(f"/api/inspections/{iid}/save")
    engine.runs.clear()
    r = client.get(f"/api/inspections/{iid}").json()
    assert r["images"]["photo"] and r["images"]["overlay"] and r["images"]["aligned"] and r["images"]["glare_layer"] is None
    for url in filter(None, r["images"].values()):
        assert client.get(url).status_code == 200


def test_list_filters(client):
    page = client.get("/api/inspections", params={"limit": 1}).json()
    assert page["total"] > 1 and len(page["items"]) == 1
    only = client.get("/api/inspections", params={"decision": "REWORK"}).json()["items"]
    assert only and {i["decision"] for i in only} == {"REWORK"}
    assert client.get("/api/inspections", params={"decision": "MAYBE"}).status_code == 422


# --- batch, analytics -------------------------------------------------------------------------------------
def test_batch_from_zip_then_analytics_csv_pdf(client):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("tray/one.png", sample_bytes("pass"))
        z.writestr("tray/two.png", sample_bytes("missing_centre"))
        z.writestr("tray/broken.jpg", b"oops")
        z.writestr("../notes.txt", "ignored")
    form = {"design_id": "HALO-01", "batch_id": "T-1", "data_source": "synthetic"}
    r = client.post("/api/batch", files=[("files", ("tray.zip", buf.getvalue(), "application/zip"))], data=form)
    events = sse(r.text)
    assert [e[0] for e in events] == ["piece"] * 3 + ["done"]
    assert {e[1]["file"]: e[1]["row"]["decision"] for e in events[:3]} == {"one.png": "PASS", "two.png": "REWORK",
                                                                           "broken.jpg": "REVIEW"}
    assert client.post("/api/batch", files=[("files", ("a.png", sample_bytes("pass"), "image/png"))], data=form).status_code == 409
    assert client.post("/api/batch", files=[("files", ("a.zip", b"x", "application/zip"))],
                       data={"design_id": "HALO-01"}).status_code == 422
    assert next(b for b in client.get("/api/batches").json() if b["batch_id"] == "T-1")["inspections"] == 3

    a = client.get("/api/analytics", params={"batch": "T-1"}).json()
    assert a["data_sources"] == ["synthetic"] and a["kpis"]["inspections"] == 3
    assert a["kpis"]["first_pass_yield"] == pytest.approx(1 / 3)
    assert a["pareto"][-1]["cumulative_share"] == pytest.approx(1)
    assert next(s for s in a["slot_rates"] if s["slot_id"] == "C01")["not_ok_rate"] == pytest.approx(1 / 2)
    assert client.get("/api/batches/T-1.csv").text.count("\n") == 4
    assert client.get("/api/reports/batch/T-1.pdf").content.startswith(b"%PDF")


def test_kpis_agree_with_the_streamlit_app(client):
    from jewelinspect.store.db import kpis

    a, k = client.get("/api/analytics").json(), kpis()
    assert a["kpis"] == {x: k[x] for x in ("inspections", "first_pass_yield", "review_rate", "top_defect")}
    assert a["decision_mix"] == k["decision_mix"]


def test_empty_analytics_has_no_invented_numbers(client):
    a = client.get("/api/analytics", params={"batch": "does-not-exist"}).json()
    assert a["kpis"] == {"inspections": 0, "first_pass_yield": None, "review_rate": None, "top_defect": None}


# --- evidence ----------------------------------------------------------------------------------------------
def test_results_are_the_files_and_gaps_are_named(client):
    r = client.get("/api/results").json()
    for f in r["files"].values():
        assert f["data"] == json.loads((get_paths().root / f["file"]).read_text(encoding="utf-8"))
        assert f["data_source"] in ("synthetic", "real", "simulated-demo")
    for x in r["missing"]:
        assert x["status"] == "not yet measured" and not (get_paths().root / x["file"]).exists()
    assert len(r["missing"]) + sum(k.startswith("E") for k in r["files"]) == 9


def test_eda_has_insights_and_leaks_no_personal_path(client):
    r = client.get("/api/eda")
    e = r.json()
    assert "Users" not in r.text and "OneDrive" not in r.text
    assert len(e["figures"]) >= 20 and all(f["insight"] for f in e["figures"])
    assert len(e["tests"]) == 4 and len(e["decisions"]) >= 5
    assert client.get(e["figures"][0]["image_url"]).headers["content-type"] == "image/png"
    assert client.get("/api/eda/figures/registration_eval.png").status_code == 404  # only listed figures


# --- simulator ------------------------------------------------------------------------------------------------
@pytest.mark.slow
def test_simulator_names_the_drifting_slot(client):
    """The scenario of the demo (all defaults). The alert needs a 15-piece baseline and 3 flagged pieces after it."""
    done = sse(client.get("/api/sim/stream", params={"pieces": 30}).text)[-1][1]
    assert done["first_alert_slot"] == "H01" and done["first_alert_piece"] > done["drift_after"]


def test_simulator_stream_is_labelled_and_checks_input(client):
    events = sse(client.get("/api/sim/stream", params={"pieces": 5}).text)
    assert [e[0] for e in events] == ["piece"] * 5 + ["done"]
    assert {(e[1]["label"], e[1]["data_source"]) for e in events} == {("SIMULATION", "simulated-demo")}
    assert client.get("/api/sim/stream", params={"drift_slot": "X99"}).status_code == 422
    assert client.get("/api/sim/stream", params={"design": "PAVE-01"}).status_code == 422


# --- errors, offline -------------------------------------------------------------------------------------------
# --- settings and new designs ------------------------------------------------------------------------------------
@pytest.fixture
def policy_copy(tmp_path, monkeypatch):
    """The real policy must never be touched by a test."""
    from jewelinspect import policy
    from jewelinspect.api import app as api

    copy = tmp_path / "policy.yaml"
    copy.write_text(policy.policy_path().read_text(encoding="utf-8"), encoding="utf-8")
    for module in (policy, api):
        monkeypatch.setattr(module, "policy_path", lambda: copy)
    return copy


def test_policy_edit_is_checked_kept_and_undone(client, policy_copy):
    before = client.get("/api/policy").json()
    assert not before["can_undo"] and before["policy"]["uncertainty"]["geometry_band"] == 0.3  # calibrated value
    changed = before["text"].replace("pass_min_quality: 80", "pass_min_quality: 85")
    after = client.put("/api/policy", json={"text": changed}).json()
    assert after["policy"]["decision"]["pass_min_quality"] == 85 and after["can_undo"]
    assert "ASSUMPTION" in policy_copy.read_text(encoding="utf-8")  # the comments survive
    undone = client.post("/api/policy/undo").json()
    assert undone["text"] == before["text"] and not undone["can_undo"]
    assert client.post("/api/policy/undo").status_code == 409


@pytest.mark.parametrize(("old", "new", "says"), [
    ("pass_min_quality: 80", "pass_min_quality: 800", "decision.pass_min_quality"),
    ("pass_min_quality: 80}", "pass_min_quality: 80", "not valid YAML"),
    ("levels: {major: 0.3", "levels: {major: 0.9", "levels"),
    ("uncertainty.geometry_band: 0.3", "uncertainty.geometry_band: -3", "geometry_band"),
])
def test_bad_policy_is_never_saved(client, policy_copy, old, new, says):
    text = policy_copy.read_text(encoding="utf-8")
    assert old in text
    r = client.put("/api/policy", json={"text": text.replace(old, new)})
    assert r.status_code == 422 and says in r.json()["detail"]
    assert policy_copy.read_text(encoding="utf-8") == text


def test_register_a_design_from_a_photo(client, tmp_path, monkeypatch):
    from jewelinspect.designs import spec_io

    golden = (get_paths().designs / "SOL-01" / "golden_L1.jpg").read_bytes()
    found = client.post("/api/designs/propose", files={"file": ("good.jpg", golden)}).json()
    assert found["canonical_size"] == 1024 and found["slots"] and found["image_url"].startswith("data:image/jpeg")

    monkeypatch.setattr(spec_io, "designs_dir", lambda root=None: tmp_path)  # do not write into data/designs
    new = {"design_id": "TEST-01", "name": "Test ring", "slots": found["slots"]}
    send = lambda d: client.post("/api/designs", files={"file": ("good.jpg", golden)}, data={"design": json.dumps(d)})  # noqa: E731
    r = send(new)
    assert r.status_code == 201 and r.json()["spec"]["source"] == "golden-image", r.text
    assert (tmp_path / "TEST-01" / "zones.png").exists()
    assert send(new).status_code == 409
    assert send({**new, "design_id": "../evil"}).status_code == 422
    twice = [found["slots"][0], found["slots"][0]]
    r = send({**new, "design_id": "TEST-02", "slots": twice})
    assert r.status_code == 422 and "duplicate slot ids" in r.json()["detail"]
    assert client.post("/api/designs/propose", files={"file": ("x.jpg", b"no image")}).status_code == 422


def test_demo_reset_reports_progress_and_only_touches_demo_rows(client, monkeypatch):
    from jewelinspect.store import demo

    calls = []

    def seed(progress):
        progress(0.5, "half")
        return {"inspections": 7, "pending_reviews": 2}

    monkeypatch.setattr(demo, "reset_demo", lambda: calls.append("reset"))
    monkeypatch.setattr(demo, "seed_demo", seed)  # the real one inspects about 60 pieces
    events = sse(client.post("/api/demo/reset").text)
    assert calls == ["reset"] and events[0] == ("progress", {"share": 0.5, "text": "half"})
    assert events[-1] == ("done", {"inspections": 7, "pending_reviews": 2, "data_source": "simulated-demo"})


def test_empty_batches_are_not_listed(client):
    from jewelinspect.store import db

    db.create_batch("EMPTY-1", "Nothing in it", "HALO-01", "simulated-demo")
    assert "EMPTY-1" not in [b["batch_id"] for b in client.get("/api/batches").json()]


def test_errors_are_friendly(client, monkeypatch):
    from jewelinspect.api import app as api

    def boom(*a, **k):
        raise RuntimeError("secret detail")

    monkeypatch.setattr(api.engine, "inspect", boom)
    monkeypatch.setattr(api.engine, "recall", lambda sample_id: None)  # no kept run, so the error must reach the user
    r = client.post("/api/inspect", data={"sample_id": "pass"})
    assert r.status_code == 500 and "secret" not in r.text and "try again" in r.json()["detail"]
    name, data = sse(client.post("/api/inspect/stream", data={"sample_id": "pass"}).text)[-1]
    assert name == "error" and "secret" not in data["detail"]
    assert client.get("/api/nothing-here").status_code == 404


def test_anomaly_backbone_loads_without_network(monkeypatch):
    """A fresh clone must not download ResNet-18 (audit finding 2)."""
    import torch

    from jewelinspect.models.patchcore import Backbone

    def no_download(*a, **k):
        raise AssertionError("tried to download weights")

    monkeypatch.setattr(torch.hub, "load_state_dict_from_url", no_download)
    assert Backbone("resnet18")([np.zeros((64, 64, 3), np.uint8)]).shape[1] == 384


# --- the built web app ---------------------------------------------------------------------------------------------
def test_frontend_types_are_up_to_date():
    """If this fails: python tools/export_openapi.py, then `npm run types` and `npm run build` in web/."""
    from jewelinspect.api.app import app

    committed = json.loads((get_paths().root / "web" / "openapi.json").read_text(encoding="utf-8"))
    assert committed == json.loads(json.dumps(app.openapi()))


def test_web_app_is_served_for_every_screen(client):
    home = client.get("/")
    assert home.status_code == 200 and '<div id="root">' in home.text
    assert client.get("/review").text == home.text  # a reload on any screen must work
    script = re.search(r'src="(/assets/[^"]+\.js)"', home.text).group(1)
    assert client.get(script).headers["content-type"].startswith("text/javascript")
    assert client.get("/assets/missing.js").status_code == 404
    for outside in ("/%2e%2e/%2e%2e/README.md", "/..%2f..%2fREADME.md"):
        assert client.get(outside).text == home.text


def test_films_of_the_opening_page_are_served_in_parts(client):
    """Browsers ask for a piece of a video at a time; without that the film cannot loop or be scrolled."""
    for film in ("loop", "story"):
        part = client.get(f"/film/{film}.webm", headers={"Range": "bytes=0-99"})
        assert part.status_code == 206 and len(part.content) == 100
        assert part.headers["content-type"] == "video/webm"


def test_web_app_loads_nothing_from_the_internet():
    dist = get_paths().root / "web" / "dist"
    assert not re.search(r'(src|href)="(https?:)?//', (dist / "index.html").read_text(encoding="utf-8"))
    for css in dist.glob("assets/*.css"):
        assert not re.search(r"url\([\"']?(https?:)?//|@import", css.read_text(encoding="utf-8"))


def test_research_lists_experiments_and_limits(client):
    d = client.get("/api/results").json()
    assert [e["key"][:2] for e in d["experiments"]] == [f"E{i}" for i in range(1, 10)]
    for e in d["experiments"]:  # a file that is not there must never look measured
        assert e["measured"] is (e["key"] in d["files"] and not str(e["status"]).startswith("pending"))
        assert e["measured"] or e["tables"] == []
    assert len(d["limitations"]) >= 5 and all(x["text"] and x["next_step"] for x in d["limitations"])
    assert d["cleaning_test"]["injected"] > 0


def test_research_picks_up_new_result_files(monkeypatch, tmp_path):
    """When `evaluate --all` has run somewhere else, copying its files is enough for the screen to show them."""
    from types import SimpleNamespace

    from jewelinspect.api import evidence

    for name in ("results", "reports", "docs", "figures"):
        (tmp_path / name).mkdir()
    monkeypatch.setattr(evidence, "get_paths", lambda: SimpleNamespace(**{n: tmp_path / n for n in ("results", "reports", "docs", "figures")}))
    (tmp_path / "results" / "E1_detection.json").write_text('{"data_source": "synthetic", "x": NaN}', encoding="utf-8")
    (tmp_path / "results" / "E8_sim_to_real.json").write_text('{"data_source": "real", "status": "pending real data"}', encoding="utf-8")
    (tmp_path / "reports" / "results.md").write_text(
        "# Results\n\n## E1 — Detection (data: synthetic)\n\n| Model | mAP |\n|---|---|\n| a | 0.5 |\n\n"
        "## E2 — Other\n\n| B |\n|---|\n| 1 |\n", encoding="utf-8")
    r = evidence.results()
    first, second = r.experiments[:2]
    assert first.measured and first.tables[0].rows == [["a", "0.5"]] and len(first.tables) == 1
    assert not second.measured and second.tables == []  # a report without its results file is not trusted
    assert not r.experiments[7].measured and r.experiments[7].status == "pending real data"
    assert r.files["E1_detection"].data["x"] is None


# --- safety net of the demo ------------------------------------------------------------------------
def test_sample_falls_back_to_the_kept_run(client, monkeypatch, tmp_path):
    from jewelinspect.api import app as api
    from jewelinspect.api import engine as engine_module

    monkeypatch.setattr(engine_module, "fallback_path", lambda s: tmp_path / f"{s}.zip")
    live = client.post("/api/inspect", data={"sample_id": "pass"}).json()
    assert live["cached"] is False
    api.engine.keep("pass", api.engine.runs[live["result"]["inspection_id"]])

    def broken(*args, **kwargs):
        raise RuntimeError("no model")

    monkeypatch.setattr(api.engine, "inspect", broken)
    kept = client.post("/api/inspect", data={"sample_id": "pass"}).json()
    assert kept["cached"] is True and kept["result"] == live["result"] and kept["images"] == live["images"]
    assert client.get(kept["images"]["photo"]).status_code == 200
    assert client.post("/api/inspect", data={"sample_id": "scratch"}).status_code == 500  # nothing kept: no invented answer
    own = {"file": ("x.png", sample_bytes("pass"))}
    assert client.post("/api/inspect", files=own, data={"design_id": "HALO-01"}).status_code == 500  # never for an own photo


def test_recorded_line_is_real_labelled_and_never_stale(client, monkeypatch, tmp_path):
    from jewelinspect.api import line
    from jewelinspect.api import models as m
    from jewelinspect.api.app import engine

    monkeypatch.setattr(line, "recording_path", lambda: tmp_path / "line.json")
    assert client.get("/api/sim/recorded").json() is None
    setup = m.SimSetup(pieces=5, seed=3)
    line.record_line(engine, setup)
    kept = client.get("/api/sim/recorded").json()
    assert (kept["label"], kept["data_source"], kept["recorded_at"] > "2026") == ("SIMULATION", "simulated-demo", True)
    live = [e[1] for e in sse(client.get("/api/sim/stream", params={"pieces": 5, "seed": 3}).text) if e[0] == "piece"]
    assert [p["decision"] for p in kept["pieces"]] == [p["decision"] for p in live]
    monkeypatch.setattr(line, "fingerprint", lambda: "other rules or models")
    assert client.get("/api/sim/recorded").json() is None


def test_background_work_waits_for_a_person():
    """The simulator must not delay an inspection that somebody is waiting for."""
    import threading
    import time

    from jewelinspect.api.engine import Engine

    engine, order = Engine(), []
    started = threading.Event()

    def slow(*a):
        started.set()
        time.sleep(0.2)
        order.append("person")

    engine._inspect = slow
    person = threading.Thread(target=lambda: engine.inspect(None, "HALO-01", "synthetic"))
    person.start()
    started.wait()
    engine.give_way()
    order.append("line")
    person.join()
    assert order == ["person", "line"]


def test_preflight_helpers(monkeypatch):
    import socket

    from jewelinspect import preflight

    with preflight.no_internet() as asked, pytest.raises(OSError):
        socket.create_connection(("192.0.2.1", 80), timeout=1)
    assert asked == ["192.0.2.1"]
    with socket.socket() as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        port = busy.getsockname()[1]
        assert preflight.free_port(port) != port
    monkeypatch.setattr(preflight, "load_cases", lambda: [{"id": "x", "file": "pass.png", "sha256": "0"}])
    check = preflight._guard("Sample pictures", preflight._samples)
    assert not check.ok and "x" in check.detail
    assert preflight._guard("Web app", preflight._web_app).ok
