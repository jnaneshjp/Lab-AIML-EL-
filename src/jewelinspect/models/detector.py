"""YOLO detector (stones, empty settings, prong defects, scratches): training and inference.

- Primary model: Ultralytics YOLO26n; comparison model: YOLO11n — same data, seed and epochs (E1).
- Optional SAHI sliced inference [7] for tiny stones: the photo is cut into overlapping tiles, each tile is
  run at the detector's input size (so a 1.5%-wide accent stone becomes ~2× bigger), boxes are merged.
- Output folders are explicit (``models/detector/<model>_<mode>/``), never a stray ``runs/`` folder.

Licence note: Ultralytics is AGPL-3.0 (README).
"""

from __future__ import annotations

import json
import logging
import shutil
import time
from pathlib import Path

import numpy as np

from jewelinspect.config import file_sha256, get_paths, load_config
from jewelinspect.schemas import DET_CLASSES, DesignSpec, Detection

log = logging.getLogger(__name__)
REGISTRY = "registry.json"


def _ultralytics_offline() -> None:
    """No analytics, and keep Ultralytics' own folders inside models/ (DECISIONS D11)."""
    from ultralytics import settings

    p = get_paths()
    try:
        settings.update({"sync": False, "weights_dir": str(p.models / "pretrained"), "runs_dir": str(p.models / "detector")})
    except Exception:  # noqa: BLE001 - settings keys differ slightly between versions
        settings.update({"sync": False})


# ------------------------------------------------------------------------------------------------
# Registry: which trained model is "the" detector / stage-2 / anomaly model
# ------------------------------------------------------------------------------------------------
def read_registry() -> dict:
    p = get_paths().models / REGISTRY
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def write_registry(key: str, entry: dict) -> None:
    """Register a model as the default. A ``quick`` model never replaces a ``standard``/``full`` one (quick runs are
    for tests and must not silently downgrade the demo)."""
    p = get_paths().models / REGISTRY
    reg = read_registry()
    if entry.get("mode") == "quick" and reg.get(key, {}).get("mode") in ("standard", "full"):
        return
    reg[key] = entry
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(reg, indent=1), encoding="utf-8")


def resolve_model_path(rel: str | None) -> Path | None:
    if not rel:
        return None
    p = Path(rel)
    if not p.is_absolute():
        p = get_paths().root / p
    return p if p.exists() else None


# ------------------------------------------------------------------------------------------------
# Training
# ------------------------------------------------------------------------------------------------
def _dataset_yaml(dataset: Path, out: Path) -> Path:
    """Write a YOLO data YAML with an absolute, portable path (the repo may live anywhere)."""
    import yaml

    out.parent.mkdir(parents=True, exist_ok=True)
    data = {"path": str(Path(dataset).resolve()).replace("\\", "/"), "train": "images/train", "val": "images/val",
            "test": "images/test", "names": dict(enumerate(DET_CLASSES))}
    out.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return out


