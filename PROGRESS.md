# PROGRESS — JewelInspect

Last updated: 2027-01-01 (UI upgrade U0 to U8 done)

## Phases
- [x] Phase 0 — Foundations [W1] (2026-10-17)
- [x] Phase 1 — Design specs + JewelSynth [W1–2] (2026-10-17)
- [x] Phase 2 — Walking skeleton [W2] (2026-10-17)
- [x] Phase 3 — Real-data tooling [by W3] (2026-10-17)
- [x] Phase 4 — Cleansing, preprocessing, registration, features [W6–7] (2026-11-18)
- [x] Phase 5 — EDA [W6–7] (2026-11-19)
- [x] Phase 6 — Models [W8–10] (2026-11-19)
- [x] Phase 7 — Inspection engine [W11–12] (2026-11-19)
- [ ] Phase 8 — Evaluation [W11–12 build; W15–16 final]
- [ ] Phase 9 — Full GUI, database, analytics, simulator, reports [W13–14]
- [ ] Phase 10 — Hardening, docs, paper, demo [W15–16]
- [ ] Phase R — Real-data integration [from W5; repeat as data grows] (blocked: no real photos yet)

## UI upgrade (phases U0 to U8, one at a time, each waits for the team's "continue")
- [x] U0: audit (`docs/design/U0_AUDIT.md`), style tile and wireframes (`docs/design/`) (2026-12-31), approved
- [x] U1: FastAPI layer (`src/jewelinspect/api/`, 27 routes), `serve`, `demo cases`, 10 committed sample photos, offline
  anomaly backbone (2026-12-31). Checks run: 129 tests pass (1 slow), ruff clean, audit PASS; on a fresh copy with the
  network off all 10 samples ran 3 times with the same outcome each time, 0.9 to 1.7 s each (cloud machine, not the demo laptop).
  Known: `dent` and `scratch` return PASS and `missing_centre_prong` returns REWORK (policy: REJECT). E1 to E9 not measured yet.
- [x] U2: app shell, design system and Home (`web/`), redesigned with the ui-ux-pro-max skill (2026-12-31). Other screens show
  which phase builds them. Checked at 1280, 1366, 1920 and 390 px wide, both themes, projector mode, network off.
  On the team's Windows laptop it runs too: samples take 1.8 to 2.5 s each (median 2.2), but the first inspection after a start
  takes about 17 s while the models load. U6 must load the models in advance.
- [x] U3: Inspect screen, richer look, an AIML explanation for every pipeline stage, and the draft one-presenter flow
  (`docs/DEMO_FLOW.md`) (2026-12-31). Checks run: 136 tests pass (1 slow not rerun), ruff, tsc and eslint clean, audit PASS;
  on a fresh copy with the network off, samples, own photo, camera, save, review and PDF all worked in a real browser.
  Known: the outline hint for an own photo is weak (D90), and own real photos have not been tried yet.
- [x] New look (D92 to D94): opening page with a rendered film, one bar at the top, Dashboard at `/dashboard`
- [x] U4: Review queue, Batch, History with reinspection, Analytics, Design library, Simulator, Settings (D95 to D102)
  (2026-12-31). Checks run: 144 tests pass (1 slow not rerun), ruff, tsc and eslint clean, audit PASS; on a fresh copy with the
  network off every screen worked in a real browser. Adding a design and resetting the demo data were done for real.
  Known: not yet tried on the demo laptop; the simulator's default run is a chosen example (D102).
- [x] U5: Research (one tab per rubric point, E1 to E9 shown as "not yet measured" until their files exist) and About (2026-12-31)
- [x] U6: guided demo (19 steps, planned 5:06), notes window, `demo start`, `demo record`, `docs/demo/guided_demo.webm` (2027-01-01)
- [x] U7: browser tests, accessibility check with axe, projector mode, pictures in `docs/screenshots/web/` (2027-01-01)
- [x] U8: `docs/DEMO_SCRIPT.md`, `docs/UI_ARCHITECTURE.md`, viva notes, quick start (2027-01-01)
  Checks run for U5 to U8: 149 tests pass (1 slow not rerun), 20 browser tests pass, ruff, tsc and eslint clean, audit PASS. On a fresh
  copy with the network off the whole guided demo ran from start to end; `demo start` was ready in 15 s, the first time in 74 s
  plus 15 s, because it makes the demo data. Samples took 0.9 to 1.5 s (cloud machine, not the demo laptop).
  Tried on the demo laptop (2027-01-01): all preflight checks passed and the tour worked, but in power-saving mode the alert of the
  line came too late. Fixed in D112. Tested on a slowed-down cloud machine: at 4.8 s per sample the live alert was there in time, and the
  live rings took 6 to 10 s; at 12.9 s per sample the labelled recorded run appeared. The fix itself is not yet tried on the laptop.
  Known: E1 to E9 are not measured in this repository yet. `scratch` and `dent` still PASS.

