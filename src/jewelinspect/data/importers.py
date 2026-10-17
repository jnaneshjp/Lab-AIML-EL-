"""Annotation importers/exporters: Label Studio JSON, COCO and YOLO ↔ one internal format.

Why one internal format: the team may label in Label Studio, receive COCO from another tool, or reuse
YOLO files; everything downstream (validation, features, training) reads the same ``ImageAnn``.
Every converter has a matching writer so round-trip tests can prove nothing is lost.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path

from jewelinspect.schemas import DET_CLASSES

LS_RECT = "label"
LS_STATUS = "slot_status"
LS_SLOT = "slot_id"
LS_DECISION = "image_decision"


@dataclass
class BoxAnn:
    cls: str
    bbox: tuple[float, float, float, float]  # x1, y1, x2, y2 in pixels
    slot_id: str | None = None
    status: str | None = None
    score: float | None = None  # only for model / spec pre-labels


@dataclass
class ImageAnn:
    image: str
    width: int
    height: int
    boxes: list[BoxAnn] = field(default_factory=list)
    decision: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def _r(v: float, nd: int = 3) -> float:
    return round(float(v), nd)


# ---------------------------------------------------------------------------------------------- YOLO
def read_yolo(label_path: Path, image_name: str, width: int, height: int) -> ImageAnn:
    boxes = []
    text = Path(label_path).read_text(encoding="utf-8") if Path(label_path).exists() else ""
    for line in text.splitlines():
        c, cx, cy, w, h = line.split()[:5]
        cx, cy, w, h = float(cx) * width, float(cy) * height, float(w) * width, float(h) * height
        boxes.append(BoxAnn(DET_CLASSES[int(c)], (_r(cx - w / 2), _r(cy - h / 2), _r(cx + w / 2), _r(cy + h / 2))))
    return ImageAnn(image_name, width, height, boxes)


def write_yolo(ann: ImageAnn, label_path: Path) -> None:
    lines = []
    for b in ann.boxes:
        x1, y1, x2, y2 = b.bbox
        lines.append(f"{DET_CLASSES.index(b.cls)} {(x1 + x2) / 2 / ann.width:.6f} {(y1 + y2) / 2 / ann.height:.6f} "
                     f"{(x2 - x1) / ann.width:.6f} {(y2 - y1) / ann.height:.6f}")
    Path(label_path).parent.mkdir(parents=True, exist_ok=True)
    Path(label_path).write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")


# ---------------------------------------------------------------------------------------------- COCO
def read_coco(path: Path) -> list[ImageAnn]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    cats = {c["id"]: c["name"] for c in data["categories"]}
    anns: dict[int, ImageAnn] = {im["id"]: ImageAnn(im["file_name"], im["width"], im["height"]) for im in data["images"]}
    for a in data["annotations"]:
        x, y, w, h = a["bbox"]
        anns[a["image_id"]].boxes.append(BoxAnn(cats[a["category_id"]], (_r(x), _r(y), _r(x + w), _r(y + h)),
                                                a.get("slot_id"), a.get("slot_status")))
    return list(anns.values())


def write_coco(anns: list[ImageAnn], path: Path) -> None:
    cats = [{"id": i + 1, "name": c} for i, c in enumerate(DET_CLASSES)]
    images, annotations = [], []
    aid = 1
    for iid, ann in enumerate(anns, 1):
        images.append({"id": iid, "file_name": ann.image, "width": ann.width, "height": ann.height})
        for b in ann.boxes:
            x1, y1, x2, y2 = b.bbox
            rec = {"id": aid, "image_id": iid, "category_id": DET_CLASSES.index(b.cls) + 1,
                   "bbox": [x1, y1, x2 - x1, y2 - y1], "area": (x2 - x1) * (y2 - y1), "iscrowd": 0}
            if b.slot_id is not None:
                rec["slot_id"] = b.slot_id
            if b.status is not None:
                rec["slot_status"] = b.status
            annotations.append(rec)
            aid += 1
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps({"images": images, "annotations": annotations, "categories": cats}, indent=1),
                          encoding="utf-8")


# ------------------------------------------------------------------------------------- Label Studio
def _ls_results(ann: ImageAnn, include_score: bool = False) -> list[dict]:
    res = []
    for b in ann.boxes:
        rid = uuid.uuid5(uuid.NAMESPACE_OID, f"{ann.image}{b.bbox}{b.cls}").hex[:10]
        x1, y1, x2, y2 = b.bbox
        common = {"id": rid, "to_name": "image", "original_width": ann.width, "original_height": ann.height}
        geom = {"x": 100 * x1 / ann.width, "y": 100 * y1 / ann.height, "width": 100 * (x2 - x1) / ann.width,
                "height": 100 * (y2 - y1) / ann.height, "rotation": 0}
        rect = {**common, "from_name": LS_RECT, "type": "rectanglelabels", "value": {**geom, "rectanglelabels": [b.cls]}}
        if include_score and b.score is not None:
            rect["score"] = b.score
        res.append(rect)
        if b.status:
            res.append({**common, "from_name": LS_STATUS, "type": "choices", "value": {**geom, "choices": [b.status]}})
        if b.slot_id:
            res.append({**common, "from_name": LS_SLOT, "type": "textarea", "value": {**geom, "text": [b.slot_id]}})
    if ann.decision:
        res.append({"id": "decision", "from_name": LS_DECISION, "to_name": "image", "type": "choices",
                    "value": {"choices": [ann.decision]}})
    return res


def write_labelstudio(anns: list[ImageAnn], path: Path, as_predictions: bool = False, model_version: str = "") -> None:
    """Write Label Studio tasks. ``as_predictions=True`` writes pre-annotations for humans to correct."""
    tasks = []
    for ann in anns:
        body = {"result": _ls_results(ann, include_score=as_predictions)}
        task = {"data": {"image": ann.image}}
        if as_predictions:
            body["model_version"] = model_version
            task["predictions"] = [body]
        else:
            task["annotations"] = [body]
        tasks.append(task)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(tasks, indent=1), encoding="utf-8")


def read_labelstudio(path: Path) -> list[ImageAnn]:
    """Read a Label Studio JSON export (annotations; falls back to predictions if a task has none)."""
    tasks = json.loads(Path(path).read_text(encoding="utf-8"))
    out = []
    for t in tasks:
        image = str(t["data"].get("image", ""))
        blocks = t.get("annotations") or t.get("predictions") or [{"result": []}]
        results = blocks[-1].get("result", [])
        rects: dict[str, BoxAnn] = {}
        width = height = 0
        decision = None
        extras: dict[str, dict] = {}
        for r in results:
            if r.get("from_name") == LS_DECISION:
                decision = r["value"]["choices"][0]
                continue
            width, height = int(r.get("original_width", width)), int(r.get("original_height", height))
            v = r["value"]
            if r["type"] == "rectanglelabels":
                x1 = v["x"] / 100 * width
                y1 = v["y"] / 100 * height
                x2 = x1 + v["width"] / 100 * width
                y2 = y1 + v["height"] / 100 * height
                rects[r["id"]] = BoxAnn(v["rectanglelabels"][0], (_r(x1), _r(y1), _r(x2), _r(y2)), score=r.get("score"))
            else:
                extras.setdefault(r["id"], {})[r["from_name"]] = v
        for rid, ex in extras.items():
            if rid in rects:
                if LS_STATUS in ex:
                    rects[rid].status = ex[LS_STATUS]["choices"][0]
                if LS_SLOT in ex:
                    rects[rid].slot_id = ex[LS_SLOT]["text"][0]
        out.append(ImageAnn(image, width, height, list(rects.values()), decision))
    return out
