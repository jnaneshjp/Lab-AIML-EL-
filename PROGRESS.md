# PROGRESS — JewelInspect

Last updated: 2026-10-17 (Phases 0–3 done; Phase 4 IN PROGRESS — see 'Phase 4 status')

## Phases
- [x] Phase 0 — Foundations [W1] (2026-10-17)
- [x] Phase 1 — Design specs + JewelSynth [W1–2] (2026-10-17)
- [x] Phase 2 — Walking skeleton [W2] (2026-10-17)
- [x] Phase 3 — Real-data tooling [by W3] (2026-10-17)
- [ ] Phase 4 — Cleansing, preprocessing, registration, features [W6–7]
- [ ] Phase 5 — EDA [W6–7]
- [ ] Phase 6 — Models [W8–10]
- [ ] Phase 7 — Inspection engine [W11–12]
- [ ] Phase 8 — Evaluation [W11–12 build; W15–16 final]
- [ ] Phase 9 — Full GUI, database, analytics, simulator, reports [W13–14]
- [ ] Phase 10 — Hardening, docs, paper, demo [W15–16]
- [ ] Phase R — Real-data integration [from W5; repeat as data grows] (blocked: no real photos yet)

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

### Phase 4 status (IN PROGRESS, not accepted yet)
Done (committed as WIP):
- Strategy A registration (`preprocess/register_appearance.py`): AKAZE + ratio test + RANSAC, refined by ECC on
  piece silhouettes; single-stone designs (SOL-01) use A because B cannot see misalignment of the only stone.
- Pipeline ArUco stage: tray markers masked out of segmentation (fixes a false `multiple_pieces` flag),
  tray rotation used as the orientation prior; colour tie-break for symmetric multi-colour designs (NAVR-01).
- Classical finder improvements (16-sector ring test, nominal-size radius band); recall 0.72 on 48 quick-train
  images (scratch evaluation, not yet a results/ file).
- `eval/registration_eval.py` + `python -m jewelinspect data registration` + `viz/figures.py`.
Open problem found: a 6-image smoke run on quick/val (`results/registration_eval_quick_val.*`) shows HIGH failure
rates (B 5/6, A 4/6; mostly CLUS-01 and ETER-01). Must be investigated (error metric vs. symmetric slot-id
permutation for CLUS-01's 6-fold layout; weak classical detections) BEFORE running and reporting the full eval.

## Next
1. Debug registration failures above (check whether CLUS-01 errors are symmetric permutations; compare per-slot).
2. Run `data registration --dataset data/synth/standard --split val --workers 3` and write the figure.
3. Per-stone features → `data/processed/<ds>/stone_features.csv` (`data features`).
4. `data clean` with the 8 checks → `reports/cleaning_report.md` (+ fault-injection self-test).
5. Preprocessing pipeline figure; notebook 01 + `notebooks run`; tests; docs; commit "phase 4".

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
