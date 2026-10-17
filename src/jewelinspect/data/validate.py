"""Dataset validators: integrity, labels, metadata, spec consistency and leakage.

Why: a single wrong label file or a piece that leaks from train into test silently inflates every
metric we report. These checks run on any dataset folder with the JewelSynth layout (synthetic or
imported real data) and report problems without changing anything (``data clean`` fixes/flags).
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from pathlib import Path

from jewelinspect.data.splits import leakage_report
from jewelinspect.designs.spec_io import load_spec, validate_spec
from jewelinspect.schemas import DET_CLASSES

REQUIRED_META = ["image_id", "split", "design_id", "piece_id", "lighting", "view_bin", "slots", "defects",
                 "gt_decision", "data_source"]


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_label_file(path: Path) -> list[str]:
    """Problems in one YOLO label file (class ids, normalised coordinates, positive sizes, duplicates)."""
    problems = []
    seen = set()
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        parts = line.split()
        if len(parts) != 5:
            problems.append(f"{path.name}:{i} expected 5 fields")
            continue
        try:
            c = int(parts[0])
            cx, cy, w, h = map(float, parts[1:])
        except ValueError:
            problems.append(f"{path.name}:{i} non-numeric")
            continue
        if not 0 <= c < len(DET_CLASSES):
            problems.append(f"{path.name}:{i} class id {c} out of range")
        if w <= 0 or h <= 0:
            problems.append(f"{path.name}:{i} zero/negative box size")
        if not (0 <= cx - w / 2 + 1e-6 and cx + w / 2 <= 1 + 1e-6 and 0 <= cy - h / 2 + 1e-6 and cy + h / 2 <= 1 + 1e-6):
            problems.append(f"{path.name}:{i} box outside image")
        key = (c, round(cx, 4), round(cy, 4), round(w, 4), round(h, 4))
        if key in seen:
            problems.append(f"{path.name}:{i} duplicate box")
        seen.add(key)
    return problems


def validate_dataset(dataset: Path, check_hashes: bool = True) -> dict:
    """Run all validators. Returns {check_name: {"checked": n, "failed": [...]}}."""
    from jewelinspect.synth.outputs import read_manifest

    dataset = Path(dataset)
    rows = read_manifest(dataset)
    report: dict[str, dict] = defaultdict(lambda: {"checked": 0, "failed": []})

    def add(name: str, ok: bool, msg: str = "") -> None:
        report[name]["checked"] += 1
        if not ok:
            report[name]["failed"].append(msg)

    designs_dir = dataset / "designs"
    specs = {}
    for d in sorted({r["design"] for r in rows}):
        try:
            spec = load_spec(d, designs_dir)
            errs = validate_spec(spec)
            add("design_specs", not errs, f"{d}: {errs}")
            specs[d] = spec
            add("golden_images", (designs_dir / d / "golden_L1.jpg").exists(), f"{d}: golden image missing")
        except FileNotFoundError as exc:
            add("design_specs", False, str(exc))
    for r in rows:
        for key in ("path", "label_path", "mask_path", "meta_path"):
            p = dataset / r[key]
            add("files_exist", p.exists(), f"missing {r[key]}")
        if check_hashes:
            for key, hkey in (("path", "sha256"), ("label_path", "label_sha256"), ("mask_path", "mask_sha256"),
                              ("meta_path", "meta_sha256")):
                p = dataset / r[key]
                if p.exists():
                    add("sha256_matches_manifest", _sha(p) == r[hkey], f"hash mismatch {r[key]}")
        lp = dataset / r["label_path"]
        if lp.exists():
            probs = check_label_file(lp)
            add("label_format", not probs, "; ".join(probs[:3]))
        mp = dataset / r["meta_path"]
        if not mp.exists():
            continue
        meta = json.loads(mp.read_text(encoding="utf-8"))
        missing = [k for k in REQUIRED_META if k not in meta]
        add("metadata_complete", not missing, f"{r['image_id']}: missing {missing}")
        spec = specs.get(meta.get("design_id"))
        if spec is not None:
            slot_ids = {s["slot_id"] for s in meta["slots"]}
            add("every_slot_has_status", slot_ids == {s.slot_id for s in spec.slots}
                and all(s.get("status") for s in meta["slots"]), f"{r['image_id']}: slot statuses incomplete")
            present = sum(s["present"] for s in meta["slots"])
            visible_stones = sum(1 for lab in meta.get("labels", []) if lab["cls"] == "stone")
            n_stone_boxes = (sum(1 for line in lp.read_text(encoding="utf-8").splitlines() if line.split()[0] == "0")
                             if lp.exists() else int(r["n_stone"]))
            add("stone_boxes_match_present_stones", n_stone_boxes == visible_stones,
                f"{r['image_id']}: {n_stone_boxes} stone boxes vs {visible_stones} visible stones")
            if not meta["defects"]:
                add("defect_free_has_spec_count", present == spec.expected_count and n_stone_boxes == spec.expected_count,
                    f"{r['image_id']}: defect-free but {n_stone_boxes}/{spec.expected_count} stones")
    leak = leakage_report(rows)
    for name, failures in leak.items():
        report[name]["checked"] += 1
        report[name]["failed"].extend(failures)
    return {k: dict(v) for k, v in report.items()}


def summarise(report: dict) -> tuple[int, int]:
    checked = sum(v["checked"] for v in report.values())
    failed = sum(len(v["failed"]) for v in report.values())
    return checked, failed
