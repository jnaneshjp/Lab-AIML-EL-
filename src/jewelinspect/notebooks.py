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


def nb02() -> list[tuple[str, str]]:
    return [
        ("md", "# 02 — Exploratory data analysis (rubric point 2)\n\n**Data source: synthetic (JewelSynth, standard "
               "dataset).** Every figure below is produced by `jewelinspect.viz.eda`, and every insight sentence is "
               "*computed from the data* (it is an f-string over measured numbers), so it stays true if the data change. "
               "Numbers are stored in `results/eda_standard.json`; the summary is `reports/eda_summary.md`."),
        ("code", SETUP),
        ("code", "from jewelinspect.viz.eda import run_eda\n"
                 "fp = P.processed / 'standard' / 'stone_features.csv'\n"
                 "summary = run_eda(P.synth / 'standard', fp if fp.exists() else None)\n"
                 "print('figures:', summary['n_figures'], '| features:', summary['features'])"),
        ("md", "## Figures with insights\nComposition → image statistics → annotations → stone features → designs → "
               "data quality."),
        ("code", "for f in summary['figures']:\n"
                 "    display(Markdown(f\"### {f['key']}  \\n*{f['section']}* — {f['insight']}\"))\n"
                 "    show(f['path'], 950)"),
        ("md", "## Statistical tests"),
        ("code", "pd.DataFrame(summary['tests'])"),
        ("md", "## Sim-vs-real (placeholder until the team's photos exist) and insight → decision table"),
        ("code", "txt = (P.reports / 'eda_summary.md').read_text(encoding='utf-8')\n"
                 "display(Markdown(txt[txt.index('## Sim-vs-real'):]))"),
    ]


