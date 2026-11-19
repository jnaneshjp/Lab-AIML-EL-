"""Stage-2 stone-condition classifier on slot crops / slot features (a cascade, cf. [6]).

Labels: ok, empty, misaligned, tilted, wrong_stone, prong_defect (slot status "missing" ↔ label "empty").

(a) Classical models on the per-stone features (S2): Logistic Regression, Random Forest,
    HistGradientBoosting and SVM-RBF — class weights for the heavy imbalance, model selection by
    GroupKFold *by piece* (a piece's captures never sit on both sides of a fold), permutation importance.
(b) A small CNN (MobileNetV3-Small, ImageNet-pretrained) fine-tuned on the slot crops.
(c) Fusion: a weighted average of the calibrated probabilities of (a) and (b); the weight is chosen on val.

Training rows whose registration failed (true slot error > 0.25 × diameter) are excluded from *training*:
their crop does not show the slot the label describes. Evaluation (E4) reports how many were excluded.
"""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path

import numpy as np
import pandas as pd

from jewelinspect.config import get_paths, load_config, set_seed
from jewelinspect.features.stone import FEATURE_COLUMNS, feature_vector
from jewelinspect.schemas import STAGE2_LABELS

log = logging.getLogger(__name__)
LABELS = list(STAGE2_LABELS)
LABEL_INDEX = {k: i for i, k in enumerate(LABELS)}
CLASSICAL = ("logreg", "random_forest", "hist_gb", "svm_rbf")


def status_to_label(s: str) -> str | None:
    if s == "missing":
        return "empty"
    return s if s in LABEL_INDEX else None


# ------------------------------------------------------------------------------------------------
# Data
# ------------------------------------------------------------------------------------------------
def load_table(dataset_name: str, max_reg_err: float = 0.25) -> tuple[pd.DataFrame, np.ndarray | None]:
    """Slot rows with a stage-2 label, plus the crop array (or None if the crops file is missing)."""
    p = get_paths().processed / dataset_name
    df = pd.read_csv(p / "stone_features.csv", low_memory=False)
    df = df[df["slot_id"].notna() & (df["slot_id"].astype(str) != "")].copy()
    df["label"] = df["gt_status"].map(status_to_label)
    df = df[df["label"].notna()]
    df["reg_good"] = df["reg_err_frac"].fillna(9.0) <= max_reg_err
    crops = None
    cp = p / "slot_crops.npz"
    if cp.exists() and "crop_idx" in df:
        crops = np.load(cp)["crops"]
    return df, crops


