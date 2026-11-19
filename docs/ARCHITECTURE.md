# Architecture

One Python package (`src/jewelinspect`) is used by every front-end: the CLI (`python -m jewelinspect`), the
notebooks, the Streamlit GUI and the tests. Data contracts are pydantic models in `schemas.py`.

## Inspection pipeline

```mermaid
flowchart LR
    IMG[Photo] --> Q[1 Quality gate<br/>blur · exposure · glare]
    Q --> A[2 ArUco tray<br/>mm/px · orientation]
    A --> S[3 Piece segmentation]
    S --> D[4 Detector<br/>YOLO26n ± SAHI / classical]
    D --> R[5 Registration<br/>A appearance · B geometry · A→B<br/>judged by silhouette IoU + slot support]
    SPEC[(Design spec<br/>slots · tolerances · zones)] --> R
    R --> V[6 Slot verification<br/>Hungarian matching · tolerances · count<br/>per-stone features]
    V --> S2[7 Stage-2 classifier<br/>features + crop CNN → fusion]
    S2 --> V
    R --> AN[8 Anomaly map<br/>PatchCore / 1−SSIM<br/>metal + setting zones]
    V --> AG[9 Aggregation → severity → quality score]
    AN --> AG
    AG --> DEC[10 Decision<br/>PASS / REVIEW / REWORK / REJECT<br/>decision-relevant uncertainty · actions]
    POL[(policy.yaml)] --> AG
    POL --> DEC
    DEC --> OUT[InspectionResult JSON]
    OUT --> DB[(SQLite)]
    OUT --> GUI[Streamlit GUI]
    OUT --> PDF[PDF reports]
```

## Modules

| Package | Role |
|---|---|
| `schemas.py`, `config.py`, `policy.py` | Data contracts, paths/YAML/config hashes, validated policy (+ calibrated overrides). |
| `designs/` | 10 design families, spec I/O and validation, zone masks, golden-image registration tool. |
| `synth/` | JewelSynth: pieces with variation and defects, metal/stone rendering, camera model, labels/masks/meta, cases. |
| `data/` | Validation, cleansing (8 checks), splits/leakage, capture tooling, tray PDF, importers, pre-labelling, agreement. |
| `preprocess/` | Colour constancy + CLAHE, glare mask, quality gate, ArUco, segmentation, registration A/B, letterbox/SAHI grid/slot crops, train-only augmentation. |
| `features/` | Per-stone features (S2) — the same function for training files and inspection. |
| `models/` | Classical finder, YOLO detector (+SAHI), stage-2 classifiers (LR/RF/HGB/SVM, MobileNetV3, fusion), PatchCore + SSIM. |
| `inspect/` | Pipeline, slot verification, aggregation, severity, decision, uncertainty, actions, batch runs, calibration. |
| `eval/` | Registration evaluation, metrics, experiments E1–E9 + ablations, report writers. |
| `store/` | SQLite store, simulated-demo seeding. |
| `reports/` | ReportLab PDFs (piece, batch). |
| `sim/` | Production-line simulator and statistical process control. |
| `viz/` | Overlays, figures, EDA. |

## Data flow for experiments

`synth` → `data clean` → `data features` → `train detector | stone-clf | anomaly` → `calibrate` (val) →
`evaluate --all` (test splits, batch runs saved in `results/runs/`) → `reports/results.md`, `paper/tables/*.tex`.
Every number in the README, notebooks, GUI and paper is read from `results/`.

## Design-aware vs design-agnostic

The design-agnostic baseline (E2) is the detector alone: it counts stones and compares with the expected count. It
has no registration, no slot identity and no role-aware severity — which is exactly what the design specification
adds (Gap 3).