def nb03() -> list[tuple[str, str]]:
    return [
        ("md", "# 03 — Algorithm selection and model building (rubric point 3)\n\n**Data source: synthetic.** For "
               "each task we compare at least two approaches and justify the choice on accuracy, speed, data needs "
               "and explainability. Accuracy and speed are read from `results/` (validation numbers from training, "
               "test numbers from `evaluate --all`); data needs and explainability are qualitative judgements, "
               "stated as such.\n\nCLI: `python -m jewelinspect train detector|stone-clf|anomaly --quick|--standard|--full`."),
        ("code", SETUP),
        ("md", "## 1. Detector — YOLO26n vs YOLO11n vs classical ring-kernel finder (± SAHI)"),
        ("code", "rows = []\n"
                 "for m in ['yolo26n', 'yolo11n']:\n"
                 "    t = load_json(f'train_detector_{m}_standard.json')\n"
                 "    if t:\n"
                 "        vm = t['final_val_metrics']\n"
                 "        rows.append({'model': m, 'epochs': t['epochs'], 'imgsz': t['imgsz'], 'val mAP50': vm.get('metrics/mAP50(B)'),\n"
                 "                     'val mAP50-95': vm.get('metrics/mAP50-95(B)'), 'wall-clock train s (incl. sleep, see notes)': t['train_seconds']})\n"
                 "display(pd.DataFrame(rows))\n"
                 "e1 = load_json('E1_detection.json')\n"
                 "if e1:\n"
                 "    display(pd.read_csv(P.results / 'E1_detection.csv'))"),
        ("code", "J = []\n"
                 "if e1:\n"
                 "    for name, per in e1['detectors'].items():\n"
                 "        t = per.get('test', {})\n"
                 "        J.append({'approach': name, 'accuracy (test mAP50, synthetic)': round(t.get('mAP50', float('nan')), 3),\n"
                 "                  'speed (ms/image, CPU)': round(t.get('ms_per_image', float('nan'))),\n"
                 "                  'data needs': 'none (hand-designed kernels)' if name == 'classical' else 'labelled boxes (synthetic: free)',\n"
                 "                  'explainability': 'high (ring/dark-seat rules)' if name == 'classical' else 'low (CNN), boxes are inspectable'})\n"
                 "pd.DataFrame(J)"),
        ("md", "**Choice.** The primary detector is chosen from the table above (YOLO26n is the spec's primary). SAHI is "
               "kept as an option for the smallest stones because it multiplies inference time."),
        ("md", "## 2. Stage-2 stone-condition classifier — classical models vs CNN vs fusion"),
        ("code", "s2 = load_json('train_stage2_standard.json') or load_json('train_stage2_quick.json')\n"
                 "if s2:\n"
                 "    print('features from detector:', s2['detector_used_for_features'], '| train rows', s2['n_train_rows'],\n"
                 "          '| excluded (bad registration):', s2['n_train_excluded_bad_registration'])\n"
                 "    display(pd.DataFrame({k: {'CV macro-F1 (GroupKFold by piece)': v['cv_macro_f1_mean'], 'CV sd': v['cv_macro_f1_std'],\n"
                 "                              'val macro-F1': v['val']['macro_f1'], 'fit s': v['fit_seconds'],\n"
                 "                              'ms/slot': v['predict_ms_per_slot']} for k, v in s2['classical'].items()}).T)\n"
                 "    if 'val' in s2.get('cnn', {}):\n"
                 "        print('CNN (MobileNetV3-Small) val macro-F1', round(s2['cnn']['val']['macro_f1'], 3), '| best epoch',\n"
                 "              s2['cnn']['best_epoch'], '| temperature', round(s2['cnn']['temperature'], 2))\n"
                 "    if 'fusion' in s2:\n"
                 "        print('fusion val macro-F1', round(s2['fusion']['val']['macro_f1'], 3), '| weight on classical',\n"
                 "              s2['fusion']['weight_classical'])\n"
                 "    imp = pd.DataFrame(s2['permutation_importance']).head(12)\n"
                 "    fig, ax = plt.subplots(figsize=(8, 4)); ax.barh(imp['feature'][::-1], imp['importance_mean'][::-1])\n"
                 "    ax.set_title(f\"Permutation importance ({s2['best_classical']}, val, synthetic)\"); plt.show()"),
        ("code", "e4 = load_json('E4_stage2.json')\n"
                 "if e4 and 'models' in e4:\n"
                 "    J = [{'approach': n, 'accuracy (test macro-F1, synthetic)': round(m['macro_f1'], 3),\n"
                 "          'data needs': 'stone features only' if n in ('logreg', 'random_forest', 'hist_gb', 'svm_rbf') else\n"
                 "                        ('none (rules)' if n == 'geometry_rules_only' else 'slot crops'),\n"
                 "          'explainability': {'logreg': 'high (coefficients)', 'random_forest': 'medium (importances)',\n"
                 "                             'hist_gb': 'medium (importances)', 'svm_rbf': 'low', 'geometry_rules_only': 'high (rules)',\n"
                 "                             'cnn_mobilenetv3s': 'low (saliency only)', 'fusion': 'medium'}.get(n, '')}\n"
                 "         for n, m in e4['models'].items()]\n"
                 "    display(pd.DataFrame(J))\n"
                 "show(P.figures / 'E4_stage2.png')"),
        ("md", "## 3. One-class anomaly model — PatchCore (per-design vs shared) vs registered 1−SSIM"),
        ("code", "a = load_json('train_anomaly_standard.json') or load_json('train_anomaly_quick.json')\n"
                 "if a:\n"
                 "    print('backbone', a['backbone'], '| input', a['input_size'], 'px | train s', a['train_seconds'])\n"
                 "    display(pd.DataFrame(a['per_design']).T)\n"
                 "e5 = load_json('E5_anomaly.json')\n"
                 "if e5 and 'models' in e5:\n"
                 "    display(pd.DataFrame(e5['models']).T.filter(like='auroc'))\n"
                 "show(P.figures / 'E5_anomaly.png')"),
        ("md", "## 4. Registration — appearance (A) vs geometry (B) vs auto"),
        ("code", "r = load_json('registration_eval_standard_val.json')\n"
                 "if r:\n"
                 "    display(pd.DataFrame(r['overall']))"),
        ("md", "## 5. Design-agnostic baseline\nDetector only: count stones vs the expected count; no registration, no "
               "slot identity, no role-aware severity. It is the comparison point of the headline experiment E2."),
        ("code", "e2 = load_json('E2_design_aware.json')\n"
                 "if e2:\n"
                 "    t = e2['splits']['test']\n"
                 "    display(pd.DataFrame({k: {'missing recall': v['missing_piece']['recall'], 'missing precision': v['missing_piece']['precision'],\n"
                 "                              'count exact match': v['count_exact_match']} for k, v in t.items()}).T)"),
        ("md", "## 6. Quick-mode training runs live (tests use the same code)"),
        ("code", "from jewelinspect.models.stage2 import train_classical, load_table\n"
                 "df, _ = load_table('quick')\n"
                 "tr, va = df[df['split'] == 'train'], df[df['split'] == 'val']\n"
                 "out = train_classical(tr[tr['reg_good']], va[va['reg_good']], seed=0, n_splits=3, models=('logreg', 'hist_gb'))\n"
                 "pd.DataFrame({k: {'CV macro-F1': v['cv_macro_f1_mean'], 'val macro-F1': v['val']['macro_f1']} for k, v in out.items()}).T"),
    ]


