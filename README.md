# JewelInspect — Design-Aware AI for Jewellery Defect Inspection

RV College of Engineering, Bengaluru · AI & ML (IS353IA) Experiential Learning · 2026–27

**Problem.** Stone setting is a major source of rework in jewellery manufacturing. Inspection is manual (loupes,
special lighting, reference designs) and suffers from fatigue and inspector variation. Machine vision is hard: stones
are tiny, look alike, reflect and refract light, and metal glares.

**Idea.** A missing or misplaced stone is a *logical* defect: an absence has no texture for an appearance model to
see, but it can be verified against a stored **design specification** that says a stone must be there. JewelInspect
checks every stone slot of a piece against its design, scores the severity of each defect by role and zone, and
decides **PASS / REVIEW / REWORK / REJECT** — sending a piece to a human only when the uncertainty could change the
decision.

> **Data-source honesty.** Every reported number in this repository is labelled `synthetic`, `real` or
> `simulated-demo`. All current results are **synthetic** (JewelSynth); real-photo evaluation is pending the team's
> dataset (Phase R). The GUI's demo database is **simulated-demo**.

## Features

- **Design specification database** (10 families, JSON/CSV import, golden-image registration tool) — `designs/`.
- **JewelSynth** procedural generator with exact ground truth, held-out designs/lighting, hard negatives and
  unlabelled surface anomalies — `synth/`.
- **Real-data tooling**: capture protocol, printable ArUco tray, capture app, Label Studio config, importers,
  spec-driven pre-labelling, inter-annotator agreement, datasheet — `docs/`, `tools/`, `data/`.
- **Cleansing** (8 checks + fault-injection self-test), **EDA** (23 figures with computed insights), per-stone features.
- **Models**: YOLO26n / YOLO11n (± SAHI) vs a classical finder; stage-2 classifiers (LR, RF, HGB, SVM, MobileNetV3,
  fusion); in-repo PatchCore vs registered SSIM; a design-agnostic baseline.
- **Inspection engine**: registration (appearance + geometry, silhouette judge), Hungarian slot verification,
  role/zone-aware severity, decision-relevant uncertainty, corrective actions, calibration on validation data.
- **Evaluation**: E1–E9 + ablations with 95% piece-level bootstrap CIs → `reports/results.md`, `paper/tables/`.
- **Web app** (offline, React + FastAPI): opening page with a ring film, live pipeline view, Review queue, Batch, History, Analytics,
  Design library, Simulator, Research, Settings, and a **guided demo** with a notes window → `docs/UI_ARCHITECTURE.md`.
- **Streamlit GUI** (offline, kept as a fallback): Inspect, Review queue, Batch, History & reinspection, Analytics, Design library,
  Production-line simulator, Model & data, Settings; SQLite store; per-piece and per-batch PDF reports.

## Architecture

```mermaid
flowchart LR
    IMG[Photo] --> Q[Quality gate] --> A[ArUco] --> S[Segmentation] --> D[Detector]
    D --> R[Registration to the design frame]
    SPEC[(Design spec)] --> R --> V[Slot verification] --> AG[Severity] --> DEC[PASS / REVIEW / REWORK / REJECT]
    V <--> S2[Stage-2 classifier]
    R --> AN[Anomaly map] --> AG
    DEC --> DB[(SQLite)] --> GUI[GUI + PDF]
```

Details: `docs/ARCHITECTURE.md`.

## Quick start: the demo in three commands

With Python 3.12 (the web app is already built, Node.js is not needed):

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m jewelinspect demo start
```

On macOS and Linux use `python3.12 -m venv .venv` and `.venv/bin/python` instead. The last command checks the laptop, makes the
simulated demo data the first time (a few minutes), and opens the guided demo in the browser. After the installation it works
without the internet. What to press and say: `docs/DEMO_SCRIPT.md`. If the laptop fails, play `docs/demo/guided_demo.webm`.

## Setup for development, and the older Streamlit app

Python 3.11 or 3.12 is required (OpenCV is pinned to 4.x, see `docs/DECISIONS.md` D6).

**Windows (PowerShell)**

```powershell
py -3.12 -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python -m jewelinspect synth --quick          # designs + a small synthetic dataset (~1-2 min)
python -m jewelinspect demo seed              # simulated-demo database for the GUI (a few minutes)
streamlit run app/Home.py
```

**macOS / Linux**

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m jewelinspect synth --quick
python -m jewelinspect demo seed
streamlit run app/Home.py
```