def xy(df: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    X = np.stack([feature_vector(r) for r in df[list(FEATURE_COLUMNS)].to_dict("records")]) if len(df) else \
        np.zeros((0, len(FEATURE_COLUMNS)), np.float32)
    y = df["label"].map(LABEL_INDEX).to_numpy()
    return X, y


def full_proba(model, X: np.ndarray) -> np.ndarray:
    """predict_proba with a column for every label (classes unseen in training get probability 0)."""
    P = np.zeros((len(X), len(LABELS)))
    if len(X) == 0:
        return P
    p = model.predict_proba(X)
    for j, c in enumerate(model.classes_):
        P[:, int(c)] = p[:, j]
    return P


# ------------------------------------------------------------------------------------------------
# (a) classical models
# ------------------------------------------------------------------------------------------------
def make_classical(name: str, seed: int):
    from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.svm import SVC

    if name == "logreg":
        return make_pipeline(StandardScaler(), LogisticRegression(max_iter=3000, class_weight="balanced", C=1.0))
    if name == "random_forest":
        return RandomForestClassifier(n_estimators=300, min_samples_leaf=2, class_weight="balanced_subsample",
                                      n_jobs=4, random_state=seed)
    if name == "hist_gb":
        return HistGradientBoostingClassifier(max_iter=300, learning_rate=0.08, class_weight="balanced",
                                              random_state=seed, early_stopping=False)
    if name == "svm_rbf":
        return make_pipeline(StandardScaler(), SVC(kernel="rbf", C=3.0, gamma="scale", class_weight="balanced",
                                                   probability=True, random_state=seed))
    raise ValueError(name)


def _metrics(y: np.ndarray, P: np.ndarray) -> dict:
    from sklearn.metrics import f1_score, precision_recall_fscore_support

    pred = P.argmax(1)
    present = sorted(set(y.tolist()))
    pr, rc, f1, sup = precision_recall_fscore_support(y, pred, labels=list(range(len(LABELS))), zero_division=0)
    return {"macro_f1": float(f1_score(y, pred, labels=present, average="macro", zero_division=0)),
            "accuracy": float((pred == y).mean()) if len(y) else float("nan"),
            "per_class": {LABELS[i]: {"precision": float(pr[i]), "recall": float(rc[i]), "f1": float(f1[i]),
                                      "support": int(sup[i])} for i in range(len(LABELS))}}


def train_classical(tr: pd.DataFrame, va: pd.DataFrame, seed: int, n_splits: int = 5,
                    models: tuple[str, ...] = CLASSICAL) -> dict:
    """GroupKFold-by-piece CV on train, fit on train, score on val; returns fitted models + metrics."""
    from sklearn.model_selection import GroupKFold

    Xtr, ytr = xy(tr)
    Xva, yva = xy(va)
    groups = tr["piece_id"].to_numpy()
    n_splits = max(2, min(n_splits, len(np.unique(groups))))
    out: dict = {}
    for name in models:
        t0 = time.time()
        cv_scores = []
        for k, (a, b) in enumerate(GroupKFold(n_splits=n_splits).split(Xtr, ytr, groups)):
            if len(np.unique(ytr[a])) < 2:
                continue
            m = make_classical(name, seed + k)
            m.fit(Xtr[a], ytr[a])
            cv_scores.append(_metrics(ytr[b], full_proba(m, Xtr[b]))["macro_f1"])
        m = make_classical(name, seed)
        m.fit(Xtr, ytr)
        fit_s = time.time() - t0
        t1 = time.perf_counter()
        Pva = full_proba(m, Xva)
        pred_ms = 1000 * (time.perf_counter() - t1) / max(len(Xva), 1)
        out[name] = {"model": m, "cv_macro_f1_mean": float(np.mean(cv_scores)) if cv_scores else float("nan"),
                     "cv_macro_f1_std": float(np.std(cv_scores)) if cv_scores else float("nan"),
                     "val": _metrics(yva, Pva), "fit_seconds": round(fit_s, 1), "predict_ms_per_slot": round(pred_ms, 4)}
        log.info("stage-2 %s: CV macro-F1 %.3f, val macro-F1 %.3f (%.0fs)", name, out[name]["cv_macro_f1_mean"],
                 out[name]["val"]["macro_f1"], fit_s)
    return out


def permutation_importance_table(model, va: pd.DataFrame, seed: int, n_repeats: int = 5) -> list[dict]:
    from sklearn.inspection import permutation_importance

    X, y = xy(va)
    if len(np.unique(y)) < 2:
        return []
    r = permutation_importance(model, X, y, scoring="f1_macro", n_repeats=n_repeats, random_state=seed, n_jobs=1)
    order = np.argsort(-r.importances_mean)
    return [{"feature": FEATURE_COLUMNS[i], "importance_mean": float(r.importances_mean[i]),
             "importance_std": float(r.importances_std[i])} for i in order]


# ------------------------------------------------------------------------------------------------
# (b) CNN on slot crops
# ------------------------------------------------------------------------------------------------
def _torch_home() -> None:
    import os

    os.environ.setdefault("TORCH_HOME", str(get_paths().models / "pretrained" / "torch"))


def make_cnn(n_classes: int = len(LABELS), pretrained: bool = True):
    import torch.nn as nn
    from torchvision.models import MobileNet_V3_Small_Weights, mobilenet_v3_small

    _torch_home()
    m = mobilenet_v3_small(weights=MobileNet_V3_Small_Weights.IMAGENET1K_V1 if pretrained else None)
    m.classifier[3] = nn.Linear(m.classifier[3].in_features, n_classes)
    return m


CNN_INPUT = 96
_MEAN = np.array([0.485, 0.456, 0.406], np.float32)
_STD = np.array([0.229, 0.224, 0.225], np.float32)


def crops_to_tensor(crops: np.ndarray):
    """BGR uint8 crops (N, h, w, 3) → normalised float tensor (N, 3, 96, 96)."""
    import cv2
    import torch

    if len(crops) == 0:
        return torch.zeros((0, 3, CNN_INPUT, CNN_INPUT))
    arr = np.stack([cv2.resize(c, (CNN_INPUT, CNN_INPUT), interpolation=cv2.INTER_LINEAR)[:, :, ::-1] for c in crops])
    arr = (arr.astype(np.float32) / 255.0 - _MEAN) / _STD
    return torch.from_numpy(arr.transpose(0, 3, 1, 2).copy())


def cnn_proba(model, crops: np.ndarray, temperature: float = 1.0, batch: int = 256) -> np.ndarray:
    import torch

    model.eval()
    out = []
    with torch.no_grad():
        for i in range(0, len(crops), batch):
            logits = model(crops_to_tensor(crops[i:i + batch]))
            out.append(torch.softmax(logits / temperature, dim=1).numpy())
    return np.concatenate(out) if out else np.zeros((0, len(LABELS)))


def fit_temperature(logits: np.ndarray, y: np.ndarray) -> float:
    """Temperature scaling on val (calibration): the T that minimises the negative log-likelihood."""
    from scipy.optimize import minimize_scalar

    def nll(T: float) -> float:
        z = logits / T
        z = z - z.max(1, keepdims=True)
        logp = z - np.log(np.exp(z).sum(1, keepdims=True))
        return float(-logp[np.arange(len(y)), y].mean())

    if len(y) == 0:
        return 1.0
    return float(minimize_scalar(nll, bounds=(0.3, 10.0), method="bounded").x)


def train_cnn(tr: pd.DataFrame, va: pd.DataFrame, crops: np.ndarray, cfg: dict, seed: int) -> dict:
    import torch
    from torch.utils.data import DataLoader, TensorDataset, WeightedRandomSampler

    from jewelinspect.preprocess.augment import train_augmenter

    set_seed(seed)
    torch.set_num_threads(int(cfg.get("threads", 8)))
    ytr = tr["label"].map(LABEL_INDEX).to_numpy()
    yva = va["label"].map(LABEL_INDEX).to_numpy()
    ctr = crops[tr["crop_idx"].astype(int).to_numpy()]
    cva = crops[va["crop_idx"].astype(int).to_numpy()]
    # class-balanced sampling: each epoch sees rare defects as often as ok stones (capped repetition)
    counts = np.bincount(ytr, minlength=len(LABELS)).astype(float)
    w = 1.0 / np.maximum(counts[ytr], 1.0)
    n_per_epoch = int(cfg.get("samples_per_epoch", min(len(ytr), 8000)))
    sampler = WeightedRandomSampler(torch.as_tensor(w, dtype=torch.double), n_per_epoch, replacement=True,
                                    generator=torch.Generator().manual_seed(seed))
    aug = train_augmenter(seed)
    model = make_cnn(pretrained=bool(cfg.get("pretrained", True)))
    opt = torch.optim.AdamW(model.parameters(), lr=float(cfg.get("lr", 1e-3)), weight_decay=1e-4)
    epochs = int(cfg.get("epochs", 5))
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=max(1, epochs))
    loss_fn = torch.nn.CrossEntropyLoss(label_smoothing=0.05)
    idx_ds = TensorDataset(torch.arange(len(ytr)))
    loader = DataLoader(idx_ds, batch_size=int(cfg.get("batch", 64)), sampler=sampler, num_workers=0)
    best = (-1.0, None, 0)
    history = []
    t0 = time.time()
    for ep in range(epochs):
        model.train()
        tot = 0.0
        for (bi,) in loader:
            b = bi.numpy()
            batch_crops = np.stack([aug(image=ctr[i])["image"] for i in b])  # augmentation: train only
            x = crops_to_tensor(batch_crops)
            yb = torch.as_tensor(ytr[b], dtype=torch.long)
            opt.zero_grad()
            loss = loss_fn(model(x), yb)
            loss.backward()
            opt.step()
            tot += float(loss.detach()) * len(b)
        sched.step()
        P = cnn_proba(model, cva)
        f1 = _metrics(yva, P)["macro_f1"]
        history.append({"epoch": ep + 1, "train_loss": tot / n_per_epoch, "val_macro_f1": f1})
        log.info("CNN epoch %d: loss %.3f val macro-F1 %.3f", ep + 1, tot / n_per_epoch, f1)
        if f1 > best[0]:
            best = (f1, {k: v.clone() for k, v in model.state_dict().items()}, ep + 1)
    model.load_state_dict(best[1])
    # calibration: temperature on val logits
    model.eval()
    with torch.no_grad():
        logits = torch.cat([model(crops_to_tensor(cva[i:i + 256])) for i in range(0, len(cva), 256)]).numpy() \
            if len(cva) else np.zeros((0, len(LABELS)))
    T = fit_temperature(logits, yva)
    t1 = time.perf_counter()
    Pva = cnn_proba(model, cva, T)
    pred_ms = 1000 * (time.perf_counter() - t1) / max(len(cva), 1)
    return {"model": model, "temperature": T, "best_epoch": best[2], "history": history,
            "val": _metrics(yva, Pva), "fit_seconds": round(time.time() - t0, 1), "predict_ms_per_slot": round(pred_ms, 3)}


