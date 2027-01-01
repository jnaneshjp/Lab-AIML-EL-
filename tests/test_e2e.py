"""U7: the web app in a real browser. Run with ``python -m pytest -m e2e`` (needs requirements-dev.txt).

The app runs with the committed models and a temporary database, so these tests never touch the demo data.
"""

from __future__ import annotations

import pytest

from jewelinspect.config import Paths
from jewelinspect.synth.demo_cases import cases_dir, load_cases

pytestmark = pytest.mark.e2e
pytest.importorskip("playwright.sync_api")


@pytest.fixture(scope="module")
def url(tmp_path_factory):
    from jewelinspect.api import engine as engine_module
    from jewelinspect.api import line
    from jewelinspect.demo_record import running_app
    from jewelinspect.preflight import free_port
    from jewelinspect.store import db

    mp = pytest.MonkeyPatch()
    root = Paths(tmp_path_factory.mktemp("e2e_store"))
    mp.setattr(db, "get_paths", lambda: root)
    mp.setattr(line, "recording_path", lambda: root.app_store / "fallback" / "line.json")
    mp.setattr(engine_module, "fallback_path", lambda sample_id: root.app_store / "fallback" / f"{sample_id}.zip")
    with running_app(free_port(8200)) as address:
        yield address
    mp.undo()


@pytest.fixture(scope="module")
def browser():
    from playwright.sync_api import sync_playwright

    from jewelinspect.demo_record import launch

    with sync_playwright() as p:
        b = launch(p)
        yield b
        b.close()


@pytest.fixture
def page(browser):
    """A fresh browser profile. Any error in the console, and any request to another computer, fails the test."""
    context = browser.new_context(viewport={"width": 1366, "height": 768}, reduced_motion="reduce")
    context.set_default_timeout(20_000)
    page = context.new_page()
    problems: list[str] = []
    page.on("console", lambda m: problems.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: problems.append(str(e)))
    page.on("request", lambda r: None if r.url.startswith(("http://127.0.0.1", "data:", "blob:")) else problems.append(f"request to {r.url}"))
    yield page
    context.close()
    assert problems == []


def test_inspect_a_sample_by_key(page, url):
    page.goto(f"{url}/inspect")
    page.get_by_text("Missing centre stone").first.wait_for()
    page.keyboard.press("2")
    page.get_by_role("heading", name="Centre stone C01 is missing").wait_for()
    page.keyboard.press("ArrowLeft")  # the last stage explains itself
    page.get_by_role("heading", name="Decide twice, then ask a person if needed").wait_for()
    page.reload()  # the address keeps the place
    page.get_by_role("heading", name="Decide twice, then ask a person if needed").wait_for()


def test_review_override(page, url):
    page.goto(f"{url}/inspect?sample=missing_accent")
    page.get_by_role("button", name="Send to review").click()
    page.get_by_role("link", name="Open in queue").click()
    page.get_by_label("Your name").fill("Test person")
    page.get_by_role("heading", name="Review queue").click()  # leave the field, so the keys belong to the page
    page.keyboard.press("o")
    page.keyboard.press("1")
    page.get_by_role("status").filter(has_text="You chose your own answer").wait_for()


def test_batch_upload(page, url):
    files = [str(cases_dir() / c["file"]) for c in load_cases()[:3]]
    page.goto(f"{url}/batch")
    page.locator("input[type=file]").first.set_input_files(files)
    page.get_by_label("Design of these pieces").select_option("HALO-01")
    page.get_by_role("button", name="Inspect the batch").click()
    page.get_by_role("link", name="PDF report").wait_for(timeout=60_000)


def test_late_alert_shows_a_labelled_recording(page, url):
    """A line that never gets to its alert, as on a very slow laptop. The screen must say that the run is recorded."""
    from jewelinspect.api.app import engine
    from jewelinspect.api.line import record_line, recording_path
    from jewelinspect.api.models import SimSetup

    record_line(engine, SimSetup(pieces=5))
    page.route("**/api/sim/stream*", lambda route: None)
    page.goto(f"{url}/demo")
    page.get_by_role("button", name="Start the demo").click()
    bar = page.get_by_role("complementary", name="Guided demo")
    while "/simulator" not in page.url:
        bar.get_by_role("button", name="Running").wait_for(state="detached", timeout=30_000)
        page.keyboard.press("ArrowRight")
        page.wait_for_timeout(300)
    label = page.get_by_text("Recorded run, not live")
    label.wait_for()
    page.wait_for_timeout(800)
    box = label.bounding_box()
    assert 0 <= box["y"] < 600, "the label must be on the screen, above the bar of the demo"
    page.get_by_text("Piece 5 of 5").wait_for()
    page.get_by_role("button", name="Show the live line").click()
    page.get_by_text("The first piece is being made.").wait_for()
    page.wait_for_timeout(9_000)  # the choice is kept
    assert page.get_by_text("Recorded run, not live").count() == 0
    recording_path().unlink()  # five pieces hold no alert, and the next test waits for one


def test_guided_demo_from_start_to_end(page, url):
    from jewelinspect.demo_record import walk_tour

    notes = page.context.new_page()
    notes.goto(f"{url}/presenter")
    titles = walk_tour(page, url, lambda title: 0.2)
    assert len(titles) == 19 and titles[-1] == "Thank you"
    notes.get_by_role("heading", name="Thank you").wait_for()  # the notes window followed
    notes.get_by_role("button", name="Back").click()  # and it can turn the page
    page.get_by_text("What it cannot do yet").first.wait_for()
    page.keyboard.press("7")
    page.get_by_text("the system did not find the scratch").wait_for()  # an honest miss stays visible
    page.keyboard.press("Escape")
    page.get_by_role("button", name="Start the demo").wait_for()


def test_cached_result_is_used_and_labelled_when_the_live_run_fails(page, url, monkeypatch):
    from jewelinspect.api.app import engine
    from jewelinspect.api.engine import decode

    case = load_cases()[1]
    run = engine.inspect(decode((cases_dir() / case["file"]).read_bytes()), case["design_id"], case["data_source"], piece_id=case["id"])
    engine.keep(case["id"], run)

    def broken(*args, **kwargs):
        raise RuntimeError("the model file is damaged")

    monkeypatch.setattr(engine, "inspect", broken)
    page.goto(f"{url}/inspect?sample={case['id']}")
    page.get_by_text("Cached result").wait_for()
    page.get_by_role("heading", name="Centre stone C01 is missing").wait_for()


@pytest.mark.parametrize("path", ["/", "/dashboard", "/history", "/analytics", "/designs", "/simulator", "/settings", "/about",
                                  "/presenter", "/demo", *(f"/research?tab={t}" for t in ("cleaning", "eda", "models", "results", "limits"))])
def test_screen_opens_without_errors(page, url, path):
    page.goto(f"{url}{path}", wait_until="networkidle")
    page.get_by_role("heading", level=1).first.wait_for()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
