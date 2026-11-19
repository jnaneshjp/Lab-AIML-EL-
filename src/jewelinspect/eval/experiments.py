"""Experiments E1–E9 + ablations (spec §8). One function per experiment → one results file + one figure/table.

``evaluate_all`` regenerates everything: batch runs (or re-uses them), every experiment, ``reports/results.md``,
``reports/error_analysis.md`` and ``paper/tables/*.tex``. Every table states its data source (synthetic) and
every headline number carries a 95% bootstrap CI that resamples *pieces*.

Ground-truth decisions on synthetic data are the policy applied to the injected defects, so decision metrics
measure how detection errors propagate into decisions — not the policy's own quality.
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from jewelinspect.eval.metrics import (  # noqa: E402
    SIZE_BINS,
    SIZE_LABELS,
    bootstrap_ci,
    confusion,
    decision_metrics,
    detection_metrics,
    prf,
)

log = logging.getLogger(__name__)
SOURCE = "synthetic"
STATUSES = ["ok", "missing", "misaligned", "tilted", "wrong_stone", "prong_defect"]


@dataclass
class EvalCtx:
    mode: str
    dataset: Path
    results: Path
    figures: Path
    tables: Path
    reports: Path
    workers: int = 3
    limit: int | None = None
    n_boot: int = 500
    reuse: bool = True
    out: dict = field(default_factory=dict)
    done: set = field(default_factory=set)  # runs already (re)computed in this invocation

    def save(self, name: str, obj: dict) -> Path:
        self.results.mkdir(parents=True, exist_ok=True)
        p = self.results / f"{name}.json"
        p.write_text(json.dumps(obj, indent=1, default=_json_default), encoding="utf-8")
        self.out[name] = obj
        return p

    def fig(self, name: str) -> Path:
        self.figures.mkdir(parents=True, exist_ok=True)
        return self.figures / f"{name}.png"


def _json_default(o):
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.ndarray,)):
        return o.tolist()
    return str(o)


def _policy():
    from jewelinspect.policy import load_policy

    return load_policy()


# ------------------------------------------------------------------------------------------------
# Runs
# ------------------------------------------------------------------------------------------------
def get_run(ctx: EvalCtx, variant: str, splits: list[str]) -> pd.DataFrame:
    from jewelinspect.inspect.batch import load_run, run_variant

    tag = "" if ctx.mode != "quick" else "__quick"
    key = (variant, tuple(splits))
    if ctx.reuse or key in ctx.done:
        df = load_run(ctx.dataset.name, variant, splits, tag)
        if df is not None:
            return df
    ctx.done.add(key)
    return run_variant(ctx.dataset, splits, variant, workers=ctx.workers, limit=ctx.limit, tag=tag)


def _slots(df: pd.DataFrame) -> pd.DataFrame:
    """One row per (image, slot): prediction joined with ground truth."""
    rows = []
    for r in df.itertuples():
        if not isinstance(getattr(r, "slots", None), str):
            continue
        gt = {g["slot_id"]: g for g in json.loads(r.gt_slots)}
        for s in json.loads(r.slots):
            g = gt.get(s[0], {})
            rows.append({"image_id": r.image_id, "piece_id": r.piece_id, "design": r.design, "split": r.split,
                         "lighting": r.lighting, "view_bin": r.view_bin, "slot_id": s[0], "role": s[1],
                         "pred": s[2], "uncertain": s[3], "alt": s[4], "offset_norm": s[5], "diam_ratio": s[6],
                         "glare": s[7], "det_conf": s[8], "gt": g.get("status"), "gt_offset_norm": g.get("offset_norm"),
                         "gt_hard_negative": g.get("hard_negative", ""), "true_d": g.get("true_diameter_px"),
                         "reg_err_frac": r.reg_err_frac})
    return pd.DataFrame(rows)


def _norm_pred(s: str) -> str:
    return "missing" if s == "unverified" else s


# ------------------------------------------------------------------------------------------------
# E1 — detection
# ------------------------------------------------------------------------------------------------
def _detectors(ctx: EvalCtx) -> list[tuple[str, object]]:
    from jewelinspect.config import get_paths
    from jewelinspect.inspect.pipeline import ClassicalDetector
    from jewelinspect.models.detector import YoloDetector, resolve_model_path

    out: list[tuple[str, object]] = []
    for m in ("yolo26n", "yolo11n"):
        f = get_paths().results / f"train_detector_{m}_standard.json"
        w = resolve_model_path(json.loads(f.read_text(encoding="utf-8"))["weights"]) if f.exists() else None
        if w is None:
            w = resolve_model_path(f"models/detector/{m}_quick/weights/best.pt")
        if w is None:
            continue
        # AP is computed over boxes with conf >= 0.05 (a lower floor only adds near-zero-precision boxes)
        out.append((m, YoloDetector(w, conf=0.05, name=m)))
        out.append((f"{m}+SAHI", YoloDetector(w, conf=0.05, sahi=True, name=m)))
    out.append(("classical", ClassicalDetector()))
    return out


def e1_detection(ctx: EvalCtx) -> dict:
    import cv2

    from jewelinspect.designs.spec_io import load_spec
    from jewelinspect.schemas import DET_CLASSES
    from jewelinspect.synth.outputs import read_manifest

    splits = ["test", "test_unseen_design"]
    man = [r for r in read_manifest(ctx.dataset) if r["split"] in splits]
    if ctx.limit:
        man = man[: ctx.limit * 2]
    metas = {r["image_id"]: json.loads((ctx.dataset / r["meta_path"]).read_text(encoding="utf-8")) for r in man}
    specs = {}
    res: dict = {"data_source": SOURCE, "dataset": ctx.dataset.name, "iou_match": 0.5, "conf_for_PR": 0.25,
                 "conf_floor_for_AP": 0.05,
                 "size_bins_px_at_640": SIZE_LABELS, "detectors": {}}
    rows = []
    for name, det in _detectors(ctx):
        per_split: dict = {}
        for sp in splits:
            ims, times, pieces = [], [], []
            for r in [m for m in man if m["split"] == sp]:
                meta = metas[r["image_id"]]
                img = cv2.imread(str(ctx.dataset / r["path"]))
                W = img.shape[1]
                if meta["design_id"] not in specs:
                    specs[meta["design_id"]] = load_spec(meta["design_id"], ctx.dataset / "designs")
                t0 = time.perf_counter()
                dets = det.detect(img, specs[meta["design_id"]], None)
                times.append(time.perf_counter() - t0)
                preds = [(d.cls, d.bbox, d.conf) for d in dets]
                gts = [(g["cls"], tuple(g["bbox"]), max(g["bbox"][2] - g["bbox"][0], g["bbox"][3] - g["bbox"][1]) * 640.0 / W)
                       for g in meta.get("labels", [])]
                ims.append({"preds": preds, "gts": gts})
                pieces.append(meta["piece_id"])
            if not ims:
                continue
            m = detection_metrics(ims, DET_CLASSES)
            idx = pd.DataFrame({"i": range(len(ims)), "piece_id": pieces})
            from jewelinspect.eval.metrics import cache_tp50, map50_cached

            cached = cache_tp50(ims, ("stone", "empty_setting"))
            ci = bootstrap_ci(idx, lambda d, cached=cached: map50_cached([cached[i] for i in d["i"]],
                                                                        ("stone", "empty_setting")),
                              n=max(100, ctx.n_boot // 2))
            m["mAP50_stone_empty_ci"] = ci
            m["ms_per_image"] = float(1000 * np.median(times))
            m["n_images"] = len(ims)
            per_split[sp] = m
            rows.append({"detector": name, "split": sp, "n_images": len(ims), "mAP50": m["mAP50"], "mAP50_95": m["mAP50_95"],
                         **{f"AP50_{c}": m["per_class"][c]["AP50"] for c in DET_CLASSES},
                         **{f"R_stone_{b}": m["stone_recall_by_size"][b]["recall"] for b in SIZE_LABELS},
                         "ms_per_image": m["ms_per_image"]})
        res["detectors"][name] = per_split
    df = pd.DataFrame(rows)
    df.to_csv(ctx.results / "E1_detection.csv", index=False)
    # figure: stone recall by size bin, per detector and split
    fig, axes = plt.subplots(1, 2, figsize=(14, 4.5), sharey=True)
    for ax, sp in zip(axes, splits):
        d = df[df["split"] == sp]
        x = np.arange(len(SIZE_LABELS))
        w = 0.8 / max(len(d), 1)
        for i, r in enumerate(d.to_dict("records")):
            ax.bar(x + i * w - 0.4 + w / 2, [r[f"R_stone_{b}"] for b in SIZE_LABELS], w, label=r["detector"])
        ax.set_xticks(x, [f"{b} px" for b in SIZE_LABELS])
        ax.set_title(sp)
        ax.set_ylim(0, 1.05)
        ax.set_ylabel("stone recall (IoU 0.5, conf ≥ 0.25)")
    axes[0].legend(fontsize=8)
    fig.suptitle(f"E1 — stone recall by size (box side at 640 px) — data: {SOURCE}")
    fig.tight_layout()
    fig.savefig(ctx.fig("E1_detection"), dpi=110)
    plt.close(fig)
    ctx.save("E1_detection", res)
    return res


# ------------------------------------------------------------------------------------------------
# E2 — design-aware vs design-agnostic (headline)
# ------------------------------------------------------------------------------------------------
def _piece_flags(df: pd.DataFrame, aware: bool) -> pd.DataFrame:
    out = df[["image_id", "piece_id", "split", "design", "gt_missing", "gt_misaligned"]].copy()
    if aware:
        miss, miss_strict, mis = [], [], []
        for s in df["slots"]:
            sl = json.loads(s) if isinstance(s, str) else []
            miss.append(any(x[2] in ("missing", "unverified") for x in sl))
            miss_strict.append(any(x[2] == "missing" for x in sl))
            mis.append(any(x[2] == "misaligned" for x in sl))
        out["pred_missing"], out["pred_missing_strict"], out["pred_misaligned"] = miss, miss_strict, mis
    else:
        out["pred_missing"] = df["found_count"] < df["expected_count"]
        out["pred_missing_strict"] = out["pred_missing"]
        out["pred_misaligned"] = False
    out["gt_has_missing"] = out["gt_missing"] > 0
    out["gt_has_misaligned"] = out["gt_misaligned"] > 0
    out["found_count"] = df["found_count"].to_numpy()
    out["gt_present"] = df["expected_count"].to_numpy() - df["gt_missing"].to_numpy()
    return out


def _rp(d: pd.DataFrame, gt: str, pred: str) -> dict:
    tp = int((d[gt] & d[pred]).sum())
    fp = int((~d[gt] & d[pred]).sum())
    fn = int((d[gt] & ~d[pred]).sum())
    p = tp / (tp + fp) if tp + fp else float("nan")
    r = tp / (tp + fn) if tp + fn else float("nan")
    return {"precision": p, "recall": r, "f1": 2 * p * r / (p + r) if tp else 0.0, "tp": tp, "fp": fp, "fn": fn}


def e2_design_aware(ctx: EvalCtx) -> dict:
    res: dict = {"data_source": SOURCE, "splits": {}, "note": "piece-level = per image (one capture of a piece)"}
    for sp in ["test", "test_unseen_design"]:
        aware = get_run(ctx, "full", [sp])
        agn = get_run(ctx, "agnostic", [sp])
        fa, fg = _piece_flags(aware, True), _piece_flags(agn, False)
        out = {}
        for name, f in (("design_aware", fa), ("design_agnostic", fg)):
            mm = _rp(f, "gt_has_missing", "pred_missing")
            ci_r = bootstrap_ci(f, lambda d: _rp(d, "gt_has_missing", "pred_missing")["recall"], n=ctx.n_boot)
            ci_p = bootstrap_ci(f, lambda d: _rp(d, "gt_has_missing", "pred_missing")["precision"], n=ctx.n_boot)
            exact = (f["found_count"] == f["gt_present"]).mean()
            out[name] = {"missing_piece": mm, "missing_recall_ci": ci_r, "missing_precision_ci": ci_p,
                         "misaligned_piece": _rp(f, "gt_has_misaligned", "pred_misaligned") if name == "design_aware"
                         else "not applicable: no positions without a design reference",
                         "count_exact_match": float(exact),
                         "count_exact_match_ci": bootstrap_ci(f, lambda d: float((d["found_count"] == d["gt_present"]).mean()), n=ctx.n_boot),
                         "count_mae": float((f["found_count"] - f["gt_present"]).abs().mean())}
            if name == "design_aware":
                out[name]["missing_piece_strict"] = _rp(f, "gt_has_missing", "pred_missing_strict")
        # slot level (design-aware only) + recall of missing stones by stone size
        sl = _slots(aware)
        if len(sl):
            sl["pred_n"] = sl["pred"].map(_norm_pred)
            out["design_aware"]["slot_level"] = prf(list(sl["gt"]), list(sl["pred_n"]), STATUSES)
            out["design_aware"]["slot_macro_f1_ci"] = bootstrap_ci(sl, lambda d: prf(list(d["gt"]), list(d["pred_n"]), STATUSES)["macro_f1"], n=ctx.n_boot)
            ms = sl[sl["gt"] == "missing"].copy()
            W = 1024.0 if ctx.mode != "quick" else 640.0
            ms["size640"] = ms["true_d"].astype(float) * 640.0 / W
            ms["bin"] = pd.cut(ms["size640"], SIZE_BINS, labels=SIZE_LABELS, right=False)
            out["design_aware"]["missing_slot_recall_by_size"] = {
                str(b): {"recall": float((g["pred_n"] == "missing").mean()) if len(g) else float("nan"), "n": int(len(g))}
                for b, g in ms.groupby("bin", observed=False)}
        res["splits"][sp] = out
    # matched precision: agnostic recall when its precision is at least the design-aware precision (curve over conf)
    # H2: with vs without the empty_setting class (test)
    noe = get_run(ctx, "no_empty_class", ["test"])
    sl_full, sl_noe = _slots(get_run(ctx, "full", ["test"])), _slots(noe)
    h2 = {}
    for name, sl in (("with_empty_class", sl_full), ("without_empty_class", sl_noe)):
        if len(sl):
            sl["pred_n"] = sl["pred"].map(_norm_pred)
            m = prf(list(sl["gt"]), list(sl["pred_n"]), STATUSES)["per_class"]["missing"]
            h2[name] = {"missing_slot_precision": m["precision"], "missing_slot_recall": m["recall"],
                        "missing_slot_f1": m["f1"],
                        "missing_recall_ci": bootstrap_ci(sl, lambda d: prf(list(d["gt"]), list(d["pred_n"]), STATUSES)
                                                          ["per_class"]["missing"]["recall"], n=ctx.n_boot)}
    res["H2_empty_class_ablation"] = h2
    # figure
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.5))
    labels, rec, prec = [], [], []
    for sp, o in res["splits"].items():
        for k in ("design_aware", "design_agnostic"):
            labels.append(f"{k.replace('design_', '')}\n{sp}")
            rec.append(o[k]["missing_piece"]["recall"])
            prec.append(o[k]["missing_piece"]["precision"])
    x = np.arange(len(labels))
    axes[0].bar(x - 0.2, rec, 0.4, label="recall")
    axes[0].bar(x + 0.2, prec, 0.4, label="precision")
    axes[0].set_xticks(x, labels, fontsize=8)
    axes[0].set_ylim(0, 1.05)
    axes[0].legend()
    axes[0].set_title("missing-stone detection per image")
    rb = res["splits"]["test"]["design_aware"].get("missing_slot_recall_by_size", {})
    axes[1].bar(list(rb), [v["recall"] for v in rb.values()], color="#55A868")
    for i, v in enumerate(rb.values()):
        axes[1].text(i, (v["recall"] if np.isfinite(v["recall"]) else 0) + 0.02, f"n={v['n']}", ha="center", fontsize=8)
    axes[1].set_ylim(0, 1.1)
    axes[1].set_title("design-aware missing-slot recall by stone size (px at 640)")
    fig.suptitle(f"E2 — design-aware vs design-agnostic — data: {SOURCE}")
    fig.tight_layout()
    fig.savefig(ctx.fig("E2_design_aware"), dpi=110)
    plt.close(fig)
    ctx.save("E2_design_aware", res)
    return res


# ------------------------------------------------------------------------------------------------
# E3 — misalignment sensitivity
# ------------------------------------------------------------------------------------------------
def _wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return float("nan"), float("nan")
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return float(c - h), float(c + h)


def e3_misalignment(ctx: EvalCtx) -> dict:
    from jewelinspect.designs.spec_io import load_spec

    sl = _slots(get_run(ctx, "full", ["test"]))
    if sl.empty:
        return ctx.save("E3_misalignment", {"data_source": SOURCE, "status": "no slots"})
    tol = {}
    for d in sl["design"].unique():
        for s in load_spec(d, ctx.dataset / "designs").slots:
            tol[(d, s.slot_id)] = s.tol_offset
    sl = sl[sl["gt"].isin(["ok", "misaligned"])].copy()
    sl["tol"] = [tol[(d, s)] for d, s in zip(sl["design"], sl["slot_id"])]
    sl["x"] = sl["gt_offset_norm"].astype(float) / sl["tol"]
    sl["flag"] = sl["pred"] == "misaligned"
    sl["flag_or_review"] = sl["flag"] | (sl["uncertain"].astype(bool) & (sl["alt"] == "misaligned"))
    bins = np.arange(0, 4.01, 0.25)
    sl["bin"] = pd.cut(sl["x"], bins)
    curve = []
    for b, g in sl.groupby("bin", observed=True):
        k, n = int(g["flag"].sum()), len(g)
        lo, hi = _wilson(k, n)
        curve.append({"bin_mid_x_tol": float(b.mid), "n": n, "rate": k / n, "ci": [lo, hi],
                      "rate_incl_uncertain": float(g["flag_or_review"].mean())})
    ok = sl[sl["x"] < 1.0]
    far = sl[sl["x"] >= 1.5]
    res = {"data_source": SOURCE, "split": "test", "definition": "x = true offset / slot tolerance; rate = share flagged misaligned",
           "bin_width_x_tol": 0.25, "far_threshold_x_tol": 1.5, "ok_below_x_tol": 1.0,
           "curve": curve, "false_alarm_ok_below_tol": float(ok["flag"].mean()) if len(ok) else float("nan"),
           "false_alarm_ci": bootstrap_ci(ok, lambda d: float(d["flag"].mean()), n=ctx.n_boot) if len(ok) else None,
           "detection_rate_beyond_1p5_tol": float(far["flag"].mean()) if len(far) else float("nan"),
           "detection_ci": bootstrap_ci(far, lambda d: float(d["flag"].mean()), n=ctx.n_boot) if len(far) else None,
           "n_ok_slots": int(len(ok)), "n_far_slots": int(len(far))}
    fig, ax = plt.subplots(figsize=(8, 4.5))
    xs = [c["bin_mid_x_tol"] for c in curve]
    ax.plot(xs, [c["rate"] for c in curve], marker="o", label="flagged misaligned")
    ax.fill_between(xs, [c["ci"][0] for c in curve], [c["ci"][1] for c in curve], alpha=0.2)
    ax.plot(xs, [c["rate_incl_uncertain"] for c in curve], ls="--", label="flagged or borderline (REVIEW candidate)")
    ax.axvline(1, c="k", ls=":")
    ax.set_xlabel("true offset ÷ tolerance")
    ax.set_ylabel("share of slots")
    ax.set_ylim(0, 1.05)
    ax.legend()
    ax.set_title(f"E3 — misalignment sensitivity (test) — data: {SOURCE}")
    fig.tight_layout()
    fig.savefig(ctx.fig("E3_misalignment"), dpi=110)
    plt.close(fig)
    return ctx.save("E3_misalignment", res)


# ------------------------------------------------------------------------------------------------
# E4 — stage-2: classical vs CNN vs fusion
# ------------------------------------------------------------------------------------------------
def e4_stage2(ctx: EvalCtx) -> dict:
    import joblib

    from jewelinspect.config import get_paths
    from jewelinspect.models.stage2 import (
        CLASSICAL,
        LABELS,
        Stage2,
        cnn_proba,
        full_proba,
        load_table,
        make_classical,
        xy,
    )

    ds_name = ctx.dataset.name
    fpath = get_paths().processed / ds_name / "stone_features.csv"
    mdir = get_paths().models / "stage2" / ("standard" if ctx.mode != "quick" else "quick")
    if not fpath.exists() or not (mdir / "stage2.json").exists():
        return ctx.save("E4_stage2", {"data_source": SOURCE, "status": "pending: features or stage-2 models missing"})
    df, crops = load_table(ds_name)
    te = df[(df["split"] == "test") & df["reg_good"]]
    tr = df[(df["split"] == "train") & df["reg_good"]]
    n_excl = int(((df["split"] == "test") & ~df["reg_good"]).sum())
    Xte, yte = xy(te)
    Xtr, ytr = xy(tr)
    y_lab = [LABELS[i] for i in yte]
    res: dict = {"data_source": SOURCE, "split": "test", "n_test_rows": int(len(te)),
                 "n_test_excluded_bad_registration": n_excl, "labels": LABELS,
                 "test_label_counts": te["label"].value_counts().to_dict(),
                 "features_detector": sorted(df["detector"].dropna().unique().tolist()), "models": {}}
    preds = {}
    # (a) classical, 3 seeds (cheap to retrain)
    for name in CLASSICAL:
        f1s = []
        for seed in (0, 1, 2):
            m = make_classical(name, seed)
            m.fit(Xtr, ytr)
            P = full_proba(m, Xte)
            f1s.append(prf(y_lab, [LABELS[i] for i in P.argmax(1)], LABELS)["macro_f1"])
        saved = joblib.load(mdir / f"classical_{name}.joblib")
        P = full_proba(saved, Xte)
        preds[name] = P
        res["models"][name] = {"macro_f1_3seeds_mean": float(np.mean(f1s)), "macro_f1_3seeds_std": float(np.std(f1s)),
                               **prf(y_lab, [LABELS[i] for i in P.argmax(1)], LABELS)}
    # rule-based geometry = the current pipeline without stage-2 (batch run "no_stage2" on the same test images)
    ns = _slots(get_run(ctx, "no_stage2", ["test"]))
    if len(ns):
        look = {(r.image_id, r.slot_id): r.pred for r in ns.itertuples()}
        rule = [{"missing": "empty", "unverified": "empty"}.get(look.get((i, sl), "ok"), look.get((i, sl), "ok"))
                for i, sl in zip(te["image_id"], te["slot_id"])]
        res["models"]["geometry_rules_only"] = prf(y_lab, rule, LABELS)
        res["geometry_rules_note"] = "slot statuses of the full pipeline without stage-2 (results/runs/*__no_stage2__test)"
    st = Stage2(mdir, "fusion")
    if st.cnn is not None and crops is not None:
        c = crops[te["crop_idx"].astype(int).to_numpy()]
        Pc = cnn_proba(st.cnn, c, st.T)
        preds["cnn_mobilenetv3s"] = Pc
        res["models"]["cnn_mobilenetv3s"] = prf(y_lab, [LABELS[i] for i in Pc.argmax(1)], LABELS)
        best = st.meta["best_classical"]
        Pf = st.w * preds[best] + (1 - st.w) * Pc
        preds["fusion"] = Pf
        res["models"]["fusion"] = {**prf(y_lab, [LABELS[i] for i in Pf.argmax(1)], LABELS), "weight_classical": st.w,
                                   "classical_member": best}
    te = te.assign(y=y_lab)
    for name, P in preds.items():
        te_ = te.assign(p=[LABELS[i] for i in P.argmax(1)])
        res["models"][name]["macro_f1_ci"] = bootstrap_ci(te_, lambda d: prf(list(d["y"]), list(d["p"]), LABELS)["macro_f1"],
                                                          n=max(100, ctx.n_boot // 2))
    # figure
    names = list(res["models"])
    fig, axes = plt.subplots(1, 2, figsize=(15, 4.8))
    vals = [res["models"][n]["macro_f1"] for n in names]
    axes[0].bar(range(len(names)), vals, color="#4C72B0")
    for i, n in enumerate(names):
        ci = res["models"][n].get("macro_f1_ci")
        if ci and np.isfinite(ci[1]):
            axes[0].errorbar(i, ci[0], yerr=[[ci[0] - ci[1]], [ci[2] - ci[0]]], color="k", capsize=3)
    axes[0].set_xticks(range(len(names)), names, rotation=30, ha="right")
    axes[0].set_ylabel("macro-F1 (test slots)")
    axes[0].set_ylim(0, 1)
    M = np.array([[res["models"][n]["per_class"][c]["f1"] for c in LABELS] for n in names], float)
    im = axes[1].imshow(np.nan_to_num(M, nan=0), vmin=0, vmax=1, cmap="viridis")
    axes[1].set_xticks(range(len(LABELS)), LABELS, rotation=30)
    axes[1].set_yticks(range(len(names)), names)
    for i in range(M.shape[0]):
        for j in range(M.shape[1]):
            axes[1].text(j, i, "n/a" if not np.isfinite(M[i, j]) else f"{M[i, j]:.2f}", ha="center", va="center",
                         fontsize=7, color="w")
    fig.colorbar(im, ax=axes[1])
    axes[1].set_title("per-class F1")
    fig.suptitle(f"E4 — stage-2 stone-condition classifier — data: {SOURCE}")
    fig.tight_layout()
    fig.savefig(ctx.fig("E4_stage2"), dpi=110)
    plt.close(fig)
    return ctx.save("E4_stage2", res)


# ------------------------------------------------------------------------------------------------
# E5 — anomaly detection
# ------------------------------------------------------------------------------------------------
LABELLED_CODES = (1, 2)       # scratch, prong defect (structural, labelled)
UNLABELLED_CODES = (11, 12, 13, 14)  # dent, porosity, stain, solder blob (never labelled for the detector)


def e5_anomaly(ctx: EvalCtx) -> dict:
    import cv2

    from jewelinspect.designs.spec_io import load_spec
    from jewelinspect.eval.metrics import aupro, auroc
    from jewelinspect.models.patchcore import (
        PatchCoreModel,
        analysis_zone,
        anomaly_dir,
        crop_to_image,
        design_crop_box,
        load_ssim,
    )
    from jewelinspect.preprocess.glare import glare_mask
    from jewelinspect.synth.outputs import read_manifest

    d = anomaly_dir()
    if d is None:
        return ctx.save("E5_anomaly", {"data_source": SOURCE, "status": "pending: no anomaly model trained"})
    from jewelinspect.config import load_config

    pre = load_config("default")["preprocess"]
    rows = [r for r in read_manifest(ctx.dataset) if r["split"] == "test" and r.get("kind") in ("as-made", "reworked")]
    if ctx.limit:
        rows = rows[: ctx.limit * 2]
    models = {}
    shared = d / "patchcore_shared.pt"
    if shared.exists():
        models["patchcore_shared"] = PatchCoreModel(shared)
    models["patchcore_per_design"] = None  # loaded per design
    ssim = load_ssim(d)
    if ssim is not None:
        models["ssim"] = ssim
    per_design_cache: dict = {}
    recs = {k: [] for k in models}
    for r in rows:
        meta = json.loads((ctx.dataset / r["meta_path"]).read_text(encoding="utf-8"))
        img = cv2.imread(str(ctx.dataset / r["path"]))
        gtm = cv2.imread(str(ctx.dataset / r["mask_path"]), cv2.IMREAD_UNCHANGED)
        if gtm is not None and gtm.ndim == 3:
            gtm = gtm[..., 0]
        spec = load_spec(meta["design_id"], ctx.dataset / "designs")
        zmask = cv2.imread(str(ctx.dataset / "designs" / meta["design_id"] / "zones.png"), cv2.IMREAD_GRAYSCALE)
        H = np.array(meta["H_design_to_image"], float)  # oracle registration: isolates the anomaly model
        g = glare_mask(img, pre)
        box = design_crop_box(zmask, spec.canonical_size)
        # analysis region in image px = zone (minus stones) warped by the true H
        size = 256
        zc = analysis_zone(zmask, spec, box, size)
        M = crop_to_image(H, box, size)
        valid = cv2.warpPerspective((zc > 0).astype(np.uint8), M, (img.shape[1], img.shape[0]),
                                    flags=cv2.INTER_NEAREST) > 0
        clean = not meta.get("defects") and not meta.get("surface_defects")
        lab_px = np.isin(gtm, LABELLED_CODES) & valid if gtm is not None else np.zeros_like(valid)
        unl_px = np.isin(gtm, UNLABELLED_CODES) & valid if gtm is not None else np.zeros_like(valid)
        for name in models:
            if name == "patchcore_per_design":
                p = d / f"patchcore_{meta['design_id']}.pt"
                if not p.exists():
                    continue
                if meta["design_id"] not in per_design_cache:
                    per_design_cache[meta["design_id"]] = PatchCoreModel(p)
                model = per_design_cache[meta["design_id"]]
            else:
                model = models[name]
            amap, regs, score = model.score(img, H, spec, zmask, g, None)
            s4 = 4
            recs[name].append({"image_id": meta["image_id"], "piece_id": meta["piece_id"], "score": score,
                               "thr": model.thr_image, "clean": clean, "has_lab": bool(lab_px.any()),
                               "has_unl": bool(unl_px.any()), "map": amap[::s4, ::s4].astype(np.float32),
                               "lab": lab_px[::s4, ::s4], "unl": unl_px[::s4, ::s4], "valid": valid[::s4, ::s4]})
    res: dict = {"data_source": SOURCE, "split": "test", "registration": "true homography (oracle) to isolate the anomaly model",
                 "backbone": "resnet18" if ctx.mode != "full" else "wide_resnet50_2",
                 "note_wrn50": "WideResNet-50-2 runs only in --full (GPU/Colab); not evaluated on CPU",
                 "groups": {"labelled": "scratch, prong defect", "unlabelled": "dent, porosity, stain, solder blob"},
                 "models": {}}
    for name, rr in recs.items():
        if not rr:
            continue
        df = pd.DataFrame([{k: v for k, v in x.items() if k not in ("map", "lab", "unl", "valid")} for x in rr])
        out = {"n_images": len(df), "n_clean": int(df["clean"].sum())}
        for grp, key in (("labelled", "has_lab"), ("unlabelled", "has_unl")):
            sub = df[df["clean"] | df[key]]
            y = sub[key].to_numpy()
            out[f"image_auroc_{grp}"] = auroc(sub["score"].to_numpy(), y)
            out[f"image_auroc_{grp}_ci"] = bootstrap_ci(sub.assign(y=y), lambda q: auroc(q["score"].to_numpy(), q["y"].to_numpy()),
                                                        n=max(100, ctx.n_boot // 2))
            pred = sub["score"].to_numpy() > sub["thr"].to_numpy()
            tp, fp, fn = int((pred & y).sum()), int((pred & ~y).sum()), int((~pred & y).sum())
            out[f"f1_at_threshold_{grp}"] = 2 * tp / max(2 * tp + fp + fn, 1)
            sel = [x for x in rr if x["clean"] or x[key]]
            pk = "lab" if grp == "labelled" else "unl"
            maps = [x["map"] for x in sel]
            masks = [x[pk] for x in sel]
            valids = [x["valid"] & ~(x["lab"] | x["unl"]) | x[pk] for x in sel]
            allm = np.concatenate([m[v] for m, v in zip(maps, valids)]) if sel else np.zeros(0)
            ally = np.concatenate([k[v] for k, v in zip(masks, valids)]) if sel else np.zeros(0)
            out[f"pixel_auroc_{grp}"] = auroc(allm, ally) if len(ally) else float("nan")
            out[f"aupro_{grp}"] = aupro(maps, masks, valids) if any(m.any() for m in masks) else float("nan")
            out[f"n_positive_images_{grp}"] = int(y.sum())
        res["models"][name] = out
    # figure
    names = list(res["models"])
    mets = ["image_auroc_labelled", "image_auroc_unlabelled", "pixel_auroc_labelled", "pixel_auroc_unlabelled",
            "aupro_labelled", "aupro_unlabelled"]
    fig, ax = plt.subplots(figsize=(12, 4.5))
    x = np.arange(len(mets))
    w = 0.8 / max(len(names), 1)
    for i, n in enumerate(names):
        ax.bar(x + i * w - 0.4 + w / 2, [res["models"][n].get(m, np.nan) for m in mets], w, label=n)
    ax.set_xticks(x, [m.replace("_", "\n") for m in mets], fontsize=8)
    ax.set_ylim(0, 1.05)
    ax.axhline(0.5, c="k", ls=":", lw=0.8)
    ax.legend()
    ax.set_title(f"E5 — one-class anomaly detection (test, oracle registration) — data: {SOURCE}")
    fig.tight_layout()
    fig.savefig(ctx.fig("E5_anomaly"), dpi=110)
    plt.close(fig)
    return ctx.save("E5_anomaly", res)


# ------------------------------------------------------------------------------------------------
# E6 — decisions, uncertainty, severity, human in the loop
# ------------------------------------------------------------------------------------------------
def _redecide(row, policy, spec_cache: dict, dataset: Path, role_agnostic: bool = False) -> str:
    """Re-decide one image from its stored defects (optionally with all role weights = 1)."""
    from jewelinspect.designs.spec_io import load_spec
    from jewelinspect.inspect.decision import decide
    from jewelinspect.inspect.severity import make_defect

    if row.design not in spec_cache:
        spec_cache[row.design] = load_spec(row.design, dataset / "designs")
    spec = spec_cache[row.design]
    zk = {z.zone_id: z.kind for z in spec.zones}
    pol = policy
    if role_agnostic:
        pol = policy.model_copy(deep=True)
        pol.role_weight = {"centre": 1.0, "side": 1.0, "accent": 1.0}
    defs = []
    for i, d in enumerate(json.loads(row.defects) if isinstance(row.defects, str) else []):
        dtype, slot, role, zone, level, sev, ext, unc, conf, src = d
        kind = zk.get(zone, zone if zone in pol.zone_weight else "metal_front")
        defs.append(make_defect(f"D{i:02d}", dtype, pol, role=role, zone_kind=kind, slot_id=slot, zone_id=zone,
                                extent=ext, confidence=conf, uncertain=unc, source_module=src))
    trig = json.loads(row.triggers) if isinstance(row.triggers, str) else []
    return decide(defs, pol, trig)[0]


def _uncertainty_score(row) -> float:
    sl = json.loads(row.slots) if isinstance(row.slots, str) else []
    trig = json.loads(row.triggers) if isinstance(row.triggers, str) else []
    return sum(1 for s in sl if s[3]) + 3 * len(trig)


def e6_decisions(ctx: EvalCtx) -> dict:
    pol = _policy()
    df = get_run(ctx, "full", ["test"])
    df = df[df["decision"] != "ERROR"]
    gt, pr = list(df["gt_decision"]), list(df["decision"])
    res: dict = {"data_source": SOURCE, "split": "test", "n_images": len(df),
                 "gt_note": "synthetic GT decision = policy applied to injected defects; measures error propagation"}
    res["confusion"] = {"rows_gt": ["PASS", "REWORK", "REJECT"], "cols_pred": ["PASS", "REVIEW", "REWORK", "REJECT"],
                        "matrix": confusion(gt, pr, ["PASS", "REWORK", "REJECT"], ["PASS", "REVIEW", "REWORK", "REJECT"])}
    res["with_review"] = decision_metrics(gt, pr, pol.costs)
    nr = list(df["decision_if_not_defect"].fillna(df["decision"]).replace({"REVIEW": "REWORK"}))
    res["without_review"] = decision_metrics(gt, nr, pol.costs)
    for key, col in (("with_review", "decision"), ("without_review", "_nr")):
        d = df.assign(_nr=nr)
        res[key]["escape_ci"] = bootstrap_ci(d, lambda q, c=col: decision_metrics(list(q["gt_decision"]), list(q[c]), pol.costs)["escape_rate"], n=ctx.n_boot)
        res[key]["review_ci"] = bootstrap_ci(d, lambda q, c=col: decision_metrics(list(q["gt_decision"]), list(q[c]), pol.costs)["review_rate"], n=ctx.n_boot)
        res[key]["accuracy_auto_ci"] = bootstrap_ci(d, lambda q, c=col: decision_metrics(list(q["gt_decision"]), list(q[c]), pol.costs)["accuracy_auto"], n=ctx.n_boot)
    # human in the loop: an oracle reviewer resolves every REVIEW correctly
    hitl = [g if p == "REVIEW" else p for g, p in zip(gt, pr)]
    res["human_in_the_loop_oracle"] = decision_metrics(gt, hitl, pol.costs) | {
        "reviews_needed": int(sum(p == "REVIEW" for p in pr)),
        "note": "REVIEW items replaced by the ground-truth decision (perfect reviewer)"}
    # role-aware vs role-agnostic severity (re-decided from the stored defects)
    cache: dict = {}
    ra = [_redecide(r, pol, cache, ctx.dataset) for r in df.itertuples()]
    rg = [_redecide(r, pol, cache, ctx.dataset, role_agnostic=True) for r in df.itertuples()]
    res["role_aware_redecided"] = decision_metrics(gt, ra, pol.costs)
    res["role_agnostic_redecided"] = decision_metrics(gt, rg, pol.costs)
    res["role_note"] = "both re-decided from the stored defects; role-agnostic = every role weight 1.0"
    # risk–coverage: auto-decide the least uncertain first
    u = np.array([_uncertainty_score(r) for r in df.itertuples()])
    order = np.argsort(u, kind="stable")
    g_a, p_a = np.array(gt, dtype=object)[order], np.array(nr, dtype=object)[order]
    cov, risk = [], []
    for k in range(1, len(order) + 1, max(1, len(order) // 40)):
        cov.append(k / len(order))
        risk.append(float((g_a[:k] != p_a[:k]).mean()))
    res["risk_coverage"] = {"coverage": cov, "risk": risk,
                            "policy_point": {"coverage": 1 - res["with_review"]["review_rate"],
                                             "risk": 1 - res["with_review"]["accuracy_auto"]}}
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.8))
    Mx = np.array(res["confusion"]["matrix"])
    axes[0].imshow(Mx, cmap="Blues")
    axes[0].set_xticks(range(4), res["confusion"]["cols_pred"])
    axes[0].set_yticks(range(3), res["confusion"]["rows_gt"])
    for i in range(Mx.shape[0]):
        for j in range(Mx.shape[1]):
            axes[0].text(j, i, int(Mx[i, j]), ha="center", va="center")
    axes[0].set_xlabel("predicted")
    axes[0].set_ylabel("ground truth (policy on injected defects)")
    axes[0].set_title("decision confusion matrix")
    axes[1].plot(cov, risk, label="ordered by uncertainty (no REVIEW threshold)")
    pp = res["risk_coverage"]["policy_point"]
    axes[1].scatter([pp["coverage"]], [pp["risk"]], color="#FFB000", zorder=3, s=60, label="policy with REVIEW")
    axes[1].scatter([1.0], [1 - res["without_review"]["accuracy_all"]], color="#D22828", zorder=3, s=60,
                    label="no REVIEW (decide everything)")
    axes[1].set_xlabel("coverage (share auto-decided)")
    axes[1].set_ylabel("risk (error rate among auto-decided)")
    axes[1].legend(fontsize=8)
    axes[1].set_title("risk–coverage")
    fig.suptitle(f"E6 — decisions (test) — data: {SOURCE}")
    fig.tight_layout()
    fig.savefig(ctx.fig("E6_decisions"), dpi=110)
    plt.close(fig)
    return ctx.save("E6_decisions", res)


# ------------------------------------------------------------------------------------------------
# E7 — robustness
# ------------------------------------------------------------------------------------------------
def _summary_metrics(df: pd.DataFrame, pol) -> dict:
    df = df[df["decision"] != "ERROR"]
    if df.empty:
        return {"n": 0}
    m = decision_metrics(list(df["gt_decision"]), list(df["decision"]), pol.costs)
    sl = _slots(df)
    if len(sl):
        sl["pred_n"] = sl["pred"].map(_norm_pred)
        p = prf(list(sl["gt"]), list(sl["pred_n"]), STATUSES)
        m["slot_macro_f1"] = p["macro_f1"]
        m["missing_slot_recall"] = p["per_class"]["missing"]["recall"]
    m["reg_failure_rate"] = float((df["reg_err_frac"].fillna(9) > 0.25).mean()) if "reg_err_frac" in df else float("nan")
    return m


def e7_robustness(ctx: EvalCtx) -> dict:
    pol = _policy()
    nominal = get_run(ctx, "full", ["test"])
    conds = {"nominal (test)": nominal,
             "unseen design (PAVE-01, MARQ-01)": get_run(ctx, "full", ["test_unseen_design"]),
             "unseen lighting (L3)": get_run(ctx, "full", ["test_unseen_lighting"])}
    for vb, g in nominal.groupby("view_bin"):
        conds[f"view {vb}°"] = g
    corr = get_run(ctx, "full", ["test_corrupt"])
    if "corruption" in corr:
        for c, g in corr.groupby("corruption"):
            conds[f"corrupt {c}"] = g
    res: dict = {"data_source": SOURCE, "conditions": {}}
    base = _summary_metrics(nominal, pol)
    for name, d in conds.items():
        m = _summary_metrics(d, pol)
        m["n_images"] = int(len(d))
        for k in ("accuracy_all", "slot_macro_f1", "missing_slot_recall"):
            if k in m and k in base and np.isfinite(base.get(k, np.nan)) and base[k]:
                m[f"{k}_relative_drop"] = float((base[k] - m[k]) / base[k])
        if name != "nominal (test)" and len(d) >= 4:
            m["accuracy_all_ci"] = bootstrap_ci(d[d["decision"] != "ERROR"], lambda q: float((q["decision"] == q["gt_decision"]).mean()),
                                                n=max(100, ctx.n_boot // 2))
        res["conditions"][name] = m
    names = list(res["conditions"])
    fig, ax = plt.subplots(figsize=(14, 4.8))
    x = np.arange(len(names))
    for i, (k, lab) in enumerate((("accuracy_all", "decision accuracy"), ("slot_macro_f1", "slot macro-F1"),
                                   ("review_rate", "review rate"))):
        ax.bar(x + (i - 1) * 0.27, [res["conditions"][n].get(k, np.nan) for n in names], 0.27, label=lab)
    ax.set_xticks(x, names, rotation=35, ha="right", fontsize=8)
    ax.set_ylim(0, 1.05)
    ax.legend()
    ax.set_title(f"E7 — robustness across designs, lighting, view and image corruption — data: {SOURCE}")
    fig.tight_layout()
    fig.savefig(ctx.fig("E7_robustness"), dpi=110)
    plt.close(fig)
    return ctx.save("E7_robustness", res)


# ------------------------------------------------------------------------------------------------
# E8 — sim-to-real, E9 — efficiency, ablations
# ------------------------------------------------------------------------------------------------
def e8_sim_to_real(ctx: EvalCtx) -> dict:
    from jewelinspect.config import get_paths

    raw = get_paths().real / "raw"
    n = len(list(raw.glob("*.jpg"))) if raw.exists() else 0
    msg = "real dataset not found" if n == 0 else f"{n} real images present: run Phase R (import, annotate, evaluate)"
    log.warning("E8: %s", msg)
    return ctx.save("E8_sim_to_real", {"data_source": "real", "status": "pending real data" if n == 0 else "pending Phase R",
                                       "message": msg,
                                       "planned": ["synthetic-only → real", "synthetic pretrain + real fine-tune",
                                                   "few-shot curve over k real pieces"]})


def e9_efficiency(ctx: EvalCtx) -> dict:
    from jewelinspect.envinfo import collect

    info = collect()
    res: dict = {"data_source": SOURCE, "cpu": info.get("cpu"), "cpu_logical_cores": info.get("cpu_logical_cores"),
                 "note": "per-stage latency measured inside the pipeline; parallel workers share the CPU, so the "
                         "single-image latency is the conservative number", "variants": {}}
    for v in ("full", "sahi", "classical_detector"):
        df = get_run(ctx, v, ["test"])
        if df is None or "latency_ms" not in df:
            continue
        lat = pd.DataFrame([json.loads(x) for x in df["latency_ms"] if isinstance(x, str)])
        stages = {c: {"median_ms": float(lat[c].median()), "p90_ms": float(lat[c].quantile(0.9))} for c in lat.columns}
        tot = float(lat["total"].median()) if "total" in lat else float("nan")
        res["variants"][v] = {"stages": stages, "median_total_s": tot / 1000, "pieces_per_minute": 60000 / tot if tot else float("nan"),
                              "n_images": int(len(lat))}
    full = res["variants"].get("full", {}).get("stages", {})
    if full:
        names = [k for k in full if k != "total"]
        fig, ax = plt.subplots(figsize=(10, 4))
        ax.barh(names, [full[k]["median_ms"] for k in names], color="#4C72B0")
        ax.set_xlabel("median latency per image (ms, CPU)")
        ax.set_title(f"E9 — latency per pipeline stage on {res['cpu']} — data: {SOURCE}")
        fig.tight_layout()
        fig.savefig(ctx.fig("E9_latency"), dpi=110)
        plt.close(fig)
    return ctx.save("E9_efficiency", res)


ABLATIONS = ["full", "no_registration", "no_glare", "no_clahe", "sahi", "no_stage2", "no_anomaly", "reg_A", "reg_B",
             "no_empty_class", "classical_detector", "agnostic"]


def ablations(ctx: EvalCtx) -> dict:
    pol = _policy()
    res: dict = {"data_source": SOURCE, "split": "test", "variants": {}}
    for v in ABLATIONS:
        df = get_run(ctx, v, ["test"])
        m = _summary_metrics(df, pol) if v != "agnostic" else decision_metrics(
            list(df["gt_decision"]), list(df["decision"]), pol.costs)
        lat = [json.loads(x).get("total", np.nan) for x in df["latency_ms"] if isinstance(x, str)] if "latency_ms" in df else []
        m["median_latency_ms"] = float(np.nanmedian(lat)) if lat else float("nan")
        m["accuracy_all_ci"] = bootstrap_ci(df[df["decision"] != "ERROR"], lambda q: float((q["decision"] == q["gt_decision"]).mean()),
                                            n=max(100, ctx.n_boot // 2))
        res["variants"][v] = m
    names = list(res["variants"])
    fig, ax = plt.subplots(figsize=(14, 4.8))
    x = np.arange(len(names))
    for i, (k, lab) in enumerate((("accuracy_all", "decision accuracy"), ("escape_rate", "escape rate"),
                                   ("review_rate", "review rate"))):
        ax.bar(x + (i - 1) * 0.27, [res["variants"][n].get(k, np.nan) for n in names], 0.27, label=lab)
    ax.set_xticks(x, names, rotation=30, ha="right")
    ax.set_ylim(0, 1.05)
    ax.legend()
    ax.set_title(f"Ablations on the test split — data: {SOURCE}")
    fig.tight_layout()
    fig.savefig(ctx.fig("ablations"), dpi=110)
    plt.close(fig)
    return ctx.save("ablations", res)


def hypotheses(ctx: EvalCtx) -> dict:
    o = dict(ctx.out)
    for name in ("E1_detection", "E2_design_aware", "E6_decisions"):  # computed in an earlier invocation?
        f = ctx.results / f"{name}.json"
        if name not in o and f.exists():
            o[name] = json.loads(f.read_text(encoding="utf-8"))
    out = {}
    e2 = o.get("E2_design_aware", {}).get("splits", {}).get("test", {})
    if e2:
        a, g = e2["design_aware"]["missing_piece"], e2["design_agnostic"]["missing_piece"]
        out["H1"] = {"claim": "design-aware beats design-agnostic on missing-stone recall at matched precision",
                     "aware": a, "agnostic": g,
                     "outcome": ("supported" if a["recall"] > g["recall"] and a["precision"] >= g["precision"] - 0.02
                                 else "not supported") + " on synthetic test data (piece level)"}
    h2 = o.get("E2_design_aware", {}).get("H2_empty_class_ablation", {})
    if len(h2) == 2:
        w, wo = h2["with_empty_class"], h2["without_empty_class"]
        better = (w["missing_slot_f1"] or 0) > (wo["missing_slot_f1"] or 0)
        out["H2"] = {"claim": "an explicit empty_setting class helps", "with": w, "without": wo,
                     "outcome": ("supported" if better else "not supported") + " (missing-slot F1; ablation drops the "
                                "class's detections at inference instead of retraining — see DECISIONS)"}
    e1 = o.get("E1_detection", {}).get("detectors", {})
    if "yolo26n" in e1 and "yolo26n+SAHI" in e1:
        sp = "test_unseen_design" if "test_unseen_design" in e1["yolo26n"] else "test"
        a = e1["yolo26n"][sp]["stone_recall_by_size"]
        b = e1["yolo26n+SAHI"][sp]["stone_recall_by_size"]
        small = [k for k in ("<12", "12-24") if a[k]["n"]]
        gain = {k: b[k]["recall"] - a[k]["recall"] for k in small}
        out["H3"] = {"claim": "slicing (SAHI) helps the smallest stones", "split": sp, "recall_gain_by_bin": gain,
                     "outcome": ("supported" if gain and all(v > 0 for v in gain.values()) else "not supported")}
    e6 = o.get("E6_decisions", {})
    if e6:
        w, n = e6["with_review"], e6["without_review"]
        out["H4"] = {"claim": "decision-relevant REVIEW lowers escapes at a modest review rate",
                     "escape_with_review": w["escape_rate"], "escape_without_review": n["escape_rate"],
                     "review_rate": w["review_rate"],
                     "outcome": ("supported" if w["escape_rate"] < n["escape_rate"] and w["review_rate"] <= 0.3
                                 else "not supported") + " (modest = review rate ≤ 30%, our threshold)"}
    return ctx.save("hypotheses", out)


EXPERIMENTS = {"E1": e1_detection, "E2": e2_design_aware, "E3": e3_misalignment, "E4": e4_stage2, "E5": e5_anomaly,
               "E6": e6_decisions, "E7": e7_robustness, "E8": e8_sim_to_real, "E9": e9_efficiency, "ABL": ablations}


def make_ctx(mode: str = "standard", workers: int = 3, reuse: bool = True, root: Path | None = None) -> EvalCtx:
    from jewelinspect.config import get_paths

    p = get_paths()
    if mode == "quick":
        base = Path(root) if root else p.results / "quick_eval"
        return EvalCtx("quick", p.synth / "quick", base, base / "figures", base / "tables", base, workers, limit=12,
                       n_boot=40, reuse=reuse)
    return EvalCtx(mode, p.synth / "standard", p.results, p.figures, p.paper / "tables", p.reports, workers,
                   n_boot=500, reuse=reuse)


def evaluate_all(mode: str = "standard", only: list[str] | None = None, workers: int = 3, reuse: bool = True,
                 root: Path | None = None) -> dict:
    from jewelinspect.eval.report import write_all_reports

    ctx = make_ctx(mode, workers, reuse, root)
    for d in (ctx.results, ctx.figures, ctx.tables, ctx.reports):
        d.mkdir(parents=True, exist_ok=True)
    timings = {}
    for key, fn in EXPERIMENTS.items():
        if only and key not in only:
            continue
        t0 = time.time()
        try:
            fn(ctx)
        except Exception as exc:  # noqa: BLE001 - report the failure, keep going with the other experiments
            log.exception("experiment %s failed", key)
            ctx.save(f"{key}_FAILED", {"error": f"{type(exc).__name__}: {exc}"})
        timings[key] = round(time.time() - t0, 1)
    if not only or len(only) > 1:
        hypotheses(ctx)
    ctx.save("evaluation_runtime", {"mode": mode, "seconds_per_experiment": timings, "data_source": SOURCE})
    write_all_reports(ctx)
    return ctx.out
