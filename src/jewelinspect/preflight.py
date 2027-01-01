"""The checks behind ``python -m jewelinspect demo start``.

They answer one question before the talk: will every step of the guided demo work on this laptop, without the
internet? Each sample is really inspected. Those runs are kept as the demo's safety net (see ``Engine.recall``).
"""

from __future__ import annotations

import re
import socket
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass

from jewelinspect.config import file_sha256, get_paths
from jewelinspect.store import db
from jewelinspect.synth.demo_cases import cases_dir, load_cases

MAX_SECONDS = 3.0  # the brief's limit for one sample


@dataclass
class Check:
    name: str
    ok: bool
    detail: str


@contextmanager
def no_internet() -> Iterator[list[str]]:
    """Refuse every connection to another computer and note who asked, so a hidden download cannot go unnoticed."""
    asked: list[str] = []
    real = socket.socket.connect

    def connect(self, address):
        if self.family in (socket.AF_INET, socket.AF_INET6) and address[0] not in ("127.0.0.1", "::1", "localhost"):
            asked.append(str(address[0]))
            raise OSError("blocked by the demo check")
        return real(self, address)

    socket.socket.connect = connect
    try:
        yield asked
    finally:
        socket.socket.connect = real


def run_checks(progress: Callable[[str], None] = lambda text: None) -> Iterator[Check]:
    """One ``Check`` after the other. A failing check never stops the ones after it."""
    yield _guard("Web app", _web_app)
    yield _guard("Sample pictures", _samples)
    yield _guard("Database", _database)
    with no_internet() as asked:
        yield _guard("Models", _models)
        yield from _inspect_samples()
        yield _guard("Demo data", lambda: _demo_data(progress))
        yield _guard("Production line", lambda: _line(progress))
    yield Check("Internet", not asked, "not needed" if not asked else f"something tried to reach {', '.join(sorted(set(asked)))}")


def _guard(name: str, check: Callable[[], str]) -> Check:
    try:
        return Check(name, True, check())
    except Exception as exc:  # the presenter needs the list, not a traceback
        return Check(name, False, str(exc) or type(exc).__name__)


def _web_app() -> str:
    dist = get_paths().root / "web" / "dist"
    if not (dist / "index.html").exists():
        raise RuntimeError("web/dist is missing. Get it again with `git checkout web/dist`.")
    styles = "".join(p.read_text(encoding="utf-8") for p in dist.glob("assets/*.css"))
    page = (dist / "index.html").read_text(encoding="utf-8")
    if re.search(r"""url\(["']?(https?:)?//|@import\s+["']https?:""", styles) or re.search(r"""(src|href)=["'](https?:)?//""", page):
        raise RuntimeError("the page loads a font or a script from the internet")
    fonts = list(dist.glob("assets/*.woff2"))
    if not fonts:
        raise RuntimeError("the fonts are missing in web/dist")
    return f"built, with {len(fonts)} font files on this computer"


def _samples() -> str:
    cases = load_cases()
    changed = [c["id"] for c in cases if file_sha256(cases_dir() / c["file"]) != c["sha256"]]
    if changed:
        raise RuntimeError(f"changed files: {', '.join(changed)}. Get them again with `git checkout data/demo_cases`.")
    return f"all {len(cases)} are there and unchanged"


def _database() -> str:
    with db.connect() as con:  # a write that is taken back again
        con.execute("CREATE TABLE IF NOT EXISTS preflight (x INTEGER)")
        con.execute("DROP TABLE preflight")
    return "can be written"


def _models() -> str:
    from jewelinspect.api.app import engine, health

    warnings = health().warnings
    if warnings:
        raise RuntimeError(" ".join(warnings))
    t0 = time.perf_counter()
    engine.warm_up()
    return f"loaded in {time.perf_counter() - t0:.1f} s"


def _inspect_samples() -> Iterator[Check]:
    from jewelinspect.api.app import engine
    from jewelinspect.api.engine import decode

    for case in load_cases():
        def inspect(case: dict = case) -> str:
            t0 = time.perf_counter()
            run = engine.inspect(decode((cases_dir() / case["file"]).read_bytes()), case["design_id"], case["data_source"],
                                 image_path=case["file"], piece_id=case["id"])
            seconds = time.perf_counter() - t0
            engine.keep(case["id"], run)
            engine.runs.pop(run.result.inspection_id, None)
            if seconds > MAX_SECONDS:
                raise RuntimeError(f"{run.result.decision}, but it took {seconds:.1f} s (limit {MAX_SECONDS:.0f} s). Close other programs.")
            return f"{run.result.decision} in {seconds:.1f} s"
        yield _guard(f"Sample '{case['title']}'", inspect)


def _demo_data(progress: Callable[[str], None]) -> str:
    """Analytics and the review queue need simulated-demo rows. They are made once and then kept."""
    from jewelinspect.store.demo import SOURCE, seed_demo

    n = len(db.inspections(source=SOURCE))
    if n == 0:
        progress("Making the simulated demo data. This happens once and takes a few minutes.")
        n = seed_demo()["inspections"]
    return f"{n} simulated pieces"


# the setup that the Simulator screen and the guided demo start with (SIM_DEFAULT in web/src/lib/simulation.tsx)
DEMO_LINE = {"design": "HALO-01", "drift_slot": "H01", "drift_after": 10, "kind": "missing", "seed": 2, "pieces": 40}


def _line(progress: Callable[[str], None]) -> str:
    """Keep one real run, so a slow laptop cannot leave the presenter without an alert."""
    from jewelinspect.api.app import engine
    from jewelinspect.api.line import record_line, recorded_line
    from jewelinspect.api.models import SimSetup

    setup = SimSetup(**DEMO_LINE)
    recording = recorded_line()
    if recording is None or recording.setup != setup:
        progress("Recording the production line. This happens once and takes a few minutes on a slow laptop.")
        recording = record_line(engine, setup)
    alert = next((p for p in recording.pieces if p.alerts), None)
    found = f"alert for slot {alert.alerts[0].slot_id} at piece {alert.piece}" if alert else "no alert in this run"
    return f"one real run is kept, {found}"


def free_port(first: int) -> int:
    """The first free port from ``first`` on. An older copy of the app may still be running."""
    for port in range(first, first + 20):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise RuntimeError(f"no free port between {first} and {first + 19}")