The committed demo weights in `models/demo/` are used automatically when no trained models exist; if a model is
missing, the GUI shows a warning and falls back (classical detector, no stage-2, no anomaly map).
Measured fresh-install timings are recorded in `reports/fresh_clone_test.md`.

## Reproducing everything

```bash
python -m jewelinspect synth --standard --workers 3
python -m jewelinspect data clean --dataset data/synth/standard
python -m jewelinspect train detector --standard
python -m jewelinspect data features --dataset data/synth/standard --detector yolo
python -m jewelinspect train stone-clf --standard
python -m jewelinspect train anomaly --standard
python -m jewelinspect calibrate --split val
python -m jewelinspect evaluate --all            # every table, figure and paper table
python -m jewelinspect notebooks run             # notebooks 01-04 top-to-bottom
python -m jewelinspect audit                     # every number traces to results/
python -m pytest -q && ruff check .
```

`--quick` runs everything in minutes (tests); `--standard` is the CPU setting used for reported results; `--full` is
for a GPU/Colab (`notebooks/05_colab_training.ipynb`). All commands: `python -m jewelinspect --help` and `CLAUDE.md`.

## Demo (5 minutes, one presenter)

`python -m jewelinspect demo start`, then press `→`. The script is in `docs/DEMO_SCRIPT.md`.

The older Streamlit app has its own script, `docs/DEMO_SCRIPT_STREAMLIT.md`: Home KPIs → Inspect (missing accent, misaligned centre, glare → REVIEW) → PDF →
Review queue → Batch → History before/after → Analytics per-slot map → Design library from a golden image →
Simulator drift alert → Model & data.

## Results summary

<!-- RESULTS:START -->
Run `python -m jewelinspect evaluate --all` to fill this block.
<!-- RESULTS:END -->

## Datasets

- **JewelSynth** (synthetic): generated by `python -m jewelinspect synth`; datacard in `data/synth/<mode>/datacard.md`,
  cleaning report `reports/cleaning_report.md`, EDA `reports/eda_summary.md`.
- **StoneSet-Real** (planned, real): to be captured by the team following `docs/CAPTURE_PROTOCOL.md` and annotated
  following `docs/ANNOTATION_GUIDE.md`; datasheet template `docs/DATASHEET.md`.

## Limitations

- All results are synthetic; the renderer's optics are simplified, and imitation CZ/AD stones differ from diamonds.
- Synthetic ground-truth decisions are the policy applied to injected defects (they measure error propagation, not
  the policy's correctness).
- Detectors were trained for only a few CPU epochs; rare classes (prong defects, scratches) were not learned in that
  budget — see `docs/MODEL_CARD_detector.md`.
- A still image cannot prove a stone is loose; "tilted" is a visible proxy only.
- Policy weights are assumptions (`docs/POLICY.md`) not yet reviewed by a jeweller.

## Licences

Project code: for academic use by the team (licence to be chosen by the team). Dependencies: Ultralytics YOLO
**AGPL-3.0** (using it in a closed product requires an Ultralytics licence), SAHI MIT, PyTorch/torchvision BSD-3,
OpenCV Apache-2.0, scikit-learn/scikit-image BSD-3, Streamlit Apache-2.0, ReportLab BSD, pydantic MIT, Typer MIT,
Plotly MIT, Matplotlib PSF-based. Pretrained weights: Ultralytics (AGPL-3.0), torchvision ImageNet weights (BSD-3).

**Ethics.** Only imitation pieces or pieces photographed with permission; no personal data; no proprietary designs
without permission.

## Team

Jnanesh J P (1RV24CS112), Jhenkar H N (1RV25CS409), Likhith (1RV25CS411) — guide: Prof. Sahana D Shejwadkar,
Assistant Professor, Department of CSE, RV College of Engineering, Bengaluru.

## How to cite

```bibtex
@misc{jewelinspect2026,
  title  = {Design-Aware AI for Jewellery Defect Inspection (JewelInspect)},
  author = {Jnanesh J P and Jhenkar H N and Likhith},
  note   = {RV College of Engineering, AI \& ML Experiential Learning 2026--27},
  year   = {2026}}
```
