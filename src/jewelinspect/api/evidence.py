"""Research tab data: metrics from ``results/`` and the EDA figures.

Rule 1: nothing is typed here. A file that does not exist is listed as "not yet measured".
"""

from __future__ import annotations

import json
import math
import re
from pathlib import PureWindowsPath

from jewelinspect.api import models as m
from jewelinspect.config import get_paths

EDA_FILE = "eda_standard.json"
# files `evaluate --all` writes; until it has been run they are reported as missing
EXPERIMENTS = {
    "E1_detection": "Detector comparison", "E2_design_aware": "Design-aware against design-agnostic",
    "E3_misalignment": "Misalignment sensitivity", "E4_stage2": "Stage-2 classifiers on the test split",
    "E5_anomaly": "Anomaly detection", "E6_decisions": "Decisions, escapes and review rate",
    "E7_robustness": "Robustness to design, light and view", "E8_sim_to_real": "Synthetic to real photos",
    "E9_efficiency": "Time per pipeline stage",
}


def _no_nan(x):
    """A metric that cannot be computed is stored as NaN, which JSON does not know; the screen gets null."""
    if isinstance(x, dict):
        return {k: _no_nan(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_no_nan(v) for v in x]
    return None if isinstance(x, float) and not math.isfinite(x) else x


def results() -> m.Results:
    root = get_paths().results
    files = {}
    for path in sorted(root.glob("*.json")):
        if path.name.startswith("eda_"):  # served by /api/eda, without the absolute paths stored in the file
            continue
        data = _no_nan(json.loads(path.read_text(encoding="utf-8")))
        if isinstance(data, dict) and "data_source" in data:  # an unlabelled number is never shown (rule 2)
            files[path.stem] = m.ResultFile(file=f"results/{path.name}", data_source=data["data_source"], data=data)
    missing = [m.MissingResult(file=f"results/{k}.json", title=t) for k, t in EXPERIMENTS.items() if k not in files]
    return m.Results(files=files, missing=missing, experiments=_experiments(files), cleaning_test=_cleaning_test(),
                     limitations=_limitations())


def _experiments(files: dict[str, m.ResultFile]) -> list[m.Experiment]:
    """E1 to E9 with the tables of ``reports/results.md``, which ``evaluate --all`` writes from the same files."""
    report = get_paths().reports / "results.md"
    text = report.read_text(encoding="utf-8") if report.exists() else ""
    out = []
    for key, title in EXPERIMENTS.items():
        found = files.get(key)
        section = re.search(rf"^## {key[:2]} — .*?\n(.*?)(?=^## |\Z)", text, flags=re.M | re.S)
        figure = "E9_latency.png" if key.startswith("E9") else f"{key}.png"
        status = found.data.get("status") if found else None  # such as "pending real data" for E8
        out.append(m.Experiment(
            key=key, title=title, file=f"results/{key}.json", status=status,
            measured=found is not None and not str(status).startswith(("pending", "no ")),
            data_source=found.data_source if found else None,
            tables=_tables(section[1]) if found and section else [],  # a report without its file is not shown
            figure_url=f"/api/eda/figures/{figure}" if found and (get_paths().figures / figure).exists() else None))
    return out


def _tables(text: str) -> list[m.ResultTable]:
    """The Markdown tables in a piece of text."""
    tables = []
    for block in re.findall(r"(?:^\|.*\|[ ]*\n?)+", text, flags=re.M):
        rows = [[c.strip() for c in line.strip().strip("|").split("|")] for line in block.strip().splitlines()]
        tables.append(m.ResultTable(header=rows[0], rows=rows[2:]))  # the second line only holds dashes
    return tables


def _cleaning_test() -> m.SelfTest | None:
    report = get_paths().reports / "cleaning_report.md"
    found = re.search(r"(\d+) of (\d+) injected faults were caught; false drops: (\d+)",
                      report.read_text(encoding="utf-8") if report.exists() else "")
    return m.SelfTest(file="reports/cleaning_report.md", caught=found[1], injected=found[2], false_drops=found[3]) if found else None


def _limitations() -> list[m.Limitation]:
    """``docs/LIMITATIONS.md``: a heading, a paragraph and a line that starts with "Next:" for each limit."""
    path = get_paths().docs / "LIMITATIONS.md"
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    found = re.findall(r"^## (.+?)\n+(.+?)\n+Next: (.+?)(?=\n\n|\Z)", text, flags=re.M | re.S)
    return [m.Limitation(title=a, text=" ".join(b.split()), next_step=" ".join(c.split())) for a, b, c in found]


def eda() -> m.Eda | None:
    path = get_paths().results / EDA_FILE
    if not path.exists():
        return None
    d = json.loads(path.read_text(encoding="utf-8"))
    figures = []
    for f in d["figures"]:
        name = PureWindowsPath(f["path"]).name  # the file was written on Windows; keep only the file name
        if (get_paths().figures / name).exists():
            figures.append(m.EdaFigure(key=f["key"], section=f["section"], insight=f["insight"],
                                       image_url=f"/api/eda/figures/{name}"))
    return m.Eda(file=f"results/{EDA_FILE}", data_source=d["data_source"], dataset=d["dataset"], n_images=d["n_images"],
                 figures=figures, tests=d["tests"], decisions=_decisions())


def _decisions() -> list[m.EdaDecision]:
    """The "Insight → decision" table of the generated report (it is not in the JSON file)."""
    report = get_paths().reports / "eda_summary.md"
    if not report.exists():
        return []
    section = report.read_text(encoding="utf-8").split("## Insight → decision")[-1]
    rows = re.findall(r"^\| (.+?) \| (.+?) \|$", section, flags=re.M)
    return [m.EdaDecision(insight=a, decision=b) for a, b in rows[1:]]  # the first row is the header
