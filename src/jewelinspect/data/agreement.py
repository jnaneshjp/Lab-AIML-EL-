"""Inter-annotator agreement for the double-annotated 10% of real images.

- Boxes: IoU-matched F1 — annotator B's boxes are matched one-to-one to annotator A's boxes of the same
  class (Hungarian on 1 − IoU, IoU ≥ 0.5). F1 = 2·matches / (|A| + |B|).
- Slot status: Cohen's κ on slots that both annotators labelled. κ corrects raw agreement for the
  agreement expected by chance (κ = 1 perfect, 0 = chance level).
"""

from __future__ import annotations

import numpy as np
from scipy.optimize import linear_sum_assignment
from sklearn.metrics import cohen_kappa_score

from jewelinspect.data.importers import ImageAnn


def iou(a, b) -> float:
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0


def box_f1(a: list[ImageAnn], b: list[ImageAnn], thr: float = 0.5) -> dict:
    by_img = {x.image: x for x in b}
    matched = n_a = n_b = 0
    for x in a:
        y = by_img.get(x.image)
        n_a += len(x.boxes)
        if y is None:
            continue
        n_b += len(y.boxes)
        for cls in {bb.cls for bb in x.boxes} | {bb.cls for bb in y.boxes}:
            pa = [bb.bbox for bb in x.boxes if bb.cls == cls]
            pb = [bb.bbox for bb in y.boxes if bb.cls == cls]
            if not pa or not pb:
                continue
            m = np.array([[iou(p, q) for q in pb] for p in pa])
            r, c = linear_sum_assignment(-m)
            matched += int((m[r, c] >= thr).sum())
    f1 = 2 * matched / (n_a + n_b) if (n_a + n_b) else 1.0
    return {"f1": f1, "matched": matched, "n_a": n_a, "n_b": n_b}


def status_kappa(a: list[ImageAnn], b: list[ImageAnn]) -> dict:
    by_img = {x.image: x for x in b}
    ya, yb = [], []
    for x in a:
        y = by_img.get(x.image)
        if y is None:
            continue
        sb = {bb.slot_id: bb.status for bb in y.boxes if bb.slot_id and bb.status}
        for bb in x.boxes:
            if bb.slot_id in sb and bb.status:
                ya.append(bb.status)
                yb.append(sb[bb.slot_id])
    if not ya:
        return {"kappa": None, "n": 0, "raw_agreement": None}
    raw = float(np.mean(np.array(ya) == np.array(yb)))
    kappa = 1.0 if len(set(ya) | set(yb)) == 1 else float(cohen_kappa_score(ya, yb))
    return {"kappa": kappa, "n": len(ya), "raw_agreement": raw}
