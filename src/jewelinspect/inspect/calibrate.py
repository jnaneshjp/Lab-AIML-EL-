"""``calibrate``: choose REVIEW thresholds on the *validation* split (never test).

Goal (spec §7): keep the escape rate (defective piece → PASS) at or below ``escape_target`` (1%) while
sending as few pieces as possible to REVIEW. We search a small grid of uncertainty knobs:

- ``geometry_band``      — how close to a tolerance an offset/size must be to count as borderline;
- ``det_conf_band``      — detector confidences treated as ambiguous (upper end varied);
- ``stage2_margin_min``  — top-1 minus top-2 stage-2 probability below which stage-2 is unsure;
- ``anomaly_band``       — anomaly regions only just above threshold are uncertain.

Cost-efficient: each validation image is inspected ONCE; for every grid point only verification,
aggregation and the decision are re-run (``Inspector.reinspect``) with cached detections, registration,
anomaly map and stage-2 opinions. The winner is written to ``configs/policy.yaml`` → ``calibrated:`` with
the date, data source, split and validation metrics; all grid points go to ``results/calibration_<split>.json``.
"""

from __future__ import annotations

import itertools
import json
import logging
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from jewelinspect.policy import apply_overrides, load_policy

log = logging.getLogger(__name__)

GRID = {
    "uncertainty.geometry_band": [0.1, 0.2, 0.3],
    "uncertainty.det_conf_band": [[0.25, 0.4], [0.25, 0.6]],
    "uncertainty.stage2_margin_min": [0.1, 0.25],
    "uncertainty.anomaly_band": [[0.0, 0.0], [1.0, 1.5]],
}  # 24 points: each costs one cheap re-decision per image (D54)


def grid_points(grid: dict | None = None) -> list[dict]:
    g = grid or GRID
    keys = list(g)
    return [dict(zip(keys, vals)) for vals in itertools.product(*(g[k] for k in keys))]


def _policies(points: list[dict]):
    from jewelinspect.config import load_yaml
    from jewelinspect.policy import policy_path
    from jewelinspect.schemas import Policy

    raw = load_yaml(policy_path())
    raw.pop("calibrated", None)  # calibrate from the documented assumptions, not from a previous calibration
    return [Policy.model_validate(apply_overrides(raw, p)) for p in points]


def _image_decisions(args: tuple) -> dict:
    img_path, meta_path, designs_root, points = args
    from jewelinspect.inspect.batch import _inspector

    meta = json.loads(Path(meta_path).read_text(encoding="utf-8"))
    insp = _inspector(meta["design_id"], designs_root, json.dumps({}, sort_keys=True))
    pols = _policies(points)
    res, art = insp.inspect_full(img_path, data_source=meta.get("data_source", "synthetic"), piece_id=meta["piece_id"])
    if art.H is None or "front" not in art.extra:
        decisions = [res.decision] * len(points)  # registration failed / bad image: REVIEW whatever the policy
    else:
        decisions = [insp.reinspect(art, p).decision for p in pols]
    return {"image_id": meta["image_id"], "piece_id": meta["piece_id"], "gt": meta["gt_decision"],
            "decisions": decisions}


def decision_metrics(gt: list[str], pred: list[str], costs) -> dict:
    gt_a, pr = np.array(gt), np.array(pred)
    defective = gt_a != "PASS"
    good = ~defective
    review = pr == "REVIEW"
    escape = float((defective & (pr == "PASS")).sum() / max(defective.sum(), 1))
    false_reject = float((good & (pr == "REJECT")).sum() / max(good.sum(), 1))
    auto = ~review
    acc_auto = float((pr[auto] == gt_a[auto]).mean()) if auto.any() else float("nan")
    cost = 0.0
    for g, p in zip(gt_a, pr):
        if p == "REVIEW":
            cost += costs.review
        elif g != "PASS" and p == "PASS":
            cost += costs.escape
        elif g == "PASS" and p == "REJECT":
            cost += costs.false_reject
        elif g == "PASS" and p == "REWORK":
            cost += costs.false_rework
        elif g == "REJECT" and p == "REWORK":
            cost += costs.under_reject
    return {"escape_rate": escape, "false_reject_rate": false_reject, "review_rate": float(review.mean()),
            "accuracy_auto": acc_auto, "cost_per_piece": cost / max(len(pr), 1), "n": int(len(pr))}


def calibrate(dataset: Path, split: str = "val", workers: int = 3, limit: int | None = None,
              grid: dict | None = None, write: bool = True) -> dict:
    from jewelinspect.config import get_paths
    from jewelinspect.policy import write_calibrated
    from jewelinspect.synth.outputs import read_manifest

    if split.startswith("test"):
        raise ValueError("calibration must never use a test split (spec §4c)")
    dataset = Path(dataset)
    rows = [r for r in read_manifest(dataset) if r["split"] == split]
    if limit:
        rows = rows[:limit]
    points = grid_points(grid)
    args = [(str(dataset / r["path"]), str(dataset / r["meta_path"]), str(dataset / "designs"), points) for r in rows]
    t0 = time.time()
    if workers > 1 and len(args) > 4:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            out = list(ex.map(_image_decisions, args, chunksize=2))
    else:
        out = [_image_decisions(a) for a in args]
    pol = load_policy(apply_calibration=False)
    gt = [o["gt"] for o in out]
    table = []
    for i, p in enumerate(points):
        m = decision_metrics(gt, [o["decisions"][i] for o in out], pol.costs)
        table.append({"overrides": p, **m})
    target = pol.escape_target
    ok = [t for t in table if t["escape_rate"] <= target]
    if ok:
        best = min(ok, key=lambda t: (t["review_rate"], t["cost_per_piece"]))
        status = "escape target met"
    else:
        best = min(table, key=lambda t: (t["escape_rate"], t["review_rate"]))
        status = f"escape target {target:.1%} NOT met on {split}; chose the lowest escape rate"
    summary = {"data_source": "synthetic", "dataset": dataset.name, "split": split, "n_images": len(out),
               "escape_target": target, "status": status, "seconds": round(time.time() - t0, 1),
               "chosen": best, "grid": table}
    p = get_paths().results
    p.mkdir(parents=True, exist_ok=True)
    (p / f"calibration_{split}.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    if write:
        write_calibrated({"overrides": best["overrides"], "status": status, "escape_target": target,
                          "val_metrics": {k: round(v, 4) if isinstance(v, float) else v for k, v in best.items()
                                          if k != "overrides"},
                          "results_file": f"results/calibration_{split}.json"},
                         data_source="synthetic", split=split)
    return summary
