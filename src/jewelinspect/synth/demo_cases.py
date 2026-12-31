"""The committed sample gallery in ``data/demo_cases/`` (made by ``python -m jewelinspect demo cases``).

Each picture has exactly one thing built into it. ``cases.json`` records what that was and what the inspection
policy says about it. It never stores what the pipeline answered: the app must run the pipeline to find out.
The files are committed, so every laptop shows the same pixels.
"""

from __future__ import annotations

import json
from pathlib import Path

import cv2

from jewelinspect.config import file_sha256, get_paths

DESIGN = "HALO-01"
# order = keys 1 to 9 in the demo; the tenth case is only in the gallery
TITLES = {
    "pass": "Defect-free",
    "missing_centre": "Missing centre stone",
    "missing_accent": "Missing accent stone",
    "misaligned": "Misaligned centre stone",
    "wrong_colour": "Wrong stone colour",
    "glare": "Harsh glare",
    "scratch": "Scratch on the metal",
    "dent": "Dent in the metal",
    "missing_centre_prong": "Missing centre stone and bent prong",
    "all_missing": "All stones missing",
}


def cases_dir() -> Path:
    return get_paths().data / "demo_cases"


def write_cases(out: Path | None = None) -> list[dict]:
    from jewelinspect.synth.cases import make_case

    out = out or cases_dir()
    out.mkdir(parents=True, exist_ok=True)
    index = []
    for case_id, title in TITLES.items():
        img, gt = make_case(case_id, DESIGN)
        path = out / f"{case_id}.png"  # PNG: the pipeline must see exactly the rendered pixels
        path.write_bytes(cv2.imencode(".png", img, [cv2.IMWRITE_PNG_COMPRESSION, 9])[1].tobytes())
        index.append({"id": case_id, "title": title, "design_id": DESIGN, "file": path.name,
                      "sha256": file_sha256(path), "data_source": "synthetic",
                      "built_in_defects": [d["type"] for d in gt["defects"]], "policy_decision": gt["gt_decision"]})
    (out / "cases.json").write_text(json.dumps(index, indent=1), encoding="utf-8")
    return index


def load_cases() -> list[dict]:
    path = cases_dir() / "cases.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