## Done
### Phase 0 (2026-10-17)
- Git repo, `.gitignore`, `.venv` (Python 3.12.10), pinned `requirements.txt` (+ `requirements-lock.txt`).
- Package `jewelinspect` (src layout), Typer CLI with all command groups (later phases are stubs that
  say which phase implements them), `config.py` (paths, YAML, config hash, seeds), `schemas.py`
  (all pydantic contracts + validated Policy), `policy.py`, logging, `env` command.
- `configs/default.yaml`, `configs/policy.yaml` (spec initial values, marked as assumptions).
- Docs: PROJECT_SPEC (verbatim prompt), PROJECT_SPEC_DETAILED, SYNOPSIS, DECISIONS, VIVA_NOTES,
  TRACEABILITY stubs; `reports/environment.md`.
- Checks run: fresh venv install from requirements.txt → exit 0 in 878 s (logs/fresh_install_phase0.log);
  `python -m jewelinspect --help` OK; 9 tests pass; ruff clean.

### Phase 1 (2026-10-17)
- 10 design families (8 seen + PAVE-01, MARQ-01 held out) → validated `spec.json`, `golden_L1.jpg`,
  `zones.png` in `data/designs/`; import/export JSON/CSV; `docs/DESIGN_SPEC_FORMAT.md`.
- JewelSynth renderer (metal shading, faceted/cabochon stones, empty seats, prongs, 5 lighting presets,
  5 backgrounds incl. ArUco tray, camera homography + blur/noise/WB/JPEG, hard negatives, labelled and
  UNLABELLED defects, before/after captures) with YOLO labels, COCO, masks, meta, manifest (SHA-256),
  datacard, contact sheets; `data validate`.
- Checks run: `synth --quick` → 306 images in 82 s (3.45–3.47 img/s, 1 process);
  `data validate` quick → 3,887 checks, 0 failed; standard set → 2,176 images (8.7 min, 3 workers),
  27,208 checks, 0 failed; determinism (same seed, 1 vs 2 workers → identical SHA-256) and split/leakage
  tests pass (plans of quick and standard + generated sets).
### Phase 2 (2026-10-17)
- Preprocessing (gray-world, CLAHE, glare mask, quality gate, piece segmentation), classical ring-kernel
  finder, Strategy B registration (RANSAC + trimmed ICP + symmetry), Hungarian slot verification,
  aggregation, severity, decision with decision-relevant uncertainty, corrective actions, overlays,
  `inspect` CLI (JSON + overlay), bare Inspect page + Home.
- Checks run: 5 HALO-01 cases via CLI → PASS / REWORK (H05 missing) / REWORK (C01 misaligned) /
  REWORK (C01 missing, critical) / REVIEW (glare) — `results/phase2_cases/`; `tests/test_pipeline_e2e.py`
  (11 tests incl. corrupt + blank input, CLI, AppTest) pass; full suite 53 passed; ruff clean.

