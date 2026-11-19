"""Exploratory data analysis (rubric point 2): figures, computed insights, statistical tests.

Every figure function returns ``(path, insight)`` where the insight sentence is *computed from the data*
(f-strings with the measured numbers), never typed in by hand — so it stays true when the data change.
``run_eda`` writes ``reports/figures/eda_*.png``, ``reports/eda_summary.md`` and ``results/eda_<ds>.json``.
Every figure title carries the data source.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import cv2  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

log = logging.getLogger(__name__)
STATUS_ORDER = ["ok", "missing", "misaligned", "tilted", "wrong_stone", "prong_defect"]
STATUS_HEX = {"ok": "#4BB43C", "missing": "#E62828", "misaligned": "#FF8C00", "wrong_stone": "#963CB4",
              "tilted": "#D4B000", "prong_defect": "#FF00FF", "unverified": "#969696"}
SIZE_BINS = [0, 12, 24, 48, 1e9]
SIZE_LABELS = ["<12", "12-24", "24-48", ">48"]


@dataclass
class EdaContext:
    dataset: Path
    source: str
    manifest: pd.DataFrame
    metas: dict[str, dict]
    specs: dict
    features: pd.DataFrame | None
    features_note: str
    out: Path
    numbers: dict = field(default_factory=dict)


@dataclass
class Fig:
    key: str
    section: str
    path: Path
    insight: str


def _save(fig, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)
    return path


def _pct(x: float) -> str:
    return f"{100 * x:.1f}%"


# ------------------------------------------------------------------------------------------------
# Loading
# ------------------------------------------------------------------------------------------------
def load_context(dataset: Path, features_csv: Path | None, out: Path, source: str = "synthetic") -> EdaContext:
    from jewelinspect.config import get_paths
    from jewelinspect.designs.spec_io import load_spec
    from jewelinspect.synth.outputs import read_manifest

    dataset = Path(dataset)
    man = pd.DataFrame(read_manifest(dataset))
    clean = get_paths().processed / dataset.name / "clean_manifest.csv"
    if clean.exists():
        cm = pd.read_csv(clean)
        qcols = ["image_id", "keep", "flags"] + [c for c in cm.columns if c.startswith("q_")] + ["piece_area_frac"]
        man = man.merge(cm[[c for c in qcols if c in cm.columns]], on="image_id", how="left")
        man = man[man["keep"].fillna(True).astype(bool)]
    for c in ["n_stone", "n_empty_setting", "n_prong_defect", "n_scratch", "n_defects"]:
        man[c] = pd.to_numeric(man[c], errors="coerce").fillna(0).astype(int)
    man["tilt_deg"] = pd.to_numeric(man["tilt_deg"], errors="coerce")
    metas = {}
    for r in man.itertuples():
        metas[r.image_id] = json.loads((dataset / r.meta_path).read_text(encoding="utf-8"))
    specs = {d: load_spec(d, dataset / "designs") for d in sorted(man["design"].unique())}
    feats, note = None, "no stone_features.csv found"
    if features_csv is not None and Path(features_csv).exists():
        feats = pd.read_csv(features_csv, low_memory=False)
        feats = feats[feats["slot_id"].notna() & (feats["slot_id"].astype(str) != "")]
        note = (f"`{Path(features_csv).parent.name}/{Path(features_csv).name}` "
                f"(detector: {', '.join(map(str, feats['detector'].dropna().unique()))}, {len(feats)} slot rows)")
    return EdaContext(dataset, source, man, metas, specs, feats, note, out)


# ------------------------------------------------------------------------------------------------
# Composition
# ------------------------------------------------------------------------------------------------
def f_design_split(c: EdaContext) -> Fig:
    t = pd.crosstab(c.manifest["design"], c.manifest["split"])
    fig, ax = plt.subplots(figsize=(11, 4.5))
    t.plot(kind="bar", stacked=True, ax=ax, colormap="tab10")
    ax.set_ylabel("images")
    ax.set_title(f"Images per design and split — data: {c.source}")
    held = [d for d in t.index if t.loc[d].drop(labels=["test_unseen_design"], errors="ignore").sum() == 0]
    ins = (f"{len(c.manifest)} images over {len(t)} designs ({t.sum(axis=1).min()}–{t.sum(axis=1).max()} per design). "
           f"Held-out designs {', '.join(held) or 'none'} appear only in test_unseen_design, as the split rules require.")
    return Fig("eda_01_images_by_design_split", "composition", _save(fig, c.out / "eda_01_images_by_design_split.png"), ins)


def f_lighting_view(c: EdaContext) -> Fig:
    t = pd.crosstab(c.manifest["lighting"], c.manifest["view_bin"])
    fig, axes = plt.subplots(1, 2, figsize=(12, 4))
    im = axes[0].imshow(t.values, cmap="Blues")
    axes[0].set_xticks(range(t.shape[1]), t.columns)
    axes[0].set_yticks(range(t.shape[0]), t.index)
    for i in range(t.shape[0]):
        for j in range(t.shape[1]):
            axes[0].text(j, i, int(t.values[i, j]), ha="center", va="center", fontsize=9)
    axes[0].set_xlabel("view bin (tilt, degrees)")
    axes[0].set_title("lighting × view")
    fig.colorbar(im, ax=axes[0])
    ls = pd.crosstab(c.manifest["lighting"], c.manifest["split"])
    ls.plot(kind="bar", stacked=True, ax=axes[1], colormap="tab10")
    axes[1].set_title("lighting × split")
    fig.suptitle(f"Lighting and viewing conditions — data: {c.source}")
    l3_splits = sorted(ls.columns[ls.loc["L3"] > 0]) if "L3" in ls.index else []
    ins = (f"View bins hold {', '.join(f'{k}: {_pct(v)}' for k, v in (t.sum(0) / t.values.sum()).items())} of images. "
           f"L3 (harsh glare) occurs only in {', '.join(l3_splits) or 'no split'} — never in train/val.")
    return Fig("eda_02_lighting_view", "composition", _save(fig, c.out / "eda_02_lighting_view.png"), ins)


def _defect_table(c: EdaContext) -> pd.DataFrame:
    rows = []
    for iid, m in c.metas.items():
        for d in m.get("defects", []):
            rows.append({"image_id": iid, "split": m["split"], "type": d["type"], "role": d.get("role") or "-",
                         "level": d.get("level")})
        for s in m.get("surface_defects", []):
            if s.get("kind") != "scratch":
                rows.append({"image_id": iid, "split": m["split"], "type": f"unlabelled:{s.get('kind')}",
                             "role": "-", "level": None})
    return pd.DataFrame(rows)


def f_defect_types(c: EdaContext) -> Fig:
    d = _defect_table(c)
    t = pd.crosstab(d["type"], d["split"]) if len(d) else pd.DataFrame()
    fig, ax = plt.subplots(figsize=(11, 4.8))
    if len(t):
        t.loc[t.sum(axis=1).sort_values().index].plot(kind="barh", stacked=True, ax=ax, colormap="tab10")
    ax.set_xlabel("defect instances")
    ax.set_title(f"Defect types per split (incl. UNLABELLED surface anomalies) — data: {c.source}")
    tot = t.sum(axis=1).sort_values() if len(t) else pd.Series(dtype=float)
    unl = tot[[i for i in tot.index if i.startswith("unlabelled")]].sum() if len(tot) else 0
    c.numbers["defect_counts"] = tot.to_dict()
    ins = (f"Most frequent: {tot.index[-1]} ({int(tot.iloc[-1])}); rarest: {tot.index[0]} ({int(tot.iloc[0])}). "
           f"{int(unl)} unlabelled surface anomalies exist only in images/masks — the detector never sees a label for them (S3)."
           if len(tot) else "no defects")
    return Fig("eda_03_defect_types", "composition", _save(fig, c.out / "eda_03_defect_types.png"), ins)


def f_decisions(c: EdaContext) -> Fig:
    t = pd.crosstab(c.manifest["split"], c.manifest["gt_decision"], normalize="index")
    order = [k for k in ["PASS", "REWORK", "REJECT", "REVIEW"] if k in t.columns]
    cols = {"PASS": "#3CA03C", "REVIEW": "#FFB000", "REWORK": "#1E6EC8", "REJECT": "#D22828"}
    fig, ax = plt.subplots(figsize=(10, 4))
    t[order].plot(kind="bar", stacked=True, ax=ax, color=[cols[k] for k in order])
    ax.set_ylabel("share of images")
    ax.set_title(f"Ground-truth decision (policy applied to injected defects) per split — data: {c.source}")
    overall = c.manifest["gt_decision"].value_counts(normalize=True)
    c.numbers["gt_decision_share"] = overall.to_dict()
    ins = (f"Overall {', '.join(f'{k} {_pct(v)}' for k, v in overall.items())}. REJECT is rare, so decision metrics "
           f"need per-class reporting and bootstrap CIs, not accuracy alone.")
    return Fig("eda_04_decision_mix", "composition", _save(fig, c.out / "eda_04_decision_mix.png"), ins)


def f_backgrounds(c: EdaContext) -> Fig:
    metal = pd.Series({iid: m.get("metal") for iid, m in c.metas.items()})
    fig, axes = plt.subplots(1, 2, figsize=(12, 4))
    c.manifest["background"].value_counts().plot(kind="bar", ax=axes[0], color="#4C72B0")
    axes[0].set_title("backgrounds")
    metal.value_counts().plot(kind="bar", ax=axes[1], color="#C49A3A")
    axes[1].set_title("metal finishes")
    fig.suptitle(f"Backgrounds and metal finishes — data: {c.source}")
    tray = (c.manifest["background"] == "tray").mean()
    ins = (f"{len(c.manifest['background'].unique())} backgrounds ({_pct(tray)} on the ArUco tray) and "
           f"{metal.nunique()} metal finishes (most common {metal.value_counts().index[0]}, {_pct(metal.value_counts(normalize=True).iloc[0])}).")
    return Fig("eda_05_backgrounds_metals", "composition", _save(fig, c.out / "eda_05_backgrounds_metals.png"), ins)


# ------------------------------------------------------------------------------------------------
# Image statistics
# ------------------------------------------------------------------------------------------------
def _colour_stats(c: EdaContext) -> pd.DataFrame:
    if "_colour" in c.numbers:
        return c.numbers["_colour"]
    from jewelinspect.preprocess.color import gray_world

    rows = []
    for r in c.manifest.itertuples():
        img = cv2.imread(str(c.dataset / r.path), cv2.IMREAD_REDUCED_COLOR_4)
        if img is None:
            continue
        lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB).reshape(-1, 3).astype(np.float32)
        lab_gw = cv2.cvtColor(gray_world(img), cv2.COLOR_BGR2LAB).reshape(-1, 3).astype(np.float32)
        rows.append({"image_id": r.image_id, "lighting": r.lighting, "a": lab[:, 1].mean() - 128,
                     "b": lab[:, 2].mean() - 128, "a_gw": lab_gw[:, 1].mean() - 128, "b_gw": lab_gw[:, 2].mean() - 128})
    df = pd.DataFrame(rows)
    c.numbers["_colour"] = df
    return df


def f_brightness(c: EdaContext) -> Fig:
    m = c.manifest.dropna(subset=["q_mean_brightness"])
    Ls = sorted(m["lighting"].unique())
    fig, axes = plt.subplots(1, 2, figsize=(12, 4))
    axes[0].boxplot([m.loc[m["lighting"] == L, "q_mean_brightness"] for L in Ls], tick_labels=Ls)
    axes[0].set_title("mean brightness (grey level)")
    axes[1].boxplot([m.loc[m["lighting"] == L, "q_gray_std"] for L in Ls], tick_labels=Ls)
    axes[1].set_title("global contrast (grey std)")
    fig.suptitle(f"Brightness and contrast by lighting — data: {c.source}")
    med = m.groupby("lighting")["q_mean_brightness"].median()
    con = m.groupby("lighting")["q_gray_std"].median()
    ins = (f"Median brightness ranges from {med.min():.0f} ({med.idxmin()}) to {med.max():.0f} ({med.idxmax()}); "
           f"lowest contrast in {con.idxmin()} (std {con.min():.1f}). This motivates CLAHE and gray-world normalisation.")
    return Fig("eda_06_brightness_contrast", "image statistics", _save(fig, c.out / "eda_06_brightness_contrast.png"), ins)


def f_colour_cast(c: EdaContext) -> Fig:
    df = _colour_stats(c)
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5), sharex=True, sharey=True)
    for L, g in df.groupby("lighting"):
        axes[0].scatter(g["a"], g["b"], s=6, alpha=0.5, label=L)
        axes[1].scatter(g["a_gw"], g["b_gw"], s=6, alpha=0.5, label=L)
    for ax, t in zip(axes, ["raw image", "after gray-world"]):
        ax.axhline(0, c="k", lw=0.5)
        ax.axvline(0, c="k", lw=0.5)
        ax.set_xlabel("mean a* (green−/red+)")
        ax.set_ylabel("mean b* (blue−/yellow+)")
        ax.set_title(t)
    axes[0].legend(markerscale=3)
    fig.suptitle(f"Colour cast by lighting, before and after colour constancy — data: {c.source}")
    cast = np.hypot(df["a"], df["b"]).groupby(df["lighting"]).median()
    cast_gw = np.hypot(df["a_gw"], df["b_gw"]).groupby(df["lighting"]).median()
    c.numbers["colour_cast_median"] = {"raw": cast.to_dict(), "gray_world": cast_gw.to_dict()}
    ins = (f"Strongest raw cast: {cast.idxmax()} (median |a*b*| {cast.max():.1f}); gray-world reduces the median cast "
           f"from {np.hypot(df['a'], df['b']).median():.1f} to {np.hypot(df['a_gw'], df['b_gw']).median():.1f} Lab units, "
           f"which is why ΔE colour checks run after gray-world.")
    return Fig("eda_07_colour_cast", "image statistics", _save(fig, c.out / "eda_07_colour_cast.png"), ins)


def f_glare_blur(c: EdaContext) -> Fig:
    m = c.manifest.dropna(subset=["q_glare_frac_piece"])
    Ls = sorted(m["lighting"].unique())
    fig, axes = plt.subplots(1, 2, figsize=(12, 4))
    axes[0].boxplot([m.loc[m["lighting"] == L, "q_glare_frac_piece"] for L in Ls], tick_labels=Ls)
    axes[0].set_title("glare fraction on the piece")
    axes[1].boxplot([np.log10(m.loc[m["lighting"] == L, "q_blur_var"] + 1) for L in Ls], tick_labels=Ls)
    axes[1].set_title("sharpness: log10(variance of Laplacian + 1)")
    fig.suptitle(f"Glare and blur by lighting — data: {c.source}")
    g = m.groupby("lighting")["q_glare_frac_piece"].mean()
    ins = (f"Mean glare on the piece is highest under {g.idxmax()} ({_pct(g.max())}) and lowest under {g.idxmin()} "
           f"({_pct(g.min())}); glare is therefore used as an uncertainty signal, not ignored.")
    return Fig("eda_08_glare_blur", "image statistics", _save(fig, c.out / "eda_08_glare_blur.png"), ins)


# ------------------------------------------------------------------------------------------------
# Annotations
# ------------------------------------------------------------------------------------------------
def _boxes(c: EdaContext) -> pd.DataFrame:
    if "_boxes" in c.numbers:
        return c.numbers["_boxes"]
    rows = []
    for iid, m in c.metas.items():
        W = m.get("image_size", [1024, 1024])[0]
        for lab in m.get("labels", []):
            x1, y1, x2, y2 = lab["bbox"]
            rows.append({"image_id": iid, "split": m["split"], "design": m["design_id"], "cls": lab["cls"],
                         "w": x2 - x1, "h": y2 - y1, "size": max(x2 - x1, y2 - y1), "img_w": W,
                         "size_640": max(x2 - x1, y2 - y1) * 640.0 / W})
    df = pd.DataFrame(rows)
    c.numbers["_boxes"] = df
    return df


def f_boxes_per_image(c: EdaContext) -> Fig:
    b = _boxes(c)
    per = b.groupby(["image_id", "cls"]).size().unstack(fill_value=0)
    fig, ax = plt.subplots(figsize=(10, 4))
    for k in per.columns:
        ax.hist(per[k], bins=range(0, int(per.values.max()) + 2), alpha=0.6, label=k)
    ax.set_xlabel("boxes per image")
    ax.set_ylabel("images")
    ax.set_yscale("log")
    ax.legend()
    ax.set_title(f"Boxes per image by class — data: {c.source}")
    st = per.get("stone", pd.Series([0]))
    top_design = b.loc[b["image_id"] == st.idxmax(), "design"].iloc[0] if len(st) and st.max() > 0 else "-"
    ins = (f"Stone boxes per image: median {st.median():.0f}, max {st.max()} ({top_design}); images contain on average "
           f"{per.get('empty_setting', pd.Series([0])).mean():.2f} empty settings, so empty seats are a minority class.")
    return Fig("eda_09_boxes_per_image", "annotations", _save(fig, c.out / "eda_09_boxes_per_image.png"), ins)


def f_class_balance(c: EdaContext) -> Fig:
    b = _boxes(c)
    t = pd.crosstab(b["cls"], b["split"])
    fig, ax = plt.subplots(figsize=(10, 4))
    t.plot(kind="bar", ax=ax, logy=True, colormap="tab10")
    ax.set_ylabel("boxes (log scale)")
    ax.set_title(f"Detector class balance per split — data: {c.source}")
    tot = t.sum(axis=1)
    ratio = tot.max() / max(tot.min(), 1)
    c.numbers["box_class_counts"] = tot.to_dict()
    rare = [k for k, v in (tot / tot.sum()).items() if v < 0.05]
    ins = (f"{tot.idxmax()} boxes outnumber {tot.idxmin()} boxes {ratio:.0f}:1; classes below 5% of boxes: "
           f"{', '.join(rare) or 'none'}. Their per-class AP is reported separately rather than hidden in the mean.")
    return Fig("eda_10_class_balance", "annotations", _save(fig, c.out / "eda_10_class_balance.png"), ins)


def f_box_sizes(c: EdaContext) -> Fig:
    b = _boxes(c)
    fig, axes = plt.subplots(1, 2, figsize=(12, 4))
    for k, g in b.groupby("cls"):
        axes[0].hist(g["size_640"], bins=40, alpha=0.55, label=k)
    for x in SIZE_BINS[1:-1]:
        axes[0].axvline(x, c="k", ls="--", lw=0.8)
    axes[0].set_xlabel("box size at 640 px input (px)")
    axes[0].legend()
    axes[0].set_title("box sizes (dashed: size bins)")
    st = b[b["cls"] == "stone"].copy()
    st["bin"] = pd.cut(st["size_640"], SIZE_BINS, labels=SIZE_LABELS, right=False)
    t = pd.crosstab(st["design"], st["bin"], normalize="index")
    t.plot(kind="bar", stacked=True, ax=axes[1], colormap="viridis")
    axes[1].set_title("stone size bins per design (at 640 px)")
    fig.suptitle(f"Box-size distribution and share of tiny stones — data: {c.source}")
    tiny = float((st["size_640"] < 12).mean())
    small = float((st["size_640"] < 24).mean())
    c.numbers["stone_share_lt12_at640"] = tiny
    c.numbers["stone_share_lt24_at640"] = small
    worst = t["<12"].idxmax() if "<12" in t else "-"
    ins = (f"At a 640 px detector input, {_pct(tiny)} of stones are < 12 px and {_pct(small)} are < 24 px; the tiniest "
           f"design is {worst}. Tiny stones motivate SAHI slicing (H3) and recall-by-size reporting (G4).")
    return Fig("eda_11_box_sizes", "annotations", _save(fig, c.out / "eda_11_box_sizes.png"), ins)


def _slot_status_table(c: EdaContext) -> pd.DataFrame:
    rows = []
    for iid, m in c.metas.items():
        for s in m.get("slots", []):
            rows.append({"image_id": iid, "design": m["design_id"], "split": m["split"], "lighting": m["lighting"],
                         "slot_id": s["slot_id"], "role": s["role"], "status": s["status"],
                         "offset_norm": s.get("offset_norm"), "diam_ratio": s.get("diam_ratio"),
                         "hard_negative": s.get("hard_negative") or ""})
    return pd.DataFrame(rows)


def f_spatial(c: EdaContext) -> Fig:
    st = _slot_status_table(c)
    designs = [d for d in c.specs if d in st["design"].unique()][:10]
    n = len(designs)
    cols = 5
    fig, axes = plt.subplots(int(np.ceil(n / cols)), cols, figsize=(3.2 * cols, 3.4 * np.ceil(n / cols)))
    axes = np.atleast_1d(axes).ravel()
    best = (None, 0.0)
    for ax, d in zip(axes, designs):
        spec = c.specs[d]
        g = st[st["design"] == d]
        rate = (g["status"] != "ok").groupby(g["slot_id"]).mean()
        gold = c.dataset / "designs" / d / "golden_L1.jpg"
        im = cv2.imread(str(gold), cv2.IMREAD_REDUCED_COLOR_4)
        if im is not None:
            ax.imshow(cv2.cvtColor(im, cv2.COLOR_BGR2RGB), extent=(0, spec.canonical_size, spec.canonical_size, 0), alpha=0.6)
        xs = [s.x for s in spec.slots]
        ys = [s.y for s in spec.slots]
        r = [rate.get(s.slot_id, 0.0) for s in spec.slots]
        sc = ax.scatter(xs, ys, c=r, cmap="Reds", vmin=0, vmax=max(0.3, max(r) if r else 0.3),
                        s=[max(10, s.diameter * 0.6) for s in spec.slots], edgecolors="k", linewidths=0.4)
        cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        half = max(max(xs) - min(xs), max(ys) - min(ys)) / 2 + 1.5 * max(s.diameter for s in spec.slots)
        ax.set_xlim(cx - half, cx + half)
        ax.set_ylim(cy + half, cy - half)
        ax.set_title(d, fontsize=9)
        ax.axis("off")
        if r and max(r) > best[1]:
            best = (f"{d}/{spec.slots[int(np.argmax(r))].slot_id}", max(r))
    for ax in axes[n:]:
        ax.axis("off")
    fig.colorbar(sc, ax=axes.tolist(), shrink=0.6, label="share of images with a defective slot")
    fig.suptitle(f"Where defects sit: per-slot defect rate in the design frame — data: {c.source}")
    fig.savefig(c.out / "eda_12_spatial_heatmap.png", dpi=110)
    plt.close(fig)
    ever = (st.assign(bad=st["status"] != "ok").groupby(["design", "slot_id"])["bad"].max()).mean()
    ins = (f"{_pct(ever)} of all slots are defective in at least one image; the most affected slot is {best[0]} "
           f"({_pct(best[1])} of its images). In real production this map would reveal a drifting setter.")
    return Fig("eda_12_spatial_heatmap", "annotations", c.out / "eda_12_spatial_heatmap.png", ins)


# ------------------------------------------------------------------------------------------------
# Stone features
# ------------------------------------------------------------------------------------------------
def _feats(c: EdaContext) -> pd.DataFrame | None:
    return None if c.features is None or c.features.empty else c.features


def _no_features(c: EdaContext, key: str, section: str, title: str) -> Fig:
    fig, ax = plt.subplots(figsize=(6, 2))
    ax.text(0.5, 0.5, "stone_features.csv not available yet", ha="center")
    ax.axis("off")
    ax.set_title(title)
    return Fig(key, section, _save(fig, c.out / f"{key}.png"), "Pending: run `data features` first.")


def f_feature_by_status(c: EdaContext) -> Fig:
    f = _feats(c)
    if f is None:
        return _no_features(c, "eda_13_features_by_status", "stone features", "features by status")
    cols = ["offset_norm_tol", "diam_ratio", "delta_e", "dark_fraction", "lbp_entropy", "glare_fraction"]
    sts = [s for s in STATUS_ORDER if s in f["gt_status"].unique()]
    fig, axes = plt.subplots(2, 3, figsize=(15, 7))
    for ax, col in zip(axes.ravel(), cols):
        data = [f.loc[f["gt_status"] == s, col].dropna().clip(*f[col].quantile([0.01, 0.99])) for s in sts]
        bp = ax.boxplot(data, tick_labels=sts, patch_artist=True, showfliers=False)
        for patch, s in zip(bp["boxes"], sts):
            patch.set_facecolor(STATUS_HEX[s])
            patch.set_alpha(0.6)
        ax.set_title(col)
        ax.tick_params(axis="x", rotation=30)
    fig.suptitle(f"Stone features by ground-truth status — data: {c.source}; features: {c.features_note}")
    med = f.groupby("gt_status")[["dark_fraction", "offset_norm_tol"]].median()
    ins = (f"Missing slots have median dark fraction {med.loc['missing', 'dark_fraction']:.2f} vs "
           f"{med.loc['ok', 'dark_fraction']:.2f} for ok stones; misaligned stones sit at a median "
           f"{med.loc['misaligned', 'offset_norm_tol']:.2f}× tolerance vs {med.loc['ok', 'offset_norm_tol']:.2f}× for ok."
           if {"missing", "ok", "misaligned"} <= set(med.index) else "Too few defective slots for a comparison.")
    return Fig("eda_13_features_by_status", "stone features", _save(fig, c.out / "eda_13_features_by_status.png"), ins)


def f_corr(c: EdaContext) -> Fig:
    from jewelinspect.features.stone import FEATURE_COLUMNS

    f = _feats(c)
    if f is None:
        return _no_features(c, "eda_14_feature_correlation", "stone features", "correlation")
    cols = [k for k in FEATURE_COLUMNS if k in f.columns and f[k].std() > 0]
    C = f[cols].corr(method="spearman")
    fig, ax = plt.subplots(figsize=(11, 9))
    im = ax.imshow(C.values, cmap="coolwarm", vmin=-1, vmax=1)
    ax.set_xticks(range(len(cols)), cols, rotation=90)
    ax.set_yticks(range(len(cols)), cols)
    fig.colorbar(im, ax=ax, shrink=0.7, label="Spearman ρ")
    ax.set_title(f"Feature correlation (Spearman) — data: {c.source}")
    up = C.where(np.triu(np.ones(C.shape, bool), k=1)).stack().abs().sort_values(ascending=False)
    top = up.index[0] if len(up) else ("-", "-")
    ins = (f"Strongest pair: {top[0]} – {top[1]} (|ρ| = {up.iloc[0]:.2f}); {int((up > 0.8).sum())} pairs exceed 0.8. "
           "Redundant pairs inflate linear-model coefficients, so we read permutation importance, not raw weights.")
    return Fig("eda_14_feature_correlation", "stone features", _save(fig, c.out / "eda_14_feature_correlation.png"), ins)


def f_pairplot(c: EdaContext) -> Fig:
    f = _feats(c)
    if f is None:
        return _no_features(c, "eda_15_pairplot", "stone features", "pairplot")
    cols = ["offset_norm_tol", "diam_ratio", "dark_fraction", "lbp_entropy"]
    sts = [s for s in STATUS_ORDER if s in f["gt_status"].unique()]
    rng = np.random.default_rng(0)
    parts = []
    for s in sts:
        g = f[f["gt_status"] == s]
        parts.append(g.sample(min(len(g), 400), random_state=int(rng.integers(1e6))))
    sub = pd.concat(parts)
    n = len(cols)
    fig, axes = plt.subplots(n, n, figsize=(12, 12))
    for i, a in enumerate(cols):
        for j, b in enumerate(cols):
            ax = axes[i, j]
            lo_a, hi_a = f[a].quantile([0.01, 0.99])
            lo_b, hi_b = f[b].quantile([0.01, 0.99])
            for s in sts:
                g = sub[sub["gt_status"] == s]
                if i == j:
                    ax.hist(g[a].clip(lo_a, hi_a), bins=25, alpha=0.5, color=STATUS_HEX[s], density=True)
                else:
                    ax.scatter(g[b].clip(lo_b, hi_b), g[a].clip(lo_a, hi_a), s=4, alpha=0.4, color=STATUS_HEX[s], label=s)
            if i == n - 1:
                ax.set_xlabel(b)
            if j == 0:
                ax.set_ylabel(a)
    axes[0, 1].legend(markerscale=3, fontsize=7)
    fig.suptitle(f"Pairplot of key stone features (≤400 per status) — data: {c.source}")
    ins = "Too few statuses for a comparison."
    med = f.groupby("gt_status")[cols].median()
    if {"ok", "missing"} <= set(med.index):
        ins = (f"Median dark_fraction: missing {med.loc['missing', 'dark_fraction']:.2f} vs ok {med.loc['ok', 'dark_fraction']:.2f}; "
               f"median lbp_entropy: missing {med.loc['missing', 'lbp_entropy']:.2f} vs ok {med.loc['ok', 'lbp_entropy']:.2f}"
               + (f"; tilted vs ok offset ratio {med.loc['tilted', 'offset_norm_tol']:.2f} vs {med.loc['ok', 'offset_norm_tol']:.2f}"
                  if "tilted" in med.index else "") + ". Overlapping clouds show which statuses need appearance (CNN) features.")
    return Fig("eda_15_pairplot", "stone features", _save(fig, c.out / "eda_15_pairplot.png"), ins)


def f_glare_vs_empty(c: EdaContext) -> Fig:
    f = _feats(c)
    if f is None:
        return _no_features(c, "eda_16_glare_vs_empty", "stone features", "glare vs empty")
    fig, ax = plt.subplots(figsize=(8, 6))
    groups = {"ok": f[(f["gt_status"] == "ok") & (f["gt_hard_negative"].fillna("") == "")],
              "missing (empty seat)": f[f["gt_status"] == "missing"]}
    for hn in sorted(set(f["gt_hard_negative"].fillna("")) - {""}):
        groups[f"hard negative: {hn}"] = f[f["gt_hard_negative"] == hn]
    cols = ["#4BB43C", "#E62828", "#1E6EC8", "#FFB000", "#963CB4"]
    for (k, g), col in zip(groups.items(), cols):
        g = g.sample(min(len(g), 1500), random_state=0)
        ax.scatter(g["glare_fraction"], g["dark_fraction"], s=6, alpha=0.4, label=f"{k} (n={len(g)})", color=col)
    ax.set_xlabel("glare fraction in slot")
    ax.set_ylabel("dark fraction in slot (empty-seat cue)")
    ax.legend(markerscale=3)
    ax.set_title(f"Glare vs empty-setting confusion — data: {c.source}")
    dark_hn = [k for k in groups if "dark" in k]
    ins = "No hard negatives in this feature set."
    if dark_hn and len(groups["missing (empty seat)"]):
        a = groups[dark_hn[0]]["dark_fraction"].median()
        b = groups["missing (empty seat)"]["dark_fraction"].median()
        o = groups["ok"]["dark_fraction"].median()
        between = min(o, b) < a < max(o, b)
        ins = (f"Median dark fraction: dark-reflection hard negative {a:.2f}, ok stones {o:.2f}, empty seats {b:.2f}"
               + ("; the hard negative lies between the two, so one darkness threshold cannot separate them — hence the "
                  "culet-hole check, the empty_setting class and REVIEW for doubtful slots." if between else
                  "; the hard negative does not lie between ok and empty on this cue."))
    return Fig("eda_16_glare_vs_empty", "stone features", _save(fig, c.out / "eda_16_glare_vs_empty.png"), ins)


def f_offset_vs_tol(c: EdaContext) -> Fig:
    f = _feats(c)
    if f is None:
        return _no_features(c, "eda_17_offset_vs_tolerance", "stone features", "offset")
    g = f[(f["matched"] == 1) & f["gt_status"].isin(["ok", "misaligned"]) & (f["is_empty_box"] == 0)].copy()
    g["true_ratio"] = g["gt_offset_norm"] / g["tol_offset"]
    g["meas_ratio"] = g["offset_norm"] / g["tol_offset"]
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    for s in ["ok", "misaligned"]:
        h = g[g["gt_status"] == s]
        axes[0].scatter(h["true_ratio"], h["meas_ratio"].clip(upper=4), s=5, alpha=0.4, color=STATUS_HEX[s], label=s)
    axes[0].axhline(1, c="k", ls="--")
    axes[0].axvline(1, c="k", ls="--")
    axes[0].set_xlabel("true offset ÷ tolerance")
    axes[0].set_ylabel("measured offset ÷ tolerance")
    axes[0].legend()
    bins = np.arange(0, 4.01, 0.25)
    g["bin"] = pd.cut(g["true_ratio"], bins)
    rate = (g["meas_ratio"] > 1).groupby(g["bin"], observed=True).mean()
    axes[1].plot([b.mid for b in rate.index], rate.values, marker="o")
    axes[1].axvline(1, c="k", ls="--")
    axes[1].set_xlabel("true offset ÷ tolerance")
    axes[1].set_ylabel("share measured beyond tolerance")
    axes[1].set_ylim(0, 1)
    axes[1].set_title("empirical detection curve (geometry only)")
    fig.suptitle(f"Offset vs tolerance — data: {c.source}; features: {c.features_note}")
    ok = g[g["gt_status"] == "ok"]
    fa = float((ok["meas_ratio"] > 1).mean()) if len(ok) else float("nan")
    far = g[g["true_ratio"] > 1.5]
    hit = float((far["meas_ratio"] > 1).mean()) if len(far) else float("nan")
    c.numbers["offset_false_alarm_ok"] = fa
    ins = (f"{_pct(fa)} of acceptable (ok) stones are measured beyond tolerance (false alarms from registration and "
           f"box noise), while {_pct(hit)} of stones truly beyond 1.5× tolerance are caught. The borderline band is why "
           "offsets near the tolerance are marked uncertain (E3).")
    return Fig("eda_17_offset_vs_tolerance", "stone features", _save(fig, c.out / "eda_17_offset_vs_tolerance.png"), ins)


def f_wrong_stone(c: EdaContext) -> Fig:
    f = _feats(c)
    if f is None:
        return _no_features(c, "eda_18_wrong_stone", "stone features", "wrong stone")
    g = f[(f["matched"] == 1) & f["gt_status"].isin(["ok", "wrong_stone"]) & (f["is_empty_box"] == 0)]
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))
    for s in ["ok", "wrong_stone"]:
        h = g[g["gt_status"] == s]
        axes[0].hist(h["diam_ratio"].clip(0.4, 1.8), bins=40, alpha=0.55, density=True, color=STATUS_HEX[s], label=s)
        axes[1].hist(h["delta_e"].clip(0, 60), bins=40, alpha=0.55, density=True, color=STATUS_HEX[s], label=s)
    for x in (0.85, 1.15):
        axes[0].axvline(x, c="k", ls="--")
    axes[0].set_xlabel("measured diameter ratio (self-calibrated)")
    axes[1].set_xlabel("ΔE2000 vs spec colour")
    axes[0].legend()
    fig.suptitle(f"Wrong stones: size ratio and colour difference — data: {c.source}")
    w = g[g["gt_status"] == "wrong_stone"]
    o = g[g["gt_status"] == "ok"]
    if len(w):
        colour_sep = w["delta_e"].median() > o["delta_e"].median()
        ins = (f"Wrong stones: median |ratio−1| {abs(w['diam_ratio'] - 1).median():.2f} vs {abs(o['diam_ratio'] - 1).median():.2f} "
               f"for ok, median ΔE {w['delta_e'].median():.1f} vs {o['delta_e'].median():.1f}. "
               + ("Colour separates them on its own as well." if colour_sep else
                  "Absolute ΔE does NOT separate them here (lighting shifts every stone's colour), so the colour check also "
                  "compares against the other slots' spec colours (rank check)."))
    else:
        ins = "No matched wrong stones in this feature set."
    return Fig("eda_18_wrong_stone", "stone features", _save(fig, c.out / "eda_18_wrong_stone.png"), ins)


def f_shift_lighting(c: EdaContext) -> Fig:
    f = _feats(c)
    if f is None:
        return _no_features(c, "eda_19_shift_by_lighting", "stone features", "shift")
    g = f[(f["gt_status"] == "ok") & (f["matched"] == 1)]
    Ls = sorted(g["lighting"].unique())
    fig, axes = plt.subplots(1, 3, figsize=(15, 4))
    for ax, col in zip(axes, ["L_mean", "delta_e", "lbp_entropy"]):
        ax.boxplot([g.loc[g["lighting"] == L, col].dropna() for L in Ls], tick_labels=Ls, showfliers=False)
        ax.set_title(f"{col} (ok stones)")
    fig.suptitle(f"Feature shift by lighting for acceptable stones — data: {c.source}")
    med = g.groupby("lighting")["delta_e"].median()
    ins = (f"Median ΔE of acceptable stones moves from {med.min():.1f} ({med.idxmin()}) to {med.max():.1f} "
           f"({med.idxmax()}) with lighting alone: the colour tolerance must cover this shift, and unseen lighting "
           "(L3) is evaluated separately (E7).")
    return Fig("eda_19_shift_by_lighting", "stone features", _save(fig, c.out / "eda_19_shift_by_lighting.png"), ins)


# ------------------------------------------------------------------------------------------------
# Designs
# ------------------------------------------------------------------------------------------------
def f_designs(c: EdaContext) -> Fig:
    rows = []
    for d, s in c.specs.items():
        for sl in s.slots:
            rows.append({"design": d, "role": sl.role, "diam_pct": 100 * sl.diameter / s.canonical_size,
                         "symmetry": s.symmetry_order, "held_out": s.held_out})
    df = pd.DataFrame(rows)
    fig, axes = plt.subplots(1, 3, figsize=(16, 4.5))
    pd.crosstab(df["design"], df["role"]).plot(kind="bar", stacked=True, ax=axes[0], color=["#D22828", "#1E6EC8", "#999999"])
    axes[0].set_title("stones per design by role")
    designs = sorted(df["design"].unique())
    axes[1].boxplot([df.loc[df["design"] == d, "diam_pct"] for d in designs], tick_labels=designs)
    axes[1].tick_params(axis="x", rotation=45)
    axes[1].set_ylabel("stone diameter (% of image width)")
    axes[1].set_title("stone sizes")
    sym = df.groupby("design")["symmetry"].first()
    axes[2].bar(sym.index, sym.values, color="#55A868")
    axes[2].tick_params(axis="x", rotation=45)
    axes[2].set_title("symmetry order (rotations that look identical)")
    fig.suptitle(f"Design specifications — data: {c.source} (synthetic-cad specs)")
    n = df.groupby("design").size()
    ins = (f"Designs range from {n.min()} ({n.idxmin()}) to {n.max()} stones ({n.idxmax()}); stone diameters span "
           f"{df['diam_pct'].min():.1f}–{df['diam_pct'].max():.1f}% of the width; {int((sym > 1).sum())} designs are "
           "rotationally symmetric, which makes slot identity ambiguous without a tie-breaker.")
    return Fig("eda_20_designs", "designs", _save(fig, c.out / "eda_20_designs.png"), ins)


def f_quality_flags(c: EdaContext) -> Fig:
    m = c.manifest
    ex = m[["split"]].assign(flag=m["flags"].fillna("").str.split(";")).explode("flag")
    ex = ex[ex["flag"].fillna("") != ""]
    t = ex.groupby(["flag", "split"]).size().unstack(fill_value=0) if len(ex) else pd.DataFrame()
    fig, ax = plt.subplots(figsize=(10, 4.5))
    if len(t):
        (t / m["split"].value_counts()).T.plot(kind="bar", ax=ax, colormap="tab10")
    ax.set_ylabel("share of images in split")
    ax.set_title(f"Data-quality flags by split (flagged, not dropped) — data: {c.source}")
    nd = t.loc["near_duplicate"].sum() if "near_duplicate" in t.index else 0
    q = t.drop(index=["near_duplicate"], errors="ignore")
    top = q.sum(axis=1).idxmax() if len(q) else "-"
    blur_rows = [r for r in ("blurry", "very_blurry") if r in t.index]
    if blur_rows:
        share = t.loc[blur_rows].sum() / m["split"].value_counts()
        blur_txt = f"the split with the most blur flags is {share.idxmax()} ({_pct(share.max())} of its images)"
    else:
        blur_txt = "no blur flags"
    ins = (f"Most common quality flag: {top}; {blur_txt}. {int(nd)} images have a near-duplicate partner "
           "(see the cleaning report for how many share a piece).")
    return Fig("eda_21_quality_flags", "data quality", _save(fig, c.out / "eda_21_quality_flags.png"), ins)


def f_tilt(c: EdaContext) -> Fig:
    m = c.manifest.dropna(subset=["tilt_deg"])
    fig, axes = plt.subplots(1, 2, figsize=(12, 4))
    axes[0].hist(m["tilt_deg"], bins=30, color="#4C72B0")
    for x in (10, 20):
        axes[0].axvline(x, c="k", ls="--")
    axes[0].set_xlabel("camera tilt (degrees)")
    axes[0].set_title("tilt distribution (dashed: view-bin edges)")
    t = m.groupby("view_bin")["gt_decision"].value_counts(normalize=True).unstack(fill_value=0)
    t.plot(kind="bar", stacked=True, ax=axes[1], color=["#3CA03C", "#D22828", "#FFB000", "#1E6EC8"][: t.shape[1]])
    axes[1].set_title("GT decision mix per view bin")
    fig.suptitle(f"Viewing angle — data: {c.source}")
    spread = float(t["PASS"].max() - t["PASS"].min()) if "PASS" in t else float("nan")
    ins = (f"Tilt spans {m['tilt_deg'].min():.0f}–{m['tilt_deg'].max():.0f}° (median {m['tilt_deg'].median():.0f}°); "
           f"the PASS share differs by {_pct(spread)} between view bins (χ² test below says whether that matters for E7).")
    return Fig("eda_22_view_angle", "data quality", _save(fig, c.out / "eda_22_view_angle.png"), ins)


def f_slot_status(c: EdaContext) -> Fig:
    st = _slot_status_table(c)
    t = pd.crosstab(st["role"], st["status"])
    t = t[[s for s in STATUS_ORDER if s in t.columns]]
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.5))
    (t.drop(columns=["ok"], errors="ignore")).plot(kind="bar", ax=axes[0], color=[STATUS_HEX[s] for s in t.columns if s != "ok"])
    axes[0].set_title("defective slot statuses by role")
    rate = (st["status"] != "ok").groupby(st["design"]).mean().sort_values()
    axes[1].barh(rate.index, rate.values, color="#E62828")
    axes[1].set_xlabel("share of slots not ok")
    axes[1].set_title("slot defect rate per design")
    fig.suptitle(f"Slot-level ground truth — data: {c.source}")
    share_ok = float((st["status"] == "ok").mean())
    c.numbers["slot_ok_share"] = share_ok
    by_role = (st["status"] != "ok").groupby(st["role"]).mean()
    ins = (f"{_pct(share_ok)} of all slots are ok: slot-level classes are highly imbalanced, hence class weights, "
           f"macro-F1 and per-status recall. Defect rate by role: "
           + ", ".join(f"{k} {_pct(v)}" for k, v in by_role.items()) + ".")
    return Fig("eda_23_slot_status", "annotations", _save(fig, c.out / "eda_23_slot_status.png"), ins)


FIGURES = [f_design_split, f_lighting_view, f_defect_types, f_decisions, f_backgrounds, f_brightness, f_colour_cast,
           f_glare_blur, f_boxes_per_image, f_class_balance, f_box_sizes, f_spatial, f_feature_by_status, f_corr,
           f_pairplot, f_glare_vs_empty, f_offset_vs_tol, f_wrong_stone, f_shift_lighting, f_designs, f_quality_flags,
           f_tilt, f_slot_status]


# ------------------------------------------------------------------------------------------------
# Statistical tests
# ------------------------------------------------------------------------------------------------
def stat_tests(c: EdaContext) -> list[dict]:
    from scipy import stats

    out = []
    df = _colour_stats(c)
    groups = [np.hypot(g["a"], g["b"]).values for _, g in df.groupby("lighting")]
    if len(groups) > 1:
        h, p = stats.kruskal(*groups)
        out.append({"test": "Kruskal–Wallis", "question": "Does the raw colour cast differ between lighting presets?",
                    "statistic": float(h), "p_value": float(p),
                    "conclusion": "yes, cast depends on lighting (p < 0.05) → colour constancy is needed" if p < 0.05
                    else "no significant difference"})
    f = _feats(c)
    if f is not None and {"missing", "ok"} <= set(f["gt_status"].unique()):
        a = f.loc[f["gt_status"] == "missing", "dark_fraction"].dropna()
        b = f.loc[f["gt_status"] == "ok", "dark_fraction"].dropna()
        u, p = stats.mannwhitneyu(a, b, alternative="greater")
        auc = u / (len(a) * len(b))
        out.append({"test": "Mann–Whitney U (one-sided)", "question": "Are empty seats darker than set stones?",
                    "statistic": float(u), "p_value": float(p), "effect_size_auc": float(auc),
                    "conclusion": f"yes (AUC {auc:.2f}): darkness is informative but not sufficient alone" if p < 0.05
                    else "no significant difference"})
    if f is not None and "lighting" in f:
        g = f[(f["gt_status"] == "ok") & (f["matched"] == 1)]
        groups = [x["delta_e"].dropna().values for _, x in g.groupby("lighting") if len(x) > 5]
        if len(groups) > 1:
            h, p = stats.kruskal(*groups)
            out.append({"test": "Kruskal–Wallis", "question": "Does ΔE of acceptable stones depend on lighting?",
                        "statistic": float(h), "p_value": float(p),
                        "conclusion": "yes → robustness to lighting must be measured (E7)" if p < 0.05 else "no"})
    m = c.manifest
    ct = pd.crosstab(m["view_bin"], m["gt_decision"])
    if ct.shape[0] > 1 and ct.shape[1] > 1:
        chi2, p, dof, _ = stats.chi2_contingency(ct)
        out.append({"test": "χ² independence", "question": "Is the GT decision mix independent of the view bin?",
                    "statistic": float(chi2), "p_value": float(p), "dof": int(dof),
                    "conclusion": "independent (p ≥ 0.05): view-angle results are not confounded by defect mix"
                    if p >= 0.05 else "dependent: control for defect mix when comparing view bins"})
    return out


def sim_vs_real(c: EdaContext) -> str:
    from jewelinspect.config import get_paths

    raw = get_paths().real / "raw"
    imgs = list(raw.glob("*.jpg")) + list(raw.glob("*.png")) if raw.exists() else []
    if not imgs:
        return ("**Real dataset not found** (`data/real/raw/` is empty). When the team's photos arrive (Phase R), "
                "this section compares, with the same code: brightness/contrast and colour-cast distributions, glare "
                "and blur, stone-size distribution at 640 px, per-stone feature distributions by status (synthetic vs "
                "real, two-sample KS tests), and a domain classifier's AUROC (how easily a model tells sim from real).")
    return (f"{len(imgs)} real images found in data/real/raw/; run Phase R (`data import`, `data clean`, `data features`) "
            "to populate the sim-vs-real comparison.")


def decision_table(c: EdaContext) -> list[tuple[str, str]]:
    n = c.numbers
    cast = n.get("colour_cast_median", {}).get("raw", {})
    dec = n.get("gt_decision_share", {})
    unl = sum(v for k, v in n.get("defect_counts", {}).items() if str(k).startswith("unlabelled"))
    rows = [
        (f"{_pct(n.get('stone_share_lt12_at640', 0))} of stones < 12 px and {_pct(n.get('stone_share_lt24_at640', 0))} "
         "< 24 px at 640 px input (Fig. 11)", "SAHI slicing + recall by size bin (E1, H3)"),
        (f"{_pct(1 - n.get('slot_ok_share', 1))} of slots are defective (Fig. 23)",
         "class weights, macro-F1, GroupKFold by piece (stage-2)"),
        ("Darkness of empty seats vs dark-reflection hard negatives (Fig. 16)",
         "explicit empty_setting class (H2) + culet-hole check + REVIEW"),
        ("Median colour cast by lighting: " + ", ".join(f"{k} {v:.1f}" for k, v in cast.items()) + " (Fig. 7)",
         "gray-world before every ΔE colour check"),
        ("Glare fraction by lighting (Fig. 8)", "glare mask → slot uncertainty and anomaly down-weighting"),
        ("Rotationally symmetric designs (Fig. 20)", "symmetry-aware registration + silhouette tie-break; ambiguity flag"),
        (f"{_pct(n.get('offset_false_alarm_ok', 0))} of ok stones measured beyond tolerance (Fig. 17)",
         "uncertainty band around the tolerance → REVIEW only if it changes the decision"),
        (f"{int(unl)} unlabelled surface anomalies, present only in masks (Fig. 3)",
         "one-class PatchCore / SSIM baseline (S3, E5)"),
        (f"REJECT share in ground truth: {_pct(dec.get('REJECT', 0))} (Fig. 4)",
         "report per-class rates + piece-level bootstrap CIs"),
    ]
    return rows


def run_eda(dataset: Path, features_csv: Path | None = None, source: str = "synthetic",
            out_dir: Path | None = None, summary_path: Path | None = None) -> dict:
    from jewelinspect.config import get_paths

    p = get_paths()
    out = Path(out_dir) if out_dir else p.figures
    c = load_context(dataset, features_csv, out, source)
    figs: list[Fig] = []
    for fn in FIGURES:
        try:
            figs.append(fn(c))
        except Exception as exc:  # noqa: BLE001 - one broken figure must not hide the others; it is reported
            log.exception("EDA figure %s failed", fn.__name__)
            figs.append(Fig(fn.__name__, "error", Path("-"), f"FAILED: {type(exc).__name__}: {exc}"))
    tests = stat_tests(c)
    numbers = {k: v for k, v in c.numbers.items() if not k.startswith("_")}
    summary = {"data_source": source, "dataset": Path(dataset).name, "n_images": int(len(c.manifest)),
               "features": c.features_note, "n_figures": sum(f.section != "error" for f in figs),
               "figures": [{"key": f.key, "section": f.section, "path": str(f.path), "insight": f.insight} for f in figs],
               "tests": tests, "numbers": numbers}
    p.results.mkdir(parents=True, exist_ok=True)
    (p.results / f"eda_{Path(dataset).name}.json").write_text(json.dumps(summary, indent=1, default=str), encoding="utf-8")
    write_summary(summary, c, figs, tests, Path(summary_path) if summary_path else p.reports / "eda_summary.md")
    return summary


def write_summary(summary: dict, c: EdaContext, figs: list[Fig], tests: list[dict], path: Path) -> Path:
    from jewelinspect.config import get_paths

    root = get_paths().root
    lines = ["# EDA summary", "",
             f"Data source: **{c.source}** · dataset `{summary['dataset']}` · {summary['n_images']} images (after cleaning) · "
             f"stone features: {c.features_note}.", "",
             "Generated by `python -m jewelinspect evaluate --exp EDA` / notebook 02. Every insight sentence is computed "
             f"from the data; the numbers are stored in `results/eda_{summary['dataset']}.json`.", ""]
    section = None
    for i, f in enumerate(figs, 1):
        if f.section != section:
            section = f.section
            lines += [f"## {section.capitalize()}", ""]
        try:
            link = "../" + Path(f.path).resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            link = Path(f.path).as_posix()
        lines += [f"**Fig. {i} — `{f.key}`** ([{Path(f.path).name}]({link}))  ", f"{f.insight}", ""]
    lines += ["## Statistical tests", "", "| Test | Question | Statistic | p-value | Conclusion |", "|---|---|---|---|---|"]
    for t in tests:
        lines.append(f"| {t['test']} | {t['question']} | {t['statistic']:.3g} | {t['p_value']:.3g} | {t['conclusion']} |")
    lines += ["", "## Sim-vs-real", "", sim_vs_real(c), "",
              "## Insight → decision", "", "| Insight (measured) | Design decision |", "|---|---|"]
    for a, b in decision_table(c):
        lines.append(f"| {a} | {b} |")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
