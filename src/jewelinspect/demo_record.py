"""``python -m jewelinspect demo record``: the guided demo as a film, in case the laptop fails during the talk.

Nothing is staged: a hidden browser presses the same keys as the presenter, and the app answers live. Playwright is
only needed for this command and for the browser tests, so it is in ``requirements-dev.txt``.
"""

from __future__ import annotations

import os
import shutil
import tempfile
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

SIZE = {"width": 1366, "height": 768}


@contextmanager
def running_app(port: int) -> Iterator[str]:
    """The real app in a thread of this process, with the models already loaded."""
    import uvicorn

    from jewelinspect.api.app import app, engine

    engine.warm_up()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        if not thread.is_alive():
            raise RuntimeError(f"The app could not start on port {port}.")
        time.sleep(0.1)
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(timeout=10)


def launch(playwright):
    """Chromium from Playwright, or the one named in JEWELINSPECT_CHROMIUM (Chrome on the laptop works too)."""
    return playwright.chromium.launch(executable_path=os.environ.get("JEWELINSPECT_CHROMIUM") or None)


def walk_tour(page, url: str, pause: Callable[[str], float]) -> list[str]:
    """Start the tour and press "next" until the last page. ``pause(title)`` gives the seconds to stay. → the titles."""
    page.goto(f"{url}/demo")
    page.get_by_role("button", name="Start the demo").click()
    bar = page.get_by_role("complementary", name="Guided demo")
    titles: list[str] = []
    while True:
        bar.get_by_role("button", name="Running").wait_for(state="detached", timeout=30_000)
        title = bar.locator("p").first.inner_text()
        if titles and title == titles[-1]:
            raise RuntimeError(f"The demo did not go on after '{title}'.")
        titles.append(title)
        if "/simulator" in page.url:
            page.get_by_role("alert").wait_for(timeout=120_000)
        page.wait_for_timeout(1000 * pause(title))
        if "/review" in page.url:  # the person's part: accept the suggestion
            page.keyboard.press("a")
            page.get_by_role("status").wait_for()
            page.wait_for_timeout(1000 * min(3.0, pause(title)))
        if bar.get_by_role("button", name="Next").count() == 0:
            return titles
        page.keyboard.press("ArrowRight")
        page.wait_for_timeout(300)


def record(port: int, out: Path, say: Callable[[str], None]) -> Path:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise SystemExit("Recording needs Playwright: pip install -r requirements-dev.txt, then playwright install chromium") from exc

    def pause(title: str) -> float:
        say(f"  {title}")
        return 9.0 if title.startswith("One empty seat") else 6.0

    out.parent.mkdir(parents=True, exist_ok=True)
    with running_app(port) as url, tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
        browser = launch(p)
        context = browser.new_context(viewport=SIZE, record_video_dir=tmp, record_video_size=SIZE, color_scheme="light")
        page = context.new_page()
        walk_tour(page, url, pause)
        video = page.video
        context.close()  # the film is only complete after this
        shutil.copyfile(video.path(), out)
        browser.close()
    return out
