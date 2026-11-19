"""Build and execute the project notebooks.

Why notebooks are *generated*: the logic lives in the package (rule: notebooks import it), and the
notebook text lives here, in one reviewable Python file. ``python -m jewelinspect notebooks run``
rebuilds every notebook and executes it top-to-bottom with nbclient, so a notebook can never silently
rot — if a cell fails, the command fails.
"""

from __future__ import annotations

import logging
import time
from pathlib import Path

log = logging.getLogger(__name__)

SETUP = """\
import json, warnings
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib.pyplot as plt
from IPython.display import Image, Markdown, display
warnings.filterwarnings("ignore")
from jewelinspect.config import get_paths
P = get_paths()
pd.set_option("display.max_columns", 40); pd.set_option("display.width", 200)
def show(path, width=900):
    path = Path(path)
    if path.exists():
        display(Image(filename=str(path), width=width))
    else:
        print(f"(missing: {path} — run the CLI command named above first)")
def load_json(name):
    p = P.results / name
    if not p.exists():
        print(f"(missing results/{name} — run the CLI command named above first)")
        return None
    return json.loads(p.read_text(encoding="utf-8"))
print("repo:", P.root)
"""


def _nb(cells: list[tuple[str, str]]):
    import nbformat

    nb = nbformat.v4.new_notebook()
    nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
    for kind, src in cells:
        nb.cells.append(nbformat.v4.new_markdown_cell(src) if kind == "md" else nbformat.v4.new_code_cell(src))
    return nb