# ------------------------------------------------------------------------------------------------
# (c) fusion + training driver
# ------------------------------------------------------------------------------------------------
def choose_fusion_weight(P_cls: np.ndarray, P_cnn: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    best = (0.5, -1.0)
    for w in np.linspace(0, 1, 11):
        f1 = _metrics(y, w * P_cls + (1 - w) * P_cnn)["macro_f1"]
        if f1 > best[1] + 1e-9:
            best = (float(w), f1)
    return best


def train_stage2(mode: str, seed: int | None = None) -> dict:
    import joblib
    import torch

    cfg = load_config("train_stage2", mode)
    seed = int(cfg["seed"] if seed is None else seed)
    set_seed(seed)
    p = get_paths()
    df, crops = load_table(cfg["dataset"], float(cfg.get("max_reg_err", 0.25)))
    tr_all = df[df["split"] == "train"]
    tr = tr_all[tr_all["reg_good"]]
    va = df[(df["split"] == "val") & df["reg_good"]]
    out_dir = p.models / "stage2" / mode
    out_dir.mkdir(parents=True, exist_ok=True)
    summary: dict = {"mode": mode, "dataset": cfg["dataset"], "data_source": "synthetic", "seed": seed,
                     "detector_used_for_features": sorted(df["detector"].dropna().unique().tolist()),
                     "n_train_rows": int(len(tr)), "n_train_excluded_bad_registration": int(len(tr_all) - len(tr)),
                     "n_val_rows": int(len(va)), "train_label_counts": tr["label"].value_counts().to_dict(),
                     "val_label_counts": va["label"].value_counts().to_dict(), "labels": LABELS,
                     "features": list(FEATURE_COLUMNS)}
    cls = train_classical(tr, va, seed, int(cfg.get("cv_splits", 5)), tuple(cfg.get("classical_models", CLASSICAL)))
    summary["classical"] = {k: {kk: vv for kk, vv in v.items() if kk != "model"} for k, v in cls.items()}
    best_name = max(cls, key=lambda k: cls[k]["cv_macro_f1_mean"] if np.isfinite(cls[k]["cv_macro_f1_mean"]) else -1)
    summary["best_classical"] = best_name
    summary["permutation_importance"] = permutation_importance_table(cls[best_name]["model"], va, seed)
    for k, v in cls.items():
        joblib.dump(v["model"], out_dir / f"classical_{k}.joblib")
    cnn = None
    if crops is not None and len(tr) and bool(cfg.get("cnn", True)):
        cnn = train_cnn(tr, va, crops, cfg.get("cnn_cfg", {}), seed)
        torch.save({"state_dict": cnn["model"].state_dict(), "temperature": cnn["temperature"], "labels": LABELS,
                    "input": CNN_INPUT}, out_dir / "cnn_mobilenetv3s.pt")
        summary["cnn"] = {k: v for k, v in cnn.items() if k != "model"}
        Xva, yva = xy(va)
        P_cls = full_proba(cls[best_name]["model"], Xva)
        P_cnn = cnn_proba(cnn["model"], crops[va["crop_idx"].astype(int).to_numpy()], cnn["temperature"])
        w, f1 = choose_fusion_weight(P_cls, P_cnn, yva)
        summary["fusion"] = {"weight_classical": w, "val": _metrics(yva, w * P_cls + (1 - w) * P_cnn)}
    else:
        summary["cnn"] = {"skipped": "no slot crops available" if crops is None else "disabled"}
    (out_dir / "stage2.json").write_text(json.dumps(
        {"best_classical": best_name, "fusion_weight": summary.get("fusion", {}).get("weight_classical"),
         "cnn": cnn is not None, "temperature": cnn["temperature"] if cnn else None, "labels": LABELS,
         "features": list(FEATURE_COLUMNS)}, indent=1), encoding="utf-8")
    p.results.mkdir(parents=True, exist_ok=True)
    (p.results / f"train_stage2_{mode}.json").write_text(json.dumps(summary, indent=1, default=float), encoding="utf-8")
    from jewelinspect.models.detector import write_registry

    write_registry("stage2", {"path": str(out_dir.relative_to(p.root)).replace("\\", "/"), "mode": mode,
                              "data_source": "synthetic"})
    return summary


# ------------------------------------------------------------------------------------------------
# Inference
# ------------------------------------------------------------------------------------------------
class Stage2:
    """Second opinion per slot: P(label) from features (classical), crop (CNN) or both (fusion)."""

    def __init__(self, model_dir: Path, kind: str = "fusion"):
        import joblib

        self.dir = Path(model_dir)
        meta = json.loads((self.dir / "stage2.json").read_text(encoding="utf-8"))
        self.meta = meta
        self.classical = joblib.load(self.dir / f"classical_{meta['best_classical']}.joblib")
        self.cnn = None
        self.T = 1.0
        if meta.get("cnn") and kind in ("fusion", "cnn", "auto") and (self.dir / "cnn_mobilenetv3s.pt").exists():
            import torch

            ck = torch.load(self.dir / "cnn_mobilenetv3s.pt", map_location="cpu", weights_only=False)
            self.cnn = make_cnn(pretrained=False)
            self.cnn.load_state_dict(ck["state_dict"])
            self.cnn.eval()
            self.T = float(ck.get("temperature", 1.0))
        if kind == "auto":
            kind = "fusion" if self.cnn is not None else "classical"
        if kind in ("fusion", "cnn") and self.cnn is None:
            kind = "classical"
        self.kind = kind
        self.w = float(meta.get("fusion_weight") if meta.get("fusion_weight") is not None else 0.5)
        self.name = f"stage2-{kind}"
        self.version = self.dir.name
        pre = load_config("default")["preprocess"]
        self.k, self.size = float(pre.get("crop_k", 2.0)), int(pre.get("crop_size", 64))

    def proba(self, features: list[dict], crops: np.ndarray | None) -> np.ndarray:
        X = np.stack([feature_vector(f) for f in features]) if features else np.zeros((0, len(FEATURE_COLUMNS)))
        P_cls = full_proba(self.classical, X)
        if self.kind == "classical" or crops is None or self.cnn is None:
            return P_cls
        P_cnn = cnn_proba(self.cnn, crops, self.T)
        return P_cnn if self.kind == "cnn" else self.w * P_cls + (1 - self.w) * P_cnn

    def predict_slot(self, img: np.ndarray, xy_: tuple[float, float], dexp: float, slot, features: dict | None = None
                     ) -> dict[str, float]:
        from jewelinspect.preprocess.tiles import slot_crop

        crop = slot_crop(img, xy_[0], xy_[1], dexp, self.k, self.size)[None] if self.kind != "classical" else None
        P = self.proba([features or {}], crop)[0]
        return {k: float(v) for k, v in zip(LABELS, P)}


_CACHE: dict = {}


def load_default_stage2(kind: str = "auto") -> Stage2 | None:
    from jewelinspect.models.detector import read_registry, resolve_model_path

    entry = read_registry().get("stage2", {})
    d = resolve_model_path(entry.get("path"))
    if d is None:
        demo = get_paths().demo_models / "stage2"
        d = demo if (demo / "stage2.json").exists() else None
    if d is None:
        return None
    key = (str(d), kind)
    if key not in _CACHE:
        _CACHE[key] = Stage2(d, kind)
    return _CACHE[key]