def nb04() -> list[tuple[str, str]]:
    return [
        ("md", "# 04 — Evaluation (rubric point 4)\n\n**All numbers are synthetic-data results (JewelSynth test splits), "
               "not real-world performance.** Tables and figures are produced by `python -m jewelinspect evaluate --all`; "
               "this notebook shows them and recomputes one headline number directly from a stored run file to show "
               "traceability. Brackets = 95% bootstrap CIs over pieces."),
        ("code", SETUP),
        ("code", "display(Markdown((P.reports / 'results.md').read_text(encoding='utf-8')) if (P.reports / 'results.md').exists()\n"
                 "        else 'run `python -m jewelinspect evaluate --all` first')"),
        ("md", "## Figures"),
        ("code", "for f in ['E1_detection', 'E2_design_aware', 'E3_misalignment', 'E4_stage2', 'E5_anomaly', 'E6_decisions',\n"
                 "          'E7_robustness', 'E9_latency', 'ablations']:\n"
                 "    show(P.figures / f'{f}.png', 1000)"),
        ("md", "## Traceability check: recompute the escape rate from the stored per-image run"),
        ("code", "from jewelinspect.eval.metrics import decision_metrics\n"
                 "from jewelinspect.policy import load_policy\n"
                 "run = P.results / 'runs' / 'standard__full__test.csv.gz'\n"
                 "if run.exists():\n"
                 "    df = pd.read_csv(run); df = df[df['decision'] != 'ERROR']\n"
                 "    m = decision_metrics(list(df['gt_decision']), list(df['decision']), load_policy().costs)\n"
                 "    e6 = load_json('E6_decisions.json')\n"
                 "    print(f\"recomputed escape {m['escape_rate']:.4f} vs results/E6_decisions.json {e6['with_review']['escape_rate']:.4f}\")\n"
                 "    assert abs(m['escape_rate'] - e6['with_review']['escape_rate']) < 1e-9"),
        ("md", "## Error analysis"),
        ("code", "display(Markdown((P.reports / 'error_analysis.md').read_text(encoding='utf-8')) if (P.reports / 'error_analysis.md').exists() else '')\n"
                 "for f in ['error_gallery_escape', 'error_gallery_false_alarm']:\n"
                 "    show(P.figures / f'{f}.png', 900)"),
    ]


def nb05() -> list[tuple[str, str]]:
    return [
        ("md", "# 05 — Full training on Google Colab (GPU)\n\nRuns the `--full` training modes (YOLO at 1024 px for 100 "
               "epochs, WideResNet-50-2 PatchCore, longer CNN training). It is **not** executed by `notebooks run` (CPU). "
               "Choose *Runtime → Change runtime type → GPU* first.\n\nTwo ways to get the code: (A) `git clone` of the team's "
               "repository, or (B) upload `jewelinspect.zip` (the repo zipped without `.venv/` and `data/`)."),
        ("code", "# A) clone (edit the URL to the team's repository)\n"
                 "REPO_URL = 'https://github.com/<team>/<repo>.git'  # [TEAM] fill in\n"
                 "import os, subprocess\n"
                 "if not os.path.exists('jewelinspect-repo') and '<team>' not in REPO_URL:\n"
                 "    subprocess.run(['git', 'clone', REPO_URL, 'jewelinspect-repo'], check=True)"),
        ("code", "# B) or upload a zip of the repository\n"
                 "import os, zipfile\n"
                 "if not os.path.exists('jewelinspect-repo'):\n"
                 "    from google.colab import files  # only available on Colab\n"
                 "    up = files.upload()  # choose jewelinspect.zip\n"
                 "    zipfile.ZipFile(next(iter(up))).extractall('jewelinspect-repo')\n"
                 "%cd jewelinspect-repo"),
        ("code", "# GPU torch is preinstalled on Colab; install the rest (OpenCV 4.x pins, see DECISIONS D6)\n"
                 "!pip install -q opencv-python==4.14.0.94 opencv-python-headless==4.14.0.94 ultralytics==8.4.178 sahi==0.12.8 \\\n"
                 "    albumentations==2.0.8 pydantic==2.14.1 typer==0.27.3 scikit-image==0.26.0 reportlab==5.0.1 -e ."),
        ("code", "!python -m jewelinspect env\n"
                 "!python -m jewelinspect synth --full --workers 4\n"
                 "!python -m jewelinspect data clean --dataset data/synth/full"),
        ("code", "!python -m jewelinspect train detector --full\n"
                 "!python -m jewelinspect data features --dataset data/synth/standard --detector yolo\n"
                 "!python -m jewelinspect train stone-clf --full\n"
                 "!python -m jewelinspect train anomaly --full"),
        ("code", "# zip the trained weights + training summaries for download\n"
                 "import shutil\n"
                 "shutil.make_archive('jewelinspect_full_weights', 'zip', '.', 'models')\n"
                 "from google.colab import files\n"
                 "files.download('jewelinspect_full_weights.zip')"),
        ("md", "Back on the laptop: unzip into the repository (it restores `models/` and `models/registry.json`), then run "
               "`python -m jewelinspect evaluate --all --full` to evaluate the full models. Report GPU results "
               "separately from the CPU `--standard` results."),
    ]


NOTEBOOKS = {"01_cleaning_preprocessing": nb01, "02_eda": nb02, "03_model_building": nb03, "04_evaluation": nb04,
             "05_colab_training": nb05}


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