# ------------------------------------------------------------------------------------------------
def nb01() -> list[tuple[str, str]]:
    return [
        ("md", "# 01 — Data cleansing and preprocessing (rubric point 1)\n\n"
               "**Data source: synthetic (JewelSynth).** Real photos are processed by the same code once the team "
               "captures them (Phase R).\n\n"
               "This notebook *imports* the `jewelinspect` package; all logic lives there. It (1) runs the eight "
               "cleansing checks live on the quick dataset, (2) shows the logged results for the standard dataset, "
               "(3) walks one image through every preprocessing stage, (4) shows the registration evaluation and "
               "(5) the per-stone feature table.\n\n"
               "CLI equivalents: `python -m jewelinspect data clean --dataset data/synth/standard`, "
               "`data registration`, `data features`."),
        ("code", SETUP),
        ("md", "## 1. Cleansing — live run on the quick dataset\n"
               "Rules: corrupt → drop; exact duplicate → drop; near duplicate → flag; quality → flag (drop only "
               "*blank*); bad labels → drop; spec inconsistency → drop; incomplete metadata → drop; leakage → drop "
               "from the evaluation side; class balance → report."),
        ("code", "from jewelinspect.data.clean import clean_dataset\n"
                 "res_q = clean_dataset(P.synth / 'quick', out_root=P.processed / 'quick', workers=1)\n"
                 "pd.DataFrame(res_q.steps)[['check', 'rule', 'before', 'flagged', 'dropped', 'after']]"),
        ("md", "## 2. Standard dataset (the one used for reported results)\nNumbers below are read from "
               "`results/cleaning_standard.json`, written by `data clean`."),
        ("code", "cs = load_json('cleaning_standard.json')\n"
                 "if cs:\n"
                 "    print(f\"data source: {cs['data_source']} | images before {cs['n_before']} -> after {cs['n_after']}\")\n"
                 "    display(pd.DataFrame(cs['steps'])[['check', 'before', 'flagged', 'dropped', 'after', 'details']])"),
        ("md", "### Fault-injection self-test\nTo prove the checks work, `data clean` copies a few images, injects known "
               "faults and checks that every one is caught (see `reports/cleaning_report.md`)."),
        ("code", "from jewelinspect.data.clean import fault_injection_selftest\n"
                 "st = fault_injection_selftest(P.synth / 'quick', P.processed / '_selftest_nb')\n"
                 "print(f\"caught {st['n_caught']} / {st['n_injected']} injected faults; false drops: {st['false_drops']}\")\n"
                 "pd.DataFrame(st['faults']).T"),
        ("md", "### Quality metrics per image (flag, not drop)"),
        ("code", "man = pd.read_csv(P.processed / 'quick' / 'clean_manifest.csv')\n"
                 "fig, ax = plt.subplots(1, 3, figsize=(15, 3.5))\n"
                 "for a, col, t in zip(ax, ['q_blur_var', 'q_frac_bright_clip', 'q_glare_frac_piece'],\n"
                 "                     ['blur: variance of Laplacian', 'over-exposed pixel fraction', 'glare fraction on piece']):\n"
                 "    for L, g in man.groupby('lighting'):\n"
                 "        a.hist(g[col].clip(upper=g[col].quantile(0.99)), bins=25, alpha=0.5, label=L)\n"
                 "    a.set_title(t + ' (synthetic)'); a.legend()\n"
                 "plt.tight_layout(); plt.show()\n"
                 "man['flags'].fillna('').str.split(';').explode().replace('', np.nan).dropna().value_counts()"),
        ("code", "# Insight, computed (not asserted): which lighting / split carries each quality flag?\n"
                 "for fl in ['glare', 'blurry', 'overexposed']:\n"
                 "    has = man['flags'].fillna('').str.contains(fl)\n"
                 "    by_l = has.groupby(man['lighting']).mean().sort_values(ascending=False)\n"
                 "    by_s = has.groupby(man['split']).mean().sort_values(ascending=False)\n"
                 "    print(f\"{fl:12s} overall {has.mean():.1%} | highest lighting {by_l.index[0]} ({by_l.iloc[0]:.1%}) \"\n"
                 "          f\"| highest split {by_s.index[0]} ({by_s.iloc[0]:.1%})\")\n"
                 "print('Flagged images are kept: they are the conditions the uncertainty logic must handle.')"),
        ("md", "## 3. Preprocessing — one image through every stage\nThe same functions run in training and "
               "inspection: gray-world colour constancy → CLAHE on L → glare mask → piece segmentation → detection → "
               "registration → slot crops."),
        ("code", "from jewelinspect.viz.figures import preprocessing_figure\n"
                 "img = sorted((P.synth / 'quick' / 'images' / 'val').glob('HALO-01_*.jpg'))[-1]\n"
                 "fig_path = preprocessing_figure(img, 'HALO-01', P.figures / 'preprocessing_pipeline_nb.png',\n"
                 "                                designs_root=P.synth / 'quick' / 'designs')\n"
                 "show(fig_path, 1100)"),
        ("md", "### Letterboxing, SAHI slices, slot crops and train-only augmentation"),
        ("code", "import cv2\n"
                 "from jewelinspect.preprocess.tiles import letterbox, slice_grid, slot_crop\n"
                 "from jewelinspect.preprocess.augment import augment_batch\n"
                 "im = cv2.imread(str(img))\n"
                 "lb, s, pad = letterbox(im[:, : im.shape[1] * 3 // 4], 640)\n"
                 "tiles = slice_grid(im.shape[1], im.shape[0], 320, 0.2)\n"
                 "vis = im.copy()\n"
                 "for (x1, y1, x2, y2) in tiles: cv2.rectangle(vis, (x1, y1), (x2 - 1, y2 - 1), (0, 255, 255), 1)\n"
                 "meta = json.loads((P.synth / 'quick' / 'meta' / 'val' / (img.stem + '.json')).read_text())\n"
                 "sl = meta['slots'][0]\n"
                 "crop = slot_crop(im, *sl['expected_xy'], sl['expected_diameter_px'], k=2.0, size=64)\n"
                 "augs = augment_batch([crop] * 6, 'train', seed=1)\n"
                 "fig, ax = plt.subplots(1, 4, figsize=(16, 4))\n"
                 "ax[0].imshow(cv2.cvtColor(lb, cv2.COLOR_BGR2RGB)); ax[0].set_title(f'letterbox 640 (scale {s:.2f}, pad {pad})')\n"
                 "ax[1].imshow(cv2.cvtColor(vis, cv2.COLOR_BGR2RGB)); ax[1].set_title(f'{len(tiles)} SAHI slices 320 px, 20% overlap')\n"
                 "ax[2].imshow(cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)); ax[2].set_title('slot crop: 2 x expected diameter')\n"
                 "ax[3].imshow(cv2.cvtColor(np.hstack(augs[:3]), cv2.COLOR_BGR2RGB)); ax[3].set_title('train-only augmentation')\n"
                 "for a in ax: a.axis('off')\n"
                 "plt.suptitle('data: synthetic'); plt.show()\n"
                 "assert augment_batch([crop], 'val')[0] is crop  # val/test are never augmented"),
        ("md", "## 4. Registration evaluation (both strategies, per lighting and view)\n"
               "Error = distance between slot centres projected with the estimated and with the true transform, "
               "÷ stone diameter. Failure = error > 0.25 × diameter. `auto` = what the pipeline keeps "
               "(silhouette IoU + slot support). Run: `python -m jewelinspect data registration --dataset "
               "data/synth/standard --split val`."),
        ("code", "rj = load_json('registration_eval_standard_val.json')\n"
                 "if rj:\n"
                 "    print('data source:', rj['data_source'], '| images:', rj['n_images'])\n"
                 "    display(pd.DataFrame(rj['overall']))\n"
                 "    display(pd.DataFrame(rj['by_lighting']).pivot(index='lighting', columns='strategy', values='failure_rate'))\n"
                 "    display(pd.DataFrame(rj['by_view_bin']).pivot(index='view_bin', columns='strategy', values='failure_rate'))\n"
                 "show(P.figures / 'registration_eval.png', 1100)"),
        ("md", "## 5. Per-stone features (S2)\nOne row per expected slot per image (+ unassigned detections), "
               "computed by the *same* function the inspector uses. Built by `data features`."),
        ("code", "fp = P.processed / 'standard' / 'stone_features.csv'\n"
                 "if not fp.exists():  # fall back to the quick dataset\n"
                 "    fp = P.processed / 'quick' / 'stone_features.csv'\n"
                 "print('features file:', fp.relative_to(P.root))\n"
                 "if fp.exists():\n"
                 "    sf = pd.read_csv(fp, low_memory=False)\n"
                 "    print(sf.shape, '| data source:', sf['data_source'].unique(), '| detector:', sf['detector'].unique())\n"
                 "    slots = sf[sf['slot_id'].notna()]\n"
                 "    display(slots.groupby('gt_status')[['offset_norm', 'diam_ratio', 'delta_e', 'dark_fraction',\n"
                 "                                         'glare_fraction', 'lbp_entropy']].median().round(3))\n"
                 "    display(slots.head(3).T.head(45))\n"
                 "else:\n"
                 "    print('(run python -m jewelinspect data features --dataset data/synth/standard)')"),
        ("md", "**Takeaways.** (1) The generator's data are clean by construction, but the checks prove it and "
               "the self-test proves the checks; real photos will need them more. (2) Near-duplicate hashing is "
               "unreliable for small pieces on plain backgrounds, so it only flags. (3) Registration quality decides "
               "everything downstream, which is why every hypothesis is judged by the silhouette and the slots "
               "together."),
    ]


