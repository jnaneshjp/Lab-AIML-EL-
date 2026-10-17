"""Logging setup.

Why: package code uses ``logging`` (never ``print``) so the CLI, the GUI and the tests can each
decide where messages go. Long jobs also write a log file under ``logs/``.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

_FORMAT = "%(asctime)s %(levelname)-7s %(name)s: %(message)s"


def setup_logging(level: int | str = logging.INFO, log_file: Path | str | None = None) -> None:
    """Configure the root logger once: console always, plus an optional file."""
    root = logging.getLogger()
    root.setLevel(level)
    for handler in list(root.handlers):
        root.removeHandler(handler)
    console = logging.StreamHandler(sys.stderr)
    console.setFormatter(logging.Formatter(_FORMAT, datefmt="%H:%M:%S"))
    root.addHandler(console)
    if log_file is not None:
        Path(log_file).parent.mkdir(parents=True, exist_ok=True)
        fh = logging.FileHandler(log_file, encoding="utf-8")
        fh.setFormatter(logging.Formatter(_FORMAT))
        root.addHandler(fh)
    # Third-party libraries are chatty at INFO; keep them quieter.
    for noisy in ("PIL", "matplotlib", "ultralytics", "urllib3", "numba", "sahi"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