### Phase 3 (2026-10-17)
- `docs/CAPTURE_PROTOCOL.md`, `docs/ANNOTATION_GUIDE.md`, `docs/DATASHEET.md` (template, [TEAM] fields),
  `tools/aruco_tray_A4.pdf` (`tools tray`), `preprocess/aruco.py` (mm/px, rotation, rectification),
  `tools/capture_app.py` (camera + upload, live checks, auto names, metadata CSV), `tools/labelstudio_config.xml`,
  importers/exporters (Label Studio, COCO, YOLO), `data prelabel` (spec-driven + model-assisted),
  agreement (IoU-matched F1, Cohen's κ), `data/real/` templates.
- Checks run: `tests/test_realdata_tooling.py` 14 passed (tray markers in printed raster and in a tilted
  synthetic render, capture naming/metadata, app smoke, LS config, 3 importer round-trips, spec pre-label on a
  fixture, agreement); full suite 67 passed; ruff clean.

### Phase 4 (2026-11-18)
- `data clean` (8 checks, documented drop rules, before/after counts, fault-injection self-test) →
  `reports/cleaning_report.md`, `data/processed/<ds>/clean_manifest.csv`, `results/cleaning_<ds>.json`.
- Preprocessing: gray-world, CLAHE, glare mask, ArUco, segmentation, letterbox, SAHI slice grid, slot crops,
  train-only augmentation (`preprocess/tiles.py`, `preprocess/augment.py`); figure `reports/figures/preprocessing_pipeline.png`.
- Registration: bug fix (meta homography was rounded; datasets regenerated, D36); Strategy A multi-start ECC;
  `auto` judge = silhouette IoU + slot support (D35). `data registration` → `results/registration_eval_standard_val.*`.
- Per-stone features (`features/stone.py`, `features/build.py`), same code inside `verify_slots`; slot crops saved.
- Notebook builder + `notebooks run`; notebook 01 runs top-to-bottom.
- Checks run: `data clean` standard 2176 → 2176 kept, quick 306 → 306, self-test 8/8 faults caught, 0 false drops;
  registration standard val (246 images, classical detector): failure A 11.4%, B 41.1%, auto 7.3%;
  `data features` quick (classical) → 6,363 rows; notebook 01 executed in 39 s; `tests/test_phase4.py` 7 passed.

### Phase 5 (2026-11-19)
- `viz/eda.py` (23 figures, computed insights, 4 statistical tests, sim-vs-real placeholder, insight→decision table),
  notebook 02 → `reports/figures/eda_*.png`, `reports/eda_summary.md`, `results/eda_standard.json`.
- Checks run: notebook 02 executed in 43 s; 23 figures each with an insight; tests 104 passed; ruff clean.

### Phase 6 (2026-11-19)
- YOLO26n/YOLO11n `--quick` (38 s / 26 s) and `--standard` (4 epochs, 640 px; val mAP50 0.486 / 0.504, rare classes
  prong/scratch AP50 0.0 — not learned on CPU); per-class val: stone AP50 0.995, empty 0.951 (YOLO26n).
- Stage-2 `--quick` and `--standard` (val macro-F1: HGB 0.680, SVM 0.571, RF 0.430, LR 0.372, CNN 0.565, fusion 0.717).
- PatchCore `--quick` and `--standard` (8 per-design banks + shared bank, 200 s) + SSIM thresholds.
- Design-agnostic baseline (`batch --variant agnostic`), model cards (generated), demo weights 32.7 MB, notebooks 03/05.
- Bugs found and fixed: colour check used full ΔE (half of good stones flagged) → chromaticity ΔE, tolerance from train
  (D42); stone boxes on empty seats → conflict rule (D43); stage-2 "empty" leaked as a slot status (D57).
- Checks run: train commands above; notebook 03 executed (19 s); tests 104 passed in 104 s; ruff clean.

### Phase 7 (2026-11-19)
- Full pipeline with stage-2 + PatchCore; cached front half + `Inspector.reinspect`; `calibrate` (24-point grid on val);
  `batch` over splits/variants; design-agnostic baseline; edge-case, matching, calibration, determinism and batch tests.
- Findings fixed on val/train only: per-colour chroma tolerances (D69), out-of-frame after registration (D70), anomaly-map
  warp bug (D71), anomaly thresholds re-fitted with estimated registration (D72).
- Checks run: `calibrate --split val` → 246 images, 24 grid points, 638 s:
  **escape target 1.0% NOT met on val; chose the lowest escape rate** — chosen {'uncertainty.geometry_band': 0.3, 'uncertainty.det_conf_band': [0.25, 0.4], 'uncertainty.stage2_margin_min': 0.25, 'uncertainty.anomaly_band': [0.0, 0.0]}; val escape 8.9%, review 41.9%,
  false reject 0.0%, accuracy on auto-decided 71.3%
  (`results/calibration_val.json`); `batch --split val` ran (246 images, median 2.1 s/image); tests 104 passed; ruff clean.

## Next
1. Phase 7: `calibrate` on val, batch runs, engine tests (written), commit.
2. Phase 8: `evaluate --all` (E1–E9 + ablations), error analysis, paper tables.

## Known issues
- OpenCV 5.0 is incompatible with the spec (no AKAZE); pinned 4.14.0.94 (DECISIONS D6).
- The repo sits in a OneDrive-synced folder (DECISIONS D9).
- Only ~1.4 GB RAM was free when measured; heavy training may need other apps closed.
- Classical finder (baseline): many false positives on brushed metal (ETER/MANGO), recall 0.73 on quick
  train images; SOL-01 misalignment/wrong size cannot be measured by Strategy B alone (needs Strategy A).
- Under harsh glare (L3) the skeleton sometimes gives REWORK instead of REVIEW (e.g. TENN-01 glare case).
- Generator misalignment range 0.1–0.6·d can place stones physically into neighbours (spec stress range).

## What the team must still provide
- Buy ≥ 6 designs of imitation CZ/AD pieces; print `tools/aruco_tray_A4.pdf` at 100% and check the 50 mm bar.
- Real photos of imitation CZ/AD pieces + defect log + annotations (Phase R), following CAPTURE_PROTOCOL.
- Fill the [TEAM] fields in docs/DATASHEET.md.
- Optional: a Colab `--full` training run; a jeweller's review of `configs/policy.yaml`.
