"""Static matplotlib figures for reports, notebooks and the paper.

Every figure title carries its data source (synthetic / real / simulated-demo), as the rules require.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

STRATEGY_COLOURS = {"A": "#4C72B0", "B": "#DD8452", "auto": "#55A868"}


def registration_figure(df: pd.DataFrame, path: Path, title_suffix: str = "", source: str = "synthetic") -> Path:
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.2))
    for ax, by in zip(axes, ("lighting", "view_bin", "design")):
        keys = sorted(df[by].unique())
        x = np.arange(len(keys))
        for i, s in enumerate(("A", "B", "auto")):
            rates = [df.loc[df[by] == k, f"{s}_fail"].mean() for k in keys]
            ax.bar(x + (i - 1) * 0.27, rates, 0.27, label=f"Strategy {s}", color=STRATEGY_COLOURS[s])
        ax.set_xticks(x)
        ax.set_xticklabels(keys, rotation=45 if by == "design" else 0, ha="right" if by == "design" else "center")
        ax.set_ylim(0, 1)
        ax.set_ylabel("failure rate (error > 0.25 × diameter)")
        ax.set_title(f"by {by}")
        ax.grid(axis="y", alpha=0.3)
    axes[0].legend()
    fig.suptitle(f"Registration failure rate — data: {source} ({title_suffix}, n={len(df)} images)")
    fig.tight_layout()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return path


def preprocessing_figure(image_path: Path, design_id: str, path: Path, designs_root: Path | None = None,
                         source: str = "synthetic", detector: str = "auto") -> Path:
    """One image through every preprocessing stage (rubric point 1): original → gray-world → CLAHE →
    glare mask → piece mask → detections + registered spec slots → slot crops (k × diameter)."""
    import cv2

    from jewelinspect.inspect.factory import build_inspector
    from jewelinspect.preprocess.color import clahe_l, gray_world
    from jewelinspect.viz.overlays import SLOT_COLOURS

    insp = build_inspector(design_id, detector=detector, stage2="none", anomaly="none", designs_root=designs_root)
    res, art = insp.inspect_full(image_path, data_source=source)
    img = art.image
    gw = gray_world(img)
    cl = clahe_l(gw, insp.pre.get("clahe_clip", 2.0), int(insp.pre.get("clahe_tile", 8)))
    reg = img.copy()
    for d in art.detections:
        if d.cls in ("stone", "empty_setting"):
            x1, y1, x2, y2 = map(int, d.bbox)
            cv2.rectangle(reg, (x1, y1), (x2, y2), (255, 255, 0) if d.cls == "stone" else (0, 0, 255), 1)
    for v in res.slots:
        cv2.circle(reg, (int(v.expected_xy[0]), int(v.expected_xy[1])), int(v.expected_diameter / 2),
                   SLOT_COLOURS.get(v.status, (200, 200, 200)), 2)
    k = float(insp.pre.get("crop_k", 2.0))
    crops = []
    for v in res.slots[:12]:
        x, y, r = v.expected_xy[0], v.expected_xy[1], k * v.expected_diameter / 2
        pad = cv2.copyMakeBorder(img, int(r) + 2, int(r) + 2, int(r) + 2, int(r) + 2, cv2.BORDER_REFLECT)
        c = pad[int(y):int(y + 2 * r) + 1, int(x):int(x + 2 * r) + 1]
        crops.append(cv2.resize(c, (64, 64)) if c.size else np.zeros((64, 64, 3), np.uint8))
    while len(crops) % 4:
        crops.append(np.zeros((64, 64, 3), np.uint8))
    grid = np.vstack([np.hstack(crops[i:i + 4]) for i in range(0, len(crops), 4)]) if crops else np.zeros((64, 64, 3), np.uint8)
    panels = [("1 original", img), ("2 gray-world colour constancy", gw), ("3 CLAHE on L (Lab)", cl),
              ("4 glare mask (high V, low S)", art.glare), ("5 piece mask (Otsu on colour distance)", art.piece),
              (f"6 detections + registered slots ({res.registration.method})", reg),
              (f"7 slot crops ({k:g} × diameter, first {min(12, len(res.slots))})", grid)]
    fig, axes = plt.subplots(2, 4, figsize=(18, 9))
    for ax, (title, im) in zip(axes.ravel(), panels):
        if im.ndim == 2:
            ax.imshow(im, cmap="gray")
        else:
            ax.imshow(cv2.cvtColor(im, cv2.COLOR_BGR2RGB))
        ax.set_title(title, fontsize=10)
        ax.axis("off")
    ax = axes.ravel()[-1]
    ax.axis("off")
    txt = (f"design {design_id}\nimage {Path(image_path).name}\n"
           f"quality flags: {', '.join(res.quality_flags) or 'none'}\n"
           f"registration: residual {res.registration.residual_norm:.3f}, inliers {res.registration.inlier_ratio:.0%},\n"
           f"silhouette IoU {res.registration.silhouette_iou or 0:.2f}\n"
           f"stones found {res.found_count}/{res.expected_count}\n"
           f"latency (ms): " + ", ".join(f"{k_} {v_:.0f}" for k_, v_ in res.latency_ms.items() if k_ != "total"))
    ax.text(0.0, 0.95, txt, va="top", fontsize=9, family="monospace")
    fig.suptitle(f"Preprocessing pipeline — data: {source} (detector: {insp.detector.name})")
    fig.tight_layout()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=110)
    plt.close(fig)
    return path
