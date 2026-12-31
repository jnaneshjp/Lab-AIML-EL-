"""Research tab data: metrics from ``results/`` and the EDA figures.

Rule 1: nothing is typed here. A file that does not exist is listed as "not yet measured".
"""

from __future__ import annotations

import json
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
    "E9_latency": "Time per pipeline stage",
}


def results() -> m.Results:
    root = get_paths().results
    files = {}
    for path in sorted(root.glob("*.json")):
        if path.name.startswith("eda_"):  # served by /api/eda, without the absolute paths stored in the file
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and "data_source" in data:  # an unlabelled number is never shown (rule 2)
            files[path.stem] = m.ResultFile(file=f"results/{path.name}", data_source=data["data_source"], data=data)
    missing = [m.MissingResult(file=f"results/{k}.json", title=t) for k, t in EXPERIMENTS.items() if k not in files]
    return m.Results(files=files, missing=missing)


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