NOTEBOOKS = {"01_cleaning_preprocessing": nb01}


def build(names: list[str] | None = None, out_dir: Path | None = None) -> list[Path]:
    import nbformat

    from jewelinspect.config import get_paths

    out_dir = Path(out_dir) if out_dir else get_paths().root / "notebooks"
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, fn in NOTEBOOKS.items():
        if names and not any(n in name for n in names):
            continue
        p = out_dir / f"{name}.ipynb"
        nbformat.write(_nb(fn()), p)
        paths.append(p)
    return paths


def run(names: list[str] | None = None, timeout: int = 3600, skip: tuple[str, ...] = ("05_colab",)) -> list[dict]:
    """Rebuild and execute notebooks in place (outputs saved). Raises on the first failing cell."""
    import nbformat
    from nbclient import NotebookClient

    out = []
    for p in build(names):
        if any(s in p.stem for s in skip):
            out.append({"notebook": p.name, "status": "skipped (runs on Colab)", "seconds": 0.0})
            continue
        nb = nbformat.read(p, as_version=4)
        t0 = time.time()
        client = NotebookClient(nb, timeout=timeout, kernel_name="python3",
                                resources={"metadata": {"path": str(p.parent.parent)}})
        client.execute()
        nbformat.write(nb, p)
        out.append({"notebook": p.name, "status": "ok", "seconds": round(time.time() - t0, 1)})
        log.info("executed %s in %.0fs", p.name, time.time() - t0)
    return out