def train_yolo(model: str, mode: str, seed: int | None = None) -> dict:
    """Fine-tune a COCO-pretrained YOLO on the synthetic training split. Returns a summary dict."""
    from ultralytics import YOLO

    _ultralytics_offline()
    cfg = load_config("train_detector", mode)
    seed = int(cfg["seed"] if seed is None else seed)
    p = get_paths()
    dataset = p.synth / cfg["dataset"]
    if not (dataset / "images" / "train").exists():
        raise FileNotFoundError(f"{dataset} not found: run `python -m jewelinspect synth --{cfg['dataset']}` first")
    weights = p.models / "pretrained" / f"{model}.pt"
    if not weights.exists():
        raise FileNotFoundError(f"{weights} missing (download {model}.pt from the Ultralytics GitHub releases)")
    run = f"{model}_{mode}"
    out_root = p.models / "detector"
    data_yaml = _dataset_yaml(dataset, out_root / f"data_{cfg['dataset']}.yaml")
    t0 = time.time()
    yolo = YOLO(str(weights))
    yolo.train(data=str(data_yaml), epochs=int(cfg["epochs"]), imgsz=int(cfg["imgsz"]), batch=int(cfg["batch"]),
               workers=0, device="cpu", seed=seed, deterministic=True, project=str(out_root), name=run,
               exist_ok=True, plots=False, fraction=float(cfg.get("fraction", 1.0)), patience=int(cfg.get("patience", 50)),
               close_mosaic=int(cfg.get("close_mosaic", 2)), cos_lr=bool(cfg.get("cos_lr", False)),
               mosaic=float(cfg.get("mosaic", 1.0)), amp=False, verbose=False, val=True,
               cache=cfg.get("cache", False))
    secs = time.time() - t0
    run_dir = out_root / run
    best = run_dir / "weights" / "best.pt"
    if not best.exists():
        best = run_dir / "weights" / "last.pt"
    metrics = {}
    csv = run_dir / "results.csv"
    if csv.exists():
        import pandas as pd

        df = pd.read_csv(csv)
        df.columns = [c.strip() for c in df.columns]
        last = df.iloc[-1].to_dict()
        metrics = {k: float(v) for k, v in last.items() if isinstance(v, (int, float))}
    summary = {"model": model, "mode": mode, "dataset": cfg["dataset"], "data_source": "synthetic", "seed": seed,
               "epochs": int(cfg["epochs"]), "imgsz": int(cfg["imgsz"]), "batch": int(cfg["batch"]),
               "fraction": float(cfg.get("fraction", 1.0)), "train_seconds": round(secs, 1),
               "weights": str(best.relative_to(p.root)).replace("\\", "/"), "weights_sha256": file_sha256(best)[:12],
               "final_val_metrics": metrics}
    (p.results).mkdir(parents=True, exist_ok=True)
    (p.results / f"train_detector_{run}.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    return summary


def register_detector(summary: dict, demo: bool = False) -> None:
    """Make a trained model the default detector; optionally copy it to models/demo/ (committed, small)."""
    p = get_paths()
    entry = {"path": summary["weights"], "model": summary["model"], "mode": summary["mode"],
             "sha256": summary["weights_sha256"], "data_source": "synthetic"}
    if demo:
        src = resolve_model_path(summary["weights"])
        dst = p.demo_models / f"detector_{summary['model']}.pt"
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        entry["demo_path"] = str(dst.relative_to(p.root)).replace("\\", "/")
    write_registry("detector", entry)


# ------------------------------------------------------------------------------------------------
# Inference
# ------------------------------------------------------------------------------------------------
class YoloDetector:
    """Wraps a trained YOLO; optionally SAHI-sliced. Implements the pipeline's DetectorLike protocol."""

    def __init__(self, weights: Path, conf: float = 0.15, imgsz: int = 640, sahi: bool = False,
                 slice_size: int = 320, overlap: float = 0.2, name: str | None = None):
        from ultralytics import YOLO

        _ultralytics_offline()
        self.weights = Path(weights)
        self.model = YOLO(str(self.weights))
        self.conf = conf
        self.imgsz = imgsz
        self.sahi = sahi
        self.slice_size = slice_size
        self.overlap = overlap
        stem = name or (self.weights.parent.parent.name if self.weights.parent.name == "weights" else self.weights.stem)
        self.name = f"{stem}{'+sahi' if sahi else ''}"
        self.version = file_sha256(self.weights)[:8]
        self._sahi_model = None
        self.names = {int(k): v for k, v in self.model.names.items()}

    def _to_dets(self, boxes: np.ndarray, confs: np.ndarray, clss: np.ndarray) -> list[Detection]:
        out = []
        for b, c, k in zip(boxes, confs, clss):
            name = self.names.get(int(k), "stone")
            if name not in DET_CLASSES:
                continue
            x1, y1, x2, y2 = (float(v) for v in b)
            if x2 - x1 < 1 or y2 - y1 < 1:
                continue
            out.append(Detection(cls=name, bbox=(x1, y1, x2, y2), conf=float(min(max(c, 0.0), 1.0)),
                                 source="sahi" if self.sahi else "detector"))
        return out

    def detect(self, img: np.ndarray, spec: DesignSpec | None = None, piece: np.ndarray | None = None) -> list[Detection]:
        if self.sahi:
            return self._detect_sahi(img)
        r = self.model.predict(img, imgsz=self.imgsz, conf=self.conf, verbose=False, device="cpu")[0]
        if r.boxes is None or len(r.boxes) == 0:
            return []
        return self._to_dets(r.boxes.xyxy.cpu().numpy(), r.boxes.conf.cpu().numpy(), r.boxes.cls.cpu().numpy())

    def _detect_sahi(self, img: np.ndarray) -> list[Detection]:
        from sahi import AutoDetectionModel
        from sahi.predict import get_sliced_prediction

        if self._sahi_model is None:
            self._sahi_model = AutoDetectionModel.from_pretrained(
                model_type="ultralytics", model_path=str(self.weights), confidence_threshold=self.conf,
                device="cpu", image_size=self.imgsz)
        rgb = np.ascontiguousarray(img[:, :, ::-1])
        res = get_sliced_prediction(rgb, self._sahi_model, slice_height=self.slice_size, slice_width=self.slice_size,
                                    overlap_height_ratio=self.overlap, overlap_width_ratio=self.overlap,
                                    perform_standard_pred=True, postprocess_type="NMS", postprocess_match_metric="IOU",
                                    postprocess_match_threshold=0.5, verbose=0)
        preds = res.object_prediction_list
        if not preds:
            return []
        boxes = np.array([p.bbox.to_xyxy() for p in preds], float)
        confs = np.array([p.score.value for p in preds], float)
        clss = np.array([p.category.id for p in preds], int)
        return self._to_dets(boxes, confs, clss)


_CACHE: dict[tuple, YoloDetector] = {}


def default_weights() -> Path | None:
    """Registered detector weights, else the committed demo weights, else None."""
    entry = read_registry().get("detector", {})
    for key in ("path", "demo_path"):
        p = resolve_model_path(entry.get(key))
        if p is not None:
            return p
    demo = sorted(get_paths().demo_models.glob("detector_*.pt"))
    return demo[0] if demo else None


def load_default_detector(sahi: bool | None = None) -> YoloDetector | None:
    """The detector the inspector uses by default (cached); None when no weights exist (→ classical)."""
    w = default_weights()
    if w is None:
        return None
    cfg = load_config("default").get("inspect", {})
    use_sahi = bool(cfg.get("sahi", False)) if sahi is None else sahi
    key = (str(w), use_sahi)
    if key not in _CACHE:
        _CACHE[key] = YoloDetector(w, conf=float(cfg.get("det_conf", 0.15)), sahi=use_sahi,
                                   slice_size=int(cfg.get("sahi_slice", 320)), overlap=float(cfg.get("sahi_overlap", 0.2)))
    return _CACHE[key]
