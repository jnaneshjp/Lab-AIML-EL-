"""Metrics used by the experiments (spec §8), written out so they can be explained in a viva.

- Detection: IoU matching, COCO-style 101-point average precision, mAP@0.5 and mAP@0.5:0.95, recall by size bin.
- Classification: per-class precision/recall/F1, macro-F1, confusion matrices.
- Anomaly: AUROC (image and pixel), AUPRO up to FPR 0.3 (per-region overlap, as defined for MVTec AD).
- Decisions: escape, false-reject, review rate, accuracy on auto-decided pieces, cost-weighted error.
- Uncertainty of every number: 95% bootstrap CIs that resample *pieces* (all captures of a piece together).
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
import pandas as pd

SIZE_BINS = [0, 12, 24, 48, 1e9]
SIZE_LABELS = ["<12", "12-24", "24-48", ">48"]


# ------------------------------------------------------------------------------------------------
# Detection
# ------------------------------------------------------------------------------------------------
def iou_matrix(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    if len(a) == 0 or len(b) == 0:
        return np.zeros((len(a), len(b)))
    x1 = np.maximum(a[:, None, 0], b[None, :, 0])
    y1 = np.maximum(a[:, None, 1], b[None, :, 1])
    x2 = np.minimum(a[:, None, 2], b[None, :, 2])
    y2 = np.minimum(a[:, None, 3], b[None, :, 3])
    inter = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
    aa = (a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1])
    bb = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
    return inter / np.maximum(aa[:, None] + bb[None, :] - inter, 1e-9)


def match_image(pred_boxes: np.ndarray, pred_conf: np.ndarray, gt_boxes: np.ndarray, thr: float) -> tuple[np.ndarray, np.ndarray]:
    """Greedy matching by confidence. Returns (tp flag per prediction, matched flag per GT)."""
    order = np.argsort(-pred_conf)
    tp = np.zeros(len(pred_boxes), bool)
    used = np.zeros(len(gt_boxes), bool)
    if len(gt_boxes) and len(pred_boxes):
        iou = iou_matrix(pred_boxes, gt_boxes)
        for i in order:
            cand = np.where(~used & (iou[i] >= thr))[0]
            if len(cand):
                j = cand[np.argmax(iou[i, cand])]
                used[j] = True
                tp[i] = True
    return tp, used


def average_precision(conf: np.ndarray, tp: np.ndarray, n_gt: int) -> float:
    """COCO 101-point interpolated AP from all predictions of one class."""
    if n_gt == 0:
        return float("nan")
    if len(conf) == 0:
        return 0.0
    o = np.argsort(-conf)
    tpc = np.cumsum(tp[o])
    fpc = np.cumsum(~tp[o])
    rec = tpc / n_gt
    prec = tpc / np.maximum(tpc + fpc, 1e-9)
    prec = np.maximum.accumulate(prec[::-1])[::-1]
    rs = np.linspace(0, 1, 101)
    idx = np.searchsorted(rec, rs, side="left")
    return float(np.mean([prec[i] if i < len(prec) else 0.0 for i in idx]))


def detection_metrics(images: list[dict], classes: tuple[str, ...], conf_thr: float = 0.25,
                      size_key: str = "size640") -> dict:
    """``images``: [{"preds": [(cls, (x1,y1,x2,y2), conf)], "gts": [(cls, box, size640)]}]."""
    out = {"per_class": {}}
    ious = np.round(np.arange(0.5, 0.96, 0.05), 2)
    aps50, aps5095 = [], []
    for c in classes:
        n_gt = sum(sum(1 for g in im["gts"] if g[0] == c) for im in images)
        ap_t = []
        for t in ious:
            confs, tps = [], []
            for im in images:
                pb = np.array([p[1] for p in im["preds"] if p[0] == c], float).reshape(-1, 4)
                pc = np.array([p[2] for p in im["preds"] if p[0] == c], float)
                gb = np.array([g[1] for g in im["gts"] if g[0] == c], float).reshape(-1, 4)
                tp, _ = match_image(pb, pc, gb, t)
                confs.append(pc)
                tps.append(tp)
            ap_t.append(average_precision(np.concatenate(confs) if confs else np.zeros(0),
                                          np.concatenate(tps) if tps else np.zeros(0, bool), n_gt))
        # P/R at the operating threshold, IoU 0.5
        tp_n = fp_n = 0
        for im in images:
            pb = np.array([p[1] for p in im["preds"] if p[0] == c and p[2] >= conf_thr], float).reshape(-1, 4)
            pc = np.array([p[2] for p in im["preds"] if p[0] == c and p[2] >= conf_thr], float)
            gb = np.array([g[1] for g in im["gts"] if g[0] == c], float).reshape(-1, 4)
            tp, _ = match_image(pb, pc, gb, 0.5)
            tp_n += int(tp.sum())
            fp_n += int((~tp).sum())
        out["per_class"][c] = {"n_gt": int(n_gt), "AP50": ap_t[0], "AP50_95": float(np.nanmean(ap_t)) if n_gt else float("nan"),
                               "precision": tp_n / max(tp_n + fp_n, 1) if (tp_n + fp_n) else float("nan"),
                               "recall": tp_n / n_gt if n_gt else float("nan")}
        if n_gt:
            aps50.append(ap_t[0])
            aps5095.append(float(np.nanmean(ap_t)))
    out["mAP50"] = float(np.mean(aps50)) if aps50 else float("nan")
    out["mAP50_95"] = float(np.mean(aps5095)) if aps5095 else float("nan")
    # recall of stones by size bin (IoU 0.5, conf >= thr)
    hits = {b: [0, 0] for b in SIZE_LABELS}
    for im in images:
        gts = [g for g in im["gts"] if g[0] == "stone"]
        if not gts:
            continue
        pb = np.array([p[1] for p in im["preds"] if p[0] == "stone" and p[2] >= conf_thr], float).reshape(-1, 4)
        pc = np.array([p[2] for p in im["preds"] if p[0] == "stone" and p[2] >= conf_thr], float)
        gb = np.array([g[1] for g in gts], float).reshape(-1, 4)
        _, used = match_image(pb, pc, gb, 0.5)
        for g, u in zip(gts, used):
            b = SIZE_LABELS[int(np.digitize(g[2], SIZE_BINS[1:-1]))]
            hits[b][0] += int(u)
            hits[b][1] += 1
    out["stone_recall_by_size"] = {b: {"recall": h[0] / h[1] if h[1] else float("nan"), "n": h[1]} for b, h in hits.items()}
    return out


# ------------------------------------------------------------------------------------------------
# Classification
# ------------------------------------------------------------------------------------------------
def prf(y_true: list, y_pred: list, labels: list[str]) -> dict:
    yt, yp = np.array(y_true, dtype=object), np.array(y_pred, dtype=object)
    per = {}
    f1s = []
    for c in labels:
        tp = int(((yt == c) & (yp == c)).sum())
        fp = int(((yt != c) & (yp == c)).sum())
        fn = int(((yt == c) & (yp != c)).sum())
        p = tp / (tp + fp) if tp + fp else float("nan")
        r = tp / (tp + fn) if tp + fn else float("nan")
        f = 2 * p * r / (p + r) if tp and (p + r) else (0.0 if (tp + fn) else float("nan"))
        per[c] = {"precision": p, "recall": r, "f1": f, "support": tp + fn}
        if tp + fn:
            f1s.append(f)
    return {"per_class": per, "macro_f1": float(np.mean(f1s)) if f1s else float("nan"),
            "accuracy": float((yt == yp).mean()) if len(yt) else float("nan")}


def confusion(y_true: list, y_pred: list, rows: list[str], cols: list[str]) -> list[list[int]]:
    return [[int(sum(1 for a, b in zip(y_true, y_pred) if a == r and b == c)) for c in cols] for r in rows]


# ------------------------------------------------------------------------------------------------
# Anomaly
# ------------------------------------------------------------------------------------------------
def auroc(scores: np.ndarray, labels: np.ndarray) -> float:
    from sklearn.metrics import roc_auc_score

    labels = np.asarray(labels).astype(int)
    if labels.min() == labels.max():
        return float("nan")
    return float(roc_auc_score(labels, scores))


def aupro(maps: list[np.ndarray], masks: list[np.ndarray], valid: list[np.ndarray], fpr_limit: float = 0.3,
          n_thr: int = 60) -> float:
    """Area under the per-region-overlap curve up to ``fpr_limit``, normalised to [0, 1] (MVTec AD).

    For each threshold: PRO = mean over all ground-truth connected regions of (predicted ∩ region) / region;
    FPR = false-positive pixels / negative pixels (only inside ``valid``)."""
    import cv2

    regions = []
    for i, m in enumerate(masks):
        n, lab = cv2.connectedComponents(m.astype(np.uint8))
        for k in range(1, n):
            regions.append((i, lab == k))
    if not regions:
        return float("nan")
    allv = np.concatenate([mp[v] for mp, v in zip(maps, valid)])
    thrs = np.quantile(allv, np.linspace(0.5, 0.9999, n_thr))[::-1]
    neg = sum(int((v & ~m.astype(bool)).sum()) for v, m in zip(valid, masks))
    fprs, pros = [0.0], [0.0]
    for t in thrs:
        fp = sum(int(((mp >= t) & v & ~m.astype(bool)).sum()) for mp, v, m in zip(maps, valid, masks))
        fpr = fp / max(neg, 1)
        pro = float(np.mean([(maps[i][r] >= t).mean() for i, r in regions]))
        fprs.append(fpr)
        pros.append(pro)
        if fpr > fpr_limit:
            break
    f, p = np.array(fprs), np.array(pros)
    if f[-1] > fpr_limit:  # interpolate the last segment to exactly fpr_limit
        p[-1] = p[-2] + (p[-1] - p[-2]) * (fpr_limit - f[-2]) / max(f[-1] - f[-2], 1e-12)
        f[-1] = fpr_limit
    return float(np.trapezoid(p, f) / fpr_limit)


# ------------------------------------------------------------------------------------------------
# Decisions
# ------------------------------------------------------------------------------------------------
def decision_metrics(gt: list[str], pred: list[str], costs) -> dict:
    gt_a, pr = np.array(gt, dtype=object), np.array(pred, dtype=object)
    defective = gt_a != "PASS"
    good = ~defective
    review = pr == "REVIEW"
    auto = ~review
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
    m = prf(list(gt_a), list(pr), ["PASS", "REWORK", "REJECT"])
    return {"n": int(len(pr)), "escape_rate": float((defective & (pr == "PASS")).sum() / max(defective.sum(), 1)),
            "false_reject_rate": float((good & (pr == "REJECT")).sum() / max(good.sum(), 1)),
            "false_alarm_rate": float((good & np.isin(pr, ["REWORK", "REJECT"])).sum() / max(good.sum(), 1)),
            "review_rate": float(review.mean()) if len(pr) else float("nan"),
            "accuracy_auto": float((pr[auto] == gt_a[auto]).mean()) if auto.any() else float("nan"),
            "accuracy_all": float((pr == gt_a).mean()) if len(pr) else float("nan"),
            "macro_f1": m["macro_f1"], "cost_per_piece": cost / max(len(pr), 1)}


# ------------------------------------------------------------------------------------------------
# Bootstrap over pieces
# ------------------------------------------------------------------------------------------------
def bootstrap_ci(df: pd.DataFrame, fn: Callable[[pd.DataFrame], float], group: str = "piece_id", n: int = 500,
                 seed: int = 0, alpha: float = 0.05) -> tuple[float, float, float]:
    """(point estimate, lower, upper): resample whole pieces with replacement, recompute ``fn``."""
    point = float(fn(df))
    if df.empty or group not in df:
        return point, float("nan"), float("nan")
    rng = np.random.default_rng(seed)
    groups = {k: g for k, g in df.groupby(group)}
    keys = list(groups)
    vals = []
    for _ in range(n):
        pick = rng.choice(len(keys), len(keys), replace=True)
        sample = pd.concat([groups[keys[i]] for i in pick], ignore_index=True)
        try:
            v = float(fn(sample))
        except (ZeroDivisionError, ValueError):
            v = float("nan")
        if np.isfinite(v):
            vals.append(v)
    if not vals:
        return point, float("nan"), float("nan")
    lo, hi = np.quantile(vals, [alpha / 2, 1 - alpha / 2])
    return point, float(lo), float(hi)


def fmt_ci(t: tuple[float, float, float], pct: bool = True, nd: int = 1) -> str:
    p, lo, hi = t
    if not np.isfinite(p):
        return "n/a"
    if pct:
        return f"{100 * p:.{nd}f}% [{100 * lo:.{nd}f}, {100 * hi:.{nd}f}]" if np.isfinite(lo) else f"{100 * p:.{nd}f}%"
    return f"{p:.3f} [{lo:.3f}, {hi:.3f}]" if np.isfinite(lo) else f"{p:.3f}"


def cache_tp50(images: list[dict], classes: tuple[str, ...]) -> list[dict]:
    """Per image and class: (confidences, TP flags at IoU 0.5, number of GT boxes). Matching is per image, so it is
    done once; a bootstrap then only re-concatenates these arrays (fast)."""
    out = []
    for im in images:
        rec = {}
        for c in classes:
            pb = np.array([p[1] for p in im["preds"] if p[0] == c], float).reshape(-1, 4)
            pc = np.array([p[2] for p in im["preds"] if p[0] == c], float)
            gb = np.array([g[1] for g in im["gts"] if g[0] == c], float).reshape(-1, 4)
            tp, _ = match_image(pb, pc, gb, 0.5)
            rec[c] = (pc, tp, len(gb))
        out.append(rec)
    return out


def map50_cached(cached: list[dict], classes: tuple[str, ...]) -> float:
    aps = []
    for c in classes:
        n_gt = sum(r[c][2] for r in cached)
        if n_gt == 0:
            continue
        conf = np.concatenate([r[c][0] for r in cached]) if cached else np.zeros(0)
        tp = np.concatenate([r[c][1] for r in cached]) if cached else np.zeros(0, bool)
        aps.append(average_precision(conf, tp, n_gt))
    return float(np.mean(aps)) if aps else float("nan")
