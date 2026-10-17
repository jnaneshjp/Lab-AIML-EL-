# JewelInspect — Project Specification

**Design-Aware AI for Jewellery Defect Inspection**
RV College of Engineering · AI & ML (IS353IA) Experiential Learning · 2026–27
This spec implements `docs/SYNOPSIS.md`. If the two ever disagree, the synopsis wins. Raise the
conflict instead of guessing.

---

## 0. How to use this spec

**Priorities.**
- **[MUST]**: needed for full marks and a convincing demo.
- **[SHOULD]**: expected for a strong project and a publishable paper.
- **[COULD]**: stretch work. Start it only after every MUST works end-to-end.

**Build strategy.** Get a crude end-to-end pipeline working early (Phase 2 "walking skeleton"),
then deepen each stage. Build and test the whole system on synthetic data first. The team's real
photographs plug into the same pipeline later (Phase R) without code changes.

**Minimum demo if time runs short:** Phases 0–3, the core of Phases 6–7 (detector, slot
verification, severity, decision), and the Inspect, Review, History and Design-library pages.

**Honesty.** Every number shown anywhere comes from `results/` and is labelled `synthetic`,
`real` or `simulated-demo`.

---

## 1. The project in one paragraph

Stone setting is one of the main sources of defects and rework in jewellery manufacturing
(synopsis §1). JewelInspect takes a photo of a
finished stone-set piece plus that design's **specification**: the expected stones, with count,
position, size, colour, role (centre / side / accent) and tolerance. It then:
1. aligns the photo to the design;
2. verifies every expected stone slot: present, missing, misaligned, tilted, or wrong stone;
3. finds prong and metal-surface defects with a supervised detector plus a one-class anomaly
   model;
4. scores severity by defect type, stone role and location;
5. outputs **PASS / REVIEW / REWORK / REJECT** with reasons, corrective actions, and a
   confidence-based route to a human inspector.

A Streamlit dashboard covers inspection, the review queue, history, reinspection, batch
analytics, a production-line simulation and PDF reports.

**Core idea (synopsis Gap 3).** A missing or misplaced stone is a *logical* defect (Bergmann et
al. [3]). An absence has no texture for an anomaly model to see, but it can be checked against a
design that says a stone must be at that spot.

---

## 2. Definition of done ("fully demonstrable")

1. A fresh clone can be installed, `demo seed` run, and `streamlit run app/Home.py` started,
   offline, on a CPU laptop. The steps are documented and take ≤ 15 minutes, excluding download
   time.
2. **Inspect:** upload or capture an image of a registered design. The page shows:
   - an overlay with per-slot status, defect boxes and an anomaly heatmap;
   - expected vs found stone count;
   - severity table, quality score, and the decision with the rules that fired;
   - corrective actions and uncertainty flags;
   - save and PDF-download options.
3. **Review queue:** reviewers can override REVIEW items. Overrides are stored and summarised.
4. **Batch and analytics:** batch inspection with CSV/PDF export, a defect Pareto,
   design-wise and per-slot patterns, and trends. A production-line simulation detects an
   injected slot-specific drift.
5. **Design library:** register a new design from a defect-free "golden" image (slots are
   auto-proposed, then edited by hand), and import/export specs as JSON.
6. **Reinspection:** before/after comparison of a reworked piece, linked by piece ID.
7. **Notebooks:** 01–04 execute top-to-bottom. Notebook 05 trains on Colab.
8. **Evaluation:** `evaluate --all` regenerates every table and figure in `reports/` and
   `paper/tables/`, with data-source labels and 95% confidence intervals.
9. **Real-data pipeline ready:** capture tool, protocol, annotation config, importers and
   validators all exist. Once the team's photos exist, Phase R produces real-data results.
10. **Docs:** README, ARCHITECTURE, POLICY, DESIGN_SPEC_FORMAT, DATASHEET, MODEL_CARD,
    CAPTURE_PROTOCOL, ANNOTATION_GUIDE, VIVA_NOTES, DEMO_SCRIPT, DECISIONS and TRACEABILITY, plus
    a paper draft whose tables are generated from `results/`.
11. **Quality:** tests green, ruff clean, and an honesty audit passed: no number anywhere that
    `results/` cannot back.

---

## 3. Traceability to the synopsis [MUST: keep `docs/TRACEABILITY.md` up to date]

| Synopsis item | Implemented by | Evidence |
|---|---|---|
| O1 Annotated multi-design dataset (designs, lighting, views, good + controlled defects) | JewelSynth (§8.1), real capture and annotation tooling with protocol (§8.2), datasheet | `data/*/manifest.csv`, `docs/DATASHEET.md`, `docs/CAPTURE_PROTOCOL.md` |
| O2 Cleansing, preprocessing, comprehensive EDA on images and stone-level features | §9–§11, notebooks 01–02 | `reports/cleaning_report.md`, `reports/figures/eda_*` |
| O3 Detect and localise stones, empty settings, visible defects | §12.1 detector (+ SAHI) vs classical baseline | E1 |
| O4 Verify stone count and placement against the design spec | §7, §13.1–13.2 registration + slot verification | E2, E3 |
| O5 Severity scoring + PASS/REVIEW/REWORK/REJECT + human review | §13.4–13.7, Review page | E6 |
| O6 Compare multiple AI/ML approaches + GUI | ≥ 2 approaches per task (§12), GUI (§15) | E1–E5 tables, app |
| S1 Design specification database | §7 | `data/designs/`, `designs` table, Design-library page |
| S2 Per-stone geometric and visual features | §10 | `stone_features.csv`, EDA |
| S3 One-class anomaly detection for unlabelled defect types | §12.4 PatchCore, unseen defect types | E5 |
| S4 Severity and uncertainty analysis, routing to review | §13.5–13.6 | E6 risk–coverage |
| S5 Inspection records and batch analytics (frequency, design-wise, position-wise) | §15, §16 | History and Analytics pages |
| S6 Robustness across designs, lighting, viewing conditions | hold-out splits (§8.4), E7 | E7 tables |
| Gap 1 No public dataset | StoneSet-Real + documented capture/labelling + JewelSynth | datasheet, protocol |
| Gap 2 Set stones, not loose stones | whole pipeline works on set stones | E1–E6 |
| Gap 3 Design spec as the inspection reference | design-aware vs design-agnostic | **E2 (headline)** |
| Gap 4 Missing stones under jewellery optics | `empty_setting` class, SAHI, glare handling, breakdown by size/design/lighting | E1, E2, E7 |
| Gap 5 Severity, rework, human review | role-aware severity, decision-relevant uncertainty | E6 |
| Expected outcomes 1–7 | covered by the rows above | README results section |

---

## 4. Rubric mapping

| Lab rubric (Part B) | Where | What the examiner sees |
|---|---|---|
| 1. Data cleansed and pre-processed | Phase 4, notebook 01 | before/after table per check, validators, preprocessing pipeline figure |
| 2. Complete EDA | Phase 5, notebook 02 | ≥ 20 figures each with a written insight, insight→decision table |
| 3. Algorithm selection and model building | Phase 6, notebook 03 | ≥ 2 candidates per task, justification table, training configs |
| 4. Model evaluation with proper metrics | Phase 8, notebook 04 | task-appropriate metrics with CIs and a reason for each metric |
| 4a. Prediction/classification results | notebook 04, `inspect` CLI, GUI | per-image outputs, confusion matrices, error gallery |
| 4b. GUI | Phase 9 | working offline Streamlit app |
| EL Phase I: journal paper preparation (20 marks) | `paper/` | draft paper with method and preliminary results |
| EL Phase II: analysis, completion, submission (20 marks) | `paper/` | complete paper with all experiments (publication not mandatory) |

---

## 5. Defect taxonomy and how each defect is detected

| Defect | Kind [3] | Primary evidence | Secondary evidence | Typical action |
|---|---|---|---|---|
| Missing stone | logical | spec slot with no matched stone; `empty_setting` box | stage-2 crop classifier says `empty`; dark-seat features | Re-set stone in slot |
| Misaligned / off-centre stone | logical | offset from expected centre > tolerance (after registration) | crop classifier; spacing deviation | Re-seat stone, re-tighten prongs |
| Incorrect stone (wrong size, colour, or swapped position) | logical | diameter ratio or colour ΔE vs the slot's spec | crop classifier `wrong_stone` | Replace with the specified stone |
| Tilted / loose stone (visible proxy only) | geometric | ellipticity, table offset, asymmetric girdle shadow | crop classifier `tilted` | Re-seat stone, check prongs |
| Prong defect (missing, bent, short) | structural | detector class `prong_defect` | anomaly map in setting zone | Re-tip or rebuild prong |
| Scratch on metal | structural | detector class `scratch` | anomaly map in metal zone | Re-polish |
| Other surface anomaly (dent, pit, porosity, stain): **no labels** | structural | one-class anomaly model (PatchCore) | SSIM-difference baseline | Inspect; re-polish / re-plate |
| Extra or unexpected detection | logical | detection that cannot be assigned to any slot | — | REVIEW (wrong design selected?) |

Limitation to state everywhere: a single still image cannot prove a stone is *loose*. We detect
visible proxies only (tilt, shift, gaps).

---

## 6. Architecture

```
image
 → quality gate (blur / exposure / glare)
 → [ArUco tray present? → rectify to tray plane, mm-per-pixel, orientation]
 → piece segmentation
 → detector: YOLO26n ± SAHI slicing → stones, empty settings, prong defects, scratches
 → registration to the design frame (appearance-based | stone-geometry RANSAC + ICP) + quality score
 → slot verification: Hungarian matching, tolerances, count check, per-stone features
 → stage-2 stone-condition classifier on slot crops (cascade)
 → one-class anomaly map (PatchCore), masked to metal / setting zones, glare down-weighted
 → defect aggregation → role-aware severity → quality score
 → decision + decision-relevant uncertainty (→ REVIEW) + corrective actions + explanation
 → InspectionResult JSON → SQLite → GUI / PDF report
```

### Data contracts (pydantic, in `schemas.py`) [MUST]
- **DesignSpec**: `design_id, name, family, category, version, source ("synthetic-cad" |
  "golden-image" | "cad-import"), canonical_size, mm_per_px?, symmetry_order, metal,
  golden_images[], slots[Slot], zones[Zone], notes`.
- **Slot**: `slot_id, role (centre|side|accent), shape (round|oval|marquise|pear|princess|cabochon),
  x, y, diameter, colour, prong_count, tol_offset (fraction of diameter), tol_size (fraction),
  zone_id`.
- **Zone**: `zone_id, kind (centre_setting|setting|metal_front|metal_edge), polygon | mask_path`.
- **StoneObservation**: `slot_id?, bbox, centre, diameter, confidence, source
  (detector|classical|projected), features{}`.
- **SlotVerdict**: `slot_id, role, status (ok|missing|misaligned|tilted|wrong_stone|prong_defect|unverified),
  offset_norm, confidences{detector, classifier, geometry}, uncertain, reasons[]`.
- **Defect**: `defect_id, type, slot_id?, zone_id?, bbox, mask_path?, extent, severity (0–1),
  level (minor|major|critical), confidence, source_module, reworkable`.
- **InspectionResult**: `inspection_id, timestamp, design_id, design_version, piece_id, batch_id,
  data_source, image_path, overlay_paths, registration{method, residual_norm, inlier_ratio, ok},
  quality_flags[], expected_count, found_count, slots[], defects[], quality_score, decision,
  decision_reasons[], uncertainty{triggers[], notes[]}, actions[], latency_ms{per stage},
  model_versions, config_hash`.
- **ReviewRecord**: `inspection_id, reviewer, final_decision, note, timestamp`.

---

## 7. Design specification database [MUST] (S1)

- **Storage.** `data/designs/<design_id>/spec.json`, `golden_*.jpg` and `zones.png`, mirrored in
  the SQLite `designs` table. Bump `version` on every edit; each inspection records the version
  it used.
- **Where specs come from:**
  1. JewelSynth exports a spec per design. This is the equivalent of a CAD export (cf. Zhu et
     al. [9]).
  2. The golden-image tool (GUI and CLI) detects stones on a defect-free reference photo and
     proposes slots. A human edits roles and tolerances, then saves.
  3. JSON/CSV import from CAD exports. Document the format in `docs/DESIGN_SPEC_FORMAT.md`.
- **Validation.** Slot IDs are unique and inside the canonical frame; no slots overlap beyond a
  threshold; roles are valid; tolerances are > 0; at least one zone exists; `symmetry_order` is
  consistent with the layout.
- **Role helper.** Suggest the largest stone as centre and size groups as side/accent. Every
  suggestion is editable.

---

## 8. Data

### 8.1 JewelSynth: procedural synthetic generator [MUST]

**Purpose.** Synthetic data provides:
- development data on day 1;
- controlled stress tests (lighting, viewing angle, stone size);
- exact ground truth for every slot;
- pretraining before real data arrives (supported by [8], [9], [10]).

It is 2D procedural rendering with OpenCV/NumPy: render at 2× resolution, then downsample for
anti-aliasing. Output is 1024×1024 (`--quick`: 640×640), saved as high-quality JPEG; masks are
PNG.

**Design families (≥ 10: 8 seen, 2 held out).** Stone sizes are given as a fraction of image
width.

| ID | Family | Stones (role) | Purpose |
|---|---|---|---|
| SOL-01 | Solitaire ring head, 4 prongs | 1 centre (10–18%) | simplest case |
| TRIO-01 | Three-stone ring | 1 centre + 2 side (4–8%) | role-aware severity |
| HALO-01 | Halo ring | 1 centre + 12 accent (1.8–3%) | small stones, symmetry |
| ETER-01 | Half-eternity band segment | 15 accent on an arc | repetitive layout |
| CLUS-01 | Flower cluster stud | 1 centre + 6 side | 6-fold symmetry |
| NAVR-01 | Navratna-style 9-stone layout | 1 centre + 8 side, each slot a different colour | wrong-stone / swapped-position checks only possible with a spec |
| MANGO-01 | Mango (paisley) motif pendant, manga-mala style | 1 side + ~16 tiny accent on the outline | Indian design, tiny stones |
| TENN-01 | Tennis-bracelet segment | 10 side in a line | shared prongs |
| PAVE-01 *(held out)* | Pavé panel 5×6 | 30 tiny accent (1.2–1.8%) | unseen design, tiniest stones |
| MARQ-01 *(held out)* | Marquise centre with halo | 1 marquise centre + 14 accent | unseen design and shape |

**Rendering realism checklist:**
- **Metal:** finishes are yellow gold, rose gold, white gold / silver, and oxidised silver
  (dark, low contrast). Shade from a pseudo height map (distance transform) with diffuse and
  specular terms for the light direction. Add brushed/noise texture, edge darkening and specular
  streaks.
- **Stones by cut:**
  - faceted cuts get per-facet brightness, body colour, a dark girdle outline and random
    scintillation sparkles;
  - cabochons and pearls get a smooth dome with a soft highlight.
- **Settings:** prongs and bezels are shaded as metal. An empty setting shows the seat: dark cup
  interior, culet hole, and prongs still present.
- **Hard negatives (Gap 4):** two cases, both labelled `stone` with `hard_negative=true`:
  - saturated glare that washes a present stone out to white;
  - a dark reflection on a present stone that looks like an empty seat.
- **Background:** white, grey gradient, black velvet, beige cloth, or the printed capture tray
  with 4 ArUco markers and a mm scale bar (identical to the real tray in §8.2).
- **Lighting presets** (named; used for splits):
  - L1 diffuse lightbox;
  - L2 ring light;
  - L3 harsh spot with strong glare and shadows;
  - L4 warm ambient (tungsten white balance, lower exposure);
  - L5 dim and noisy.
- **Camera:** rotation; scale 0.8–1.2; translation; perspective tilt 0–30° in bins 0–10, 10–20
  and 20–30; defocus and motion blur; sensor noise; JPEG quality 60–95; white-balance and
  exposure shifts. Store the exact homography.
- **Acceptable manufacturing variation:** every stone gets a small random offset, size and
  rotation well inside tolerance, with status `ok`. The system must **not** flag these.

**Defect injection.** Parameters live in `configs/synth.yaml`, and everything is recorded in
metadata.
- **Missing stone:** by role.
- **Misaligned stone:** offset 0.1–0.6 × diameter; sample densely around the tolerance boundary
  for E3.
- **Tilted stone:** ellipse axis ratio 0.6–0.9 plus asymmetric shadow.
- **Wrong stone:** size ×0.65–0.8 or ×1.2–1.35, a colour swap, or two Navratna slots swapped.
- **Prong defect:** missing, bent outward, or short.
- **Scratch:** 1–3 px Bézier curves, lighter or darker than the metal.
- **Unlabelled surface anomalies (for S3):** dent/pit, porosity cluster, stain/tarnish patch,
  solder blob. These **never** get detector labels.
- **Mix (configurable):** ~45% defect-free, ~35% one defect, ~20% several. Balance by role so
  small accent stones and centre stones are both well represented.
- **Before/after pairs:** for defective pieces, also render the reworked (fixed) state under a
  different view or lighting.

**Pieces and captures.** A *piece instance* is one design plus its own manufacturing variation
and defects. Each piece instance is rendered as 3–5 captures (lighting/view combinations), as in
a real photo session.

**Outputs per dataset version** (`data/synth/<version>/`):
- `images/<split>/*.jpg`;
- YOLO labels (`0 stone, 1 empty_setting, 2 prong_defect, 3 scratch`);
- COCO JSON per split;
- `masks/` for surface defects, with separate values for labelled and unlabelled types;
- `meta/<image_id>.json`, containing:
  - design ID, piece ID, seed, lighting, view parameters and homography;
  - per-slot ground truth: status, true centre, diameter, offset vector, colour;
  - the defect list and hard-negative flags;
  - the ground-truth decision computed by the policy;
- design specs and golden images;
- `manifest.csv` (path, sha256, split, design, lighting, view bin, piece ID);
- an auto-generated `datacard.md`.

**Scale and checks:**
- `--quick` makes ≈ 300 images in under 5 minutes on CPU; `--full` makes ≈ 4,000–6,000.
- Deterministic: the same seed must give identical file hashes (test this).
- Write contact sheets per design × lighting × defect type to `reports/figures/synth_*`.

### 8.2 StoneSet-Real: the team's real dataset (code [MUST]; capture by the team)

**Code and documents to deliver:**
- **`docs/CAPTURE_PROTOCOL.md`:**
  - **Equipment:** phone or webcam on a fixed stand, DIY lightbox, ring light, desk lamp,
    white and black backgrounds, the printed tray.
  - **Pieces:** inexpensive imitation CZ / "AD" pieces from a local market, ≥ 6 designs, ideally
    two identical pieces for some designs. No proprietary designs without written permission.
  - **Capture matrix:** state × lighting L1–L4 × view (V1 top, V2 ~15°, V3 ~30°) × 2 repeats.
  - **Controlled defects:** remove a stone with tweezers; shift a stone off-centre; swap in a
    different-size or different-colour stone; bend or lift a prong; scratch with a needle or fine
    sandpaper; make a small dent.
  - **Defect log template:** piece ID, state ID, slot ID, defect type, and a photo of the defect.
  - **Naming:** `P{piece}_S{state}_L{light}_V{view}_R{rep}.jpg`.
  - Safety notes.
- **ArUco tray:** `python -m jewelinspect tools tray` generates an A4 PDF with 4 ArUco markers
  (DICT_4X4_50) and a 50 mm scale bar, giving orientation and mm-per-pixel.
- **Capture app** (`tools/capture_app.py`, Streamlit; camera via `st.camera_input`, with
  file-upload fallback):
  - dropdowns for piece, state, lighting and view;
  - automatic file names and a metadata CSV;
  - live ArUco detection plus blur and exposure checks before saving, so bad shots are retaken
    on the spot.
- **Annotation:**
  - a Label Studio config (`tools/labelstudio_config.xml`) with the 4 detector classes and the
    slot-status choices;
  - importers for Label Studio JSON, COCO and YOLO;
  - **spec-driven pre-labelling:** register a top-view image to the design, project the expected
    slots as draft boxes and pre-fill statuses from the defect log, then humans correct them.
    Record the time saved.
  - [SHOULD] model-assisted pre-labelling with the synthetic-trained detector.
- **Annotation quality [SHOULD]:** two team members each annotate the same 10% of images. Report
  agreement in the datasheet: IoU-matched F1 for boxes and Cohen's κ for slot status.
- **`docs/DATASHEET.md`**, following "Datasheets for Datasets": motivation, composition,
  collection, preprocessing, uses, distribution, maintenance.

**Suggested size.** 400–800 images from ≥ 6 designs; a minimum credible test set is about 150
images. Real data is primarily a **test set**. Any real images used for fine-tuning must come
from separate pieces, recorded in the split file.

### 8.3 Public data [COULD]
Use MVTec AD (one category) only to sanity-check the PatchCore implementation against published
behaviour. Respect its non-commercial licence, and download it manually. It is not jewellery and
must never be mixed into jewellery results.

### 8.4 Splits and leakage control [MUST]
- **Synthetic:**
  - Split by piece instance, keeping all captures and before/after renders of a piece together:
    train 70 / val 15 / test 15, on seen designs and lighting L1, L2, L4, L5.
  - `test_unseen_design`: PAVE-01 and MARQ-01.
  - `test_unseen_lighting`: L3 (harsh glare) renders of the test-split pieces only, so no
    train or val piece is ever seen under L3.
  - `test_corrupt`: the test split with controlled blur, noise and JPEG levels.
- **Real:** split by physical piece.
  - Two protocols are reported: "seen design" (other pieces of the same design may appear in
    training) and leave-design-out.
- Thresholds are calibrated on val only. Test is used once per final run.
- `tests/test_splits.py` asserts no piece-ID overlap between splits, and that held-out designs
  and lighting never appear in train or val.

---

## 9. Data cleansing and preprocessing [MUST] (rubric 1)

**Cleansing.** Log each step with counts before and after in `reports/cleaning_report.md`:
1. Unreadable or corrupt files, zero-byte files, wrong extension or channel count.
2. Exact and near duplicates (perceptual hash, Hamming threshold), within and across splits.
3. Image-quality flags: blur (variance of Laplacian), under/over-exposure (histogram clipping),
   glare fraction on the piece. Flag these; drop only by a documented rule.
4. Label validation: class IDs, boxes inside the image, zero/negative area, duplicate boxes
   (same class, IoU > 0.9), missing or orphan label files.
5. Spec consistency: images labelled defect-free have exactly the spec's stone count, and every
   slot has a status.
6. Metadata completeness, valid codes and naming convention.
7. Leakage audit across splits (piece IDs, duplicate hashes).
8. Class-balance report; record resampling and weighting decisions.

**Preprocessing.** The same code is used in training and inspection. Notebook 01 includes a
figure of this pipeline.
- Colour constancy (gray-world), then CLAHE on the L channel (Lab).
- Glare mask (high V and low S in HSV, plus morphology). It is used both to down-weight anomaly
  scores and as an uncertainty signal.
- ArUco detection → rectification, mm-per-pixel and orientation, when markers are present.
- Piece segmentation (Otsu or GrabCut, plus morphological clean-up).
- Registration to the design frame (§13.1).
- Letterbox resizing for the detector; SAHI slices for small stones; slot crops for stage 2
  (k × expected diameter, k configurable).
- Train-only augmentation: brightness/contrast, hue shift within metal-colour ranges, glare
  flares, blur, noise, perspective, rotation.

---

## 10. Per-stone feature extraction [MUST] (S2)

There is one row per expected slot per image, plus one row per unassigned detection. Save as
`data/processed/<dataset>/stone_features.csv`.

| Group | Features |
|---|---|
| IDs and context | image_id, piece_id, design_id, data_source, split, slot_id, role, zone, lighting, view_bin, shape |
| Expected | exp_x, exp_y, exp_diam (image px via registration), exp_colour |
| Observed geometry | matched, det_conf, det_x, det_y, det_diam, aspect, ellipticity (fitted ellipse), offset_px, offset_norm (÷ exp_diam), offset_angle, diam_ratio |
| Appearance | Lab means, colour ΔE2000 vs the spec colour, local contrast (stone vs surrounding ring), glare_fraction, dark_fraction (empty-seat cue), sharpness, LBP entropy, GLCM contrast (cf. [1]) |
| Layout | nn_spacing_norm, spacing_deviation vs spec |
| Target | gt_status, gt_defects |

This table feeds the EDA, the classical stage-2 models and the analytics.

---

## 11. Exploratory data analysis [MUST] (rubric 2)

**Deliverables.** Notebook 02, `reports/figures/eda_*.png` and `reports/eda_summary.md`.
- Every figure gets 1–2 written lines of insight.
- Synthetic and real data get separate sections, plus a sim-vs-real comparison that shows
  "pending real data" until real data exists.

**Content:**
- **Composition:** images per design, lighting, view, split and data source; defect-type
  counts; defect-free vs defective; pieces per design.
- **Image statistics:** resolution; brightness, contrast and colour cast by lighting; glare
  fraction; blur scores.
- **Annotations:** boxes per image, class balance, box-size distribution (share of tiny stones),
  spatial heatmaps of stones and defects in the design frame.
- **Stone-level features (tabular):**
  - distributions by status, correlation heatmap, pairplot of key features coloured by status;
  - glare fraction vs empty-setting confusions;
  - offset_norm against the tolerance line;
  - diam_ratio and ΔE for wrong stones;
  - feature shift by lighting.
- **Designs:** stones per design, role mix, stone-size distribution, symmetry.
- **Data quality:** flags, duplicates, label errors found and fixed.
- **Statistical tests** where they add value, e.g. Kruskal–Wallis on glare fraction across
  lighting presets.
- **Closing insight → decision table**, for example:
  - "x% of accent stones are < 12 px" → use SAHI and larger training size;
  - "glare fraction separates L3" → glare mask plus a REVIEW trigger;
  - "imbalance" → weighted loss and macro-F1.

---

## 12. Models (rubric 3)

Every task compares ≥ 2 approaches. Notebook 03 includes a justification table covering
accuracy, speed, data needs and explainability, plus the final choice.

### 12.1 Detector: stones, empty settings, prong defects, scratches [MUST]
- **Candidates:** Ultralytics `yolo26n.pt` (primary) vs `yolo11n.pt`, with the same data, seed
  and epochs.
- **SAHI sliced inference ±:** `AutoDetectionModel.from_pretrained(model_type="ultralytics",
  model_path=...)` and `get_sliced_prediction`. [SHOULD] Also fine-tune on tiles (Akyon et al.
  [7]).
- **Classical baseline (no learning):** Hough circles / LoG blobs plus template matching for
  stones, and a dark-seat heuristic for empty settings.
- **Modes:**
  - `--quick`: about 10 epochs, imgsz 640, CPU, small subset;
  - `--full`: about 100 epochs with early stopping, imgsz 960–1024, GPU or Colab.
- **Outputs:** `models/detector/<run>/`, a metrics JSON and a model card.

### 12.2 Registration [MUST]
See §13.1. Two strategies are compared.

### 12.3 Stage-2 stone-condition classifier on slot crops (cascade, cf. Chen et al. [6]) [MUST]
- **Labels:** ok, empty, misaligned, tilted, wrong_stone, prong_defect. This is the primary
  status, with the priority order set in config.
- **(a) Classical ML on §10 features:** Logistic Regression, Random Forest,
  HistGradientBoosting and SVM-RBF; GroupKFold by piece; class weights; permutation importance.
- **(b) CNN on crops:** MobileNetV3-Small or ResNet-18 (ImageNet weights), fine-tuned with
  weighted cross-entropy. [COULD] Grad-CAM.
- **(c) [SHOULD] Fusion:** average the calibrated probabilities, or stack the models.

### 12.4 One-class surface and setting anomaly model [MUST] (S3)
- **PatchCore (Roth et al. [4]), minimal in-repo implementation:**
  - frozen ImageNet backbone: ResNet-18 for `--quick`, WideResNet-50-2 for `--full`;
  - layer2 + layer3 features with 3×3 local aggregation;
  - greedy coreset subsampling (1–10%);
  - nearest-neighbour patch distance, upsampled and Gaussian-smoothed into an anomaly map;
  - image score = maximum of the map.
- Train only on defect-free images. Compare a per-design memory bank with one shared across
  designs.
- **Baseline:** registered reference difference, i.e. a 1 − SSIM map against the design's golden
  image (`skimage.metrics.structural_similarity(..., full=True)`).
- Mask both methods to metal and setting zones from the spec, and down-weight glare pixels.
- Calibrate thresholds on val, e.g. the 99th percentile of scores on good images. Document the
  choice.
- [COULD] Cross-check against anomalib's PatchCore if it installs cleanly.

### 12.5 Whole-system baseline: design-agnostic [MUST]
Detector only: count the stones and compare with the expected count. No registration, no slot
identity, no role-aware severity. This is required for the headline comparison (E2).

### 12.6 [COULD] Learned decision model
Gradient boosting on aggregated defect features predicting the decision, compared against the
rule policy.

---

## 13. Inspection engine [MUST]

### 13.1 Registration to the design frame
- Optional rectification first, using the ArUco tray.
- **Strategy A (appearance):** AKAZE/ORB/SIFT features on CLAHE greyscale, ratio test, and a
  RANSAC similarity (`cv2.estimateAffinePartial2D`) or homography, restricted to the piece mask.
- **Strategy B (geometry, design-aware):**
  - fit a RANSAC similarity from detected stone and empty-setting centres to the spec slot
    centres (robust to missing and extra stones), then refine with ICP;
  - for rotationally symmetric designs, try the `symmetry_order` candidate rotations, keep the
    lowest residual, and flag the result if it is ambiguous.
- Keep the strategy with the lower robust residual. Output `registration{method, residual_norm,
  inlier_ratio, ok}`.
- **Evaluate on synthetic data with known homographies:** mean slot-centre error (px and % of
  diameter) and failure rate (> 0.25 × diameter), per lighting and view bin.

### 13.2 Slot verification
1. Project the spec slots into the image. The cost between a slot and a detection (stone or
   empty setting) is centre distance ÷ expected diameter.
2. Assign with the Hungarian algorithm (`scipy.optimize.linear_sum_assignment`), with gating.
3. Assign each slot a status:

| Situation | Status |
|---|---|
| Unmatched slot, and an `empty_setting` box or the crop classifier agrees | `missing` |
| Unmatched slot, no confirming evidence | `unverified` |
| Matched, but beyond the offset tolerance | `misaligned` |
| Size or colour outside tolerance | `wrong_stone` |
| Stage-2 classifier flags it | `tilted` or `prong_defect` |

4. Count check: expected vs found. Detections that cannot be assigned become `extra`, which is
   an uncertainty trigger.

### 13.3 Defect aggregation
Merge slot verdicts, detector defect boxes and anomaly regions into one `Defect` list. Anomaly
regions are connected components above threshold with a minimum area. Attribute each defect to a
slot or zone and de-duplicate overlapping evidence.

### 13.4 Severity and quality score (Gap 5)
- `severity = clip(base[type] × role_weight[role] × zone_weight[zone] × extent, 0, 1)`.
  - Levels: minor < 0.3 ≤ major < 0.7 ≤ critical.
  - For defects without a stone, role weight is 1.
- `extent`:
  - misalignment: offset_norm ÷ (2 × tolerance), capped at 1;
  - scratch: length or area relative to a reference;
  - missing or wrong stone: 1.
- `quality_score = 100 × Π(1 − severity_i)`, so several defects compound.
- Initial `configs/policy.yaml`. These values are **assumptions**, to be tuned on val and
  ideally reviewed by a jeweller.
  - With them, a missing accent stone comes out *major*, a missing centre stone *critical*, and
    a short scratch *minor*.

```yaml
role_weight: {centre: 1.0, side: 0.75, accent: 0.55}
zone_weight: {centre_setting: 1.0, setting: 0.8, metal_front: 0.6, metal_edge: 0.4}
defects:          # base severity, reworkable?
  missing_stone:    {base: 0.9,  reworkable: true}
  wrong_stone:      {base: 0.8,  reworkable: true}
  misaligned_stone: {base: 0.8,  reworkable: true}
  prong_defect:     {base: 0.7,  reworkable: true}
  tilted_stone:     {base: 0.7,  reworkable: true}
  scratch:          {base: 0.6,  reworkable: true}
  surface_anomaly:  {base: 0.5,  reworkable: true}
non_reworkable_if:  # e.g. the seat itself is damaged
  - {all_of: [missing_stone, prong_defect], same_slot: true, role: centre}
levels: {major: 0.3, critical: 0.7}
decision: {max_critical_before_reject: 3, pass_min_quality: 80}
costs:            # truth → decision; used for cost-weighted error (assumption)
  escape: 10      # defective → PASS
  false_reject: 5 # good → REJECT
  false_rework: 1 # good → REWORK
  under_reject: 2 # needs REJECT → REWORK
  review: 0.5     # any → REVIEW (inspector time)
```

### 13.5 Decision
1. **Decide from confident findings:**
   - REJECT if any defect is non-reworkable, or the number of critical defects is ≥
     `max_critical_before_reject`;
   - otherwise REWORK if any defect is major or critical, or `quality_score < pass_min_quality`;
   - otherwise PASS, with minor findings listed as notes.
2. **Decision-relevant uncertainty:** recompute the decision twice, once treating every
   uncertain finding as a defect and once as not a defect. If the two decisions differ, or a
   global trigger fires (§13.6), output **REVIEW**. Otherwise keep the decision and record the
   uncertainty as a note.
3. **Explanation:** list the rules that fired, with evidence (slot IDs, measurements,
   confidences).

### 13.6 Uncertainty signals and calibration
- **Signals:**
  - detector confidence in an ambiguous band;
  - stage-2 margin or entropy;
  - disagreement between geometry/detector and stage 2;
  - [SHOULD] instability under test-time augmentation (flip, ±brightness);
  - registration residual or inlier ratio;
  - glare fraction inside a slot;
  - anomaly score in an ambiguous band in a critical zone;
  - image-quality flags;
  - unassigned detections or a large count mismatch (wrong design?).
- [COULD] Split-conformal prediction sets for slot status.
- **`calibrate` command:** on val, choose thresholds that keep the **escape rate** (truly
  defective → PASS) ≤ a target (default 1%) while minimising the review rate. Write the chosen
  values, with date and data source, into the `calibrated:` block of `policy.yaml`.

### 13.7 Corrective actions
Use templates per defect type and role, e.g. "Re-set accent stone in slot H07; check seat and
prongs". Show them in the GUI and in PDF reports.

### 13.8 Ground-truth decisions for evaluation
- **Synthetic:** apply the same policy to the ground-truth defects. This measures how detection
  errors propagate into decisions; say so explicitly.
- **Real:** the team assigns decisions using the policy. [SHOULD] A practising jeweller reviews
  the policy; this is a human task, and its outcome is recorded honestly.

### 13.9 Edge cases (each needs a test)
- all stones missing;
- no detections;
- corrupt or blank image;
- wrong design selected;
- symmetric design;
- extreme glare;
- piece partly out of frame;
- two pieces in frame.

---

## 14. Evaluation and experiments (rubric 4, 4a)

### Protocol
- Report metrics on untouched test splits, with 95% bootstrap confidence intervals that
  resample **pieces**, not images.
- [SHOULD] Use 3 training seeds in `--full`.
- Every result row records data source, split, model version and config hash.
- Flow: `results/*.json|csv` → auto-generated `reports/results.md` and `paper/tables/*.tex`.

### Metrics
- **Detection:** precision, recall, mAP@0.5, mAP@0.5:0.95, per-class AP; recall by stone-size bin
  (< 12 px, 12–24, 24–48, > 48 expected diameter).
- **Slot verification:** per-status precision/recall/F1, macro-F1, confusion matrix; count
  exact-match rate and MAE; piece-level missing-stone detection rate.
- **Registration:** slot-centre error (px and % of diameter) and failure rate.
- **Anomaly:** image AUROC, pixel AUROC, AUPRO (per-region overlap up to FPR 0.3, as defined
  for MVTec AD), and F1 at the calibrated threshold — reported separately for labelled and
  unlabelled defect types.
- **Decision:**
  - 4×4 confusion matrix and macro-F1;
  - escape rate, false-reject rate, review rate;
  - accuracy on auto-decided pieces;
  - cost-weighted error (cost matrix in `policy.yaml`, documented as an assumption);
  - risk–coverage curve.
- **Efficiency:** latency per stage (ms) and pieces per minute on CPU, with the CPU model
  recorded.

### Experiments
Each experiment is one function, one results file and one figure or table.

| ID | Question | Synopsis link |
|---|---|---|
| E1 | Detection: YOLO26n vs YOLO11n vs classical; ± SAHI; broken down by stone size | O3, Gap 4 |
| **E2** | **Design-aware vs design-agnostic** missing/misaligned-stone detection (slot and piece level) and count accuracy; ablation with vs without the `empty_setting` class | **Gap 3**, Gap 4 |
| E3 | Misalignment sensitivity: detection rate vs offset (% of diameter) around the tolerance; false alarms on acceptable variation | O4 |
| E4 | Stage-2: classical models vs CNN vs fusion (macro-F1, per-class recall, confusion, feature importance) | O6, S2 |
| E5 | Anomaly: PatchCore (per-design vs shared; ResNet-18 vs WRN-50) vs SSIM-diff; labelled vs unseen defect types | S3 |
| E6 | Decisions: confusion, escape / false-reject / review rates, cost; risk–coverage with vs without REVIEW; role-aware vs role-agnostic severity; human-in-the-loop simulation with an oracle reviewer | O5, S4, Gap 5 |
| E7 | Robustness: leave-design-out, unseen lighting L3, view-angle bins, blur/noise/JPEG levels; absolute values and relative drop vs nominal (cf. [5]) | S6 |
| E8 | Sim-to-real: synthetic-only → real; real-only (if enough); synthetic pretrain + real fine-tune; few-shot curve over k real pieces. Prints "real dataset not found" until real data exists | Gap 1 |
| E9 | Efficiency per stage | practicality |

**Ablations:** no registration, no glare mask, no CLAHE, no SAHI, no stage 2, registration
strategy A vs B.

**Error analysis [MUST].** For each experiment, build galleries of false negatives and false
positives with short written causes (glare, tiny stone, registration failure…). Save to
`reports/error_analysis.md`.

### Research hypotheses
Report the outcome whatever it is. Negative results are discussed, not hidden.
- **H1:** design-aware verification beats design-agnostic detection on missing-stone recall at
  matched precision, especially for small stones.
- **H2:** an explicit `empty_setting` class improves missing-stone detection.
- **H3:** slicing improves recall on the smallest stones.
- **H4:** decision-relevant REVIEW routing lowers escapes at a modest review rate.

---

## 15. GUI: Streamlit multipage app in `app/` (rubric 4b)

### Global
- Wide layout. The sidebar shows the active design, the active batch, and a **data-source
  badge**.
- **Decision colours:** PASS green, REVIEW amber, REWORK blue, REJECT red.
- **Slot colours:** ok green, missing red, misaligned orange, wrong stone purple, tilted yellow,
  prong magenta, unverified grey. Always pair a colour with a text label.
- Every chart is labelled with its data source.
- Models are cached; errors are friendly; everything works offline.

### Pages
| # | Page | Priority | Contents |
|---|---|---|---|
| 1 | Home | MUST | KPIs (inspections, first-pass yield, review rate, top defect), recent inspections, banner when showing simulated-demo data |
| 2 | Inspect | MUST | See the detail below this table |
| 3 | Review queue | MUST | pending REVIEW items with evidence; reviewer, final decision, note; overrides stored; agreement/override statistics |
| 4 | Batch | MUST | multi-file / zip upload or folder path; batch ID; progress; summary (decision mix, first-pass yield, Pareto, per-slot heatmap); CSV + PDF export |
| 5 | History & reinspection | MUST | filters (date, design, batch, decision, source); open any inspection; reinspect a piece and compare before/after (resolved / remaining / new defects) |
| 6 | Analytics | MUST | defect frequency and Pareto, design-wise distribution, **position-wise patterns** (per-slot defect rate drawn on the design image), trend over time, decision mix, review and override rates |
| 7 | Design library | MUST | view specs over golden images; register a design from a golden image (auto-proposed slots → editable table with roles and tolerances → preview → save); JSON import/export |
| 8 | Production-line simulator | SHOULD | See the detail below this table. Always labelled **SIMULATION** |
| 9 | Model & data | MUST | EDA highlights, evaluation tables and figures read from `results/`, model cards, datasheet, policy table |
| 10 | Settings | COULD | view/edit `policy.yaml` with validation and an audit note |

**Inspect page (2).**
- Choose a design ([SHOULD] auto-suggest the best-matching registered design), then upload an
  image or capture one with the camera, and run.
- **Overlay toggles:** boxes, slot IDs, status markers, anomaly heatmap, glare mask, golden
  reference side-by-side.
- **Results:**
  - expected vs found count;
  - slot table and defect table (type, slot, role, severity level, confidence);
  - quality-score gauge and the decision badge with its "why";
  - corrective actions and uncertainty notes;
  - latency per stage.
- **Buttons:** save, send to review, download PDF.

**Production-line simulator (8).**
- JewelSynth streams pieces at a chosen rate and defect mix.
- Scenario: "drift at slot k after N pieces" (e.g. a worn setting tool).
- Live KPIs and a p-chart of the defective fraction with 3σ limits.
- An alert points to the drifting slot.

[COULD] `tools/live_inspect.py`: an OpenCV webcam window that runs an inspection every N frames.

**Tests:** an AppTest smoke test per page (loads, no exception, key widgets present) against a
seeded temporary DB.

---

## 16. Database, history and reports [MUST]

- **SQLite** at `data/app_store/jewelinspect.db`. Tables:
  - `designs`, `batches`, `pieces`;
  - `inspections`: includes `parent_inspection_id` (for reinspection), `data_source`,
    `config_hash`, `model_versions` and latency;
  - `slot_results`, `defects`, `reviews`.
  - Images and overlays live under `data/app_store/`, referenced by relative paths.
- **`demo seed`** creates:
  - designs;
  - about 10 batches of simulated-demo inspections spread over the previous 14 days;
  - pending REVIEW items;
  - one before/after reinspection pair.
  Everything it creates is marked `simulated-demo`. `demo reset` removes it all.
- **PDF reports (ReportLab):**
  - **Per piece:** IDs, timestamp, design and version, images (original, overlay, heatmap),
    decision and score, slot summary, defect table, uncertainty notes, actions, reviewer block,
    data source, model versions, config hash.
  - **Per batch:** KPIs, Pareto, per-slot heatmap, list of non-PASS pieces.

---

## 17. Non-functional requirements

- **Performance** (laptop CPU, 640 px):
  - inspection ≤ 3 s per image without SAHI, ≤ 10 s with SAHI;
  - app cold start ≤ 15 s;
  - JewelSynth ≥ 3 images/s.
- **Reliability:** bad input never crashes anything; the user gets a clear message instead.
  Every inspection stores model and config versions.
- **Size:** committed demo assets total ≤ 50 MB. Data and weights are gitignored.
- **Licences:** list third-party licences in the README (Ultralytics AGPL-3.0, datasets).
- **Ethics:** photograph only imitation pieces or pieces you have permission for; no personal
  data.

---

## 18. Repository layout

```
jewel-inspect/
├── CLAUDE.md  README.md  PROGRESS.md  requirements.txt  pyproject.toml  .gitignore
├── configs/        default.yaml  synth.yaml  train_detector.yaml  train_stage2.yaml  train_anomaly.yaml  policy.yaml
├── src/jewelinspect/
│   ├── __main__.py  cli.py  schemas.py  config.py
│   ├── designs/    spec io, validation, registry, golden-image slot proposal
│   ├── synth/      families.py  render_metal.py  render_stone.py  lighting.py  camera.py  defects.py  generator.py
│   ├── data/       ingest.py  importers.py  validate.py  clean.py  split.py  manifest.py
│   ├── preprocess/ color.py  glare.py  aruco.py  segment.py  register.py  slicing.py  augment.py
│   ├── features/   stone_features.py
│   ├── models/     detector.py  classical.py  stage2.py  patchcore.py  ssim_diff.py
│   ├── inspect/    matching.py  verify.py  aggregate.py  severity.py  decision.py  uncertainty.py  actions.py  pipeline.py
│   ├── eval/       metrics.py  experiments.py  robustness.py  bootstrap.py  plots.py  tables.py  audit.py
│   ├── store/      db.py  repository.py  demo_seed.py
│   ├── reports/    pdf.py
│   └── viz/        overlays.py
├── app/            Home.py  pages/1_Inspect.py … pages/9_Settings.py  components/
├── notebooks/      01_cleaning_preprocessing.ipynb  02_eda.ipynb  03_model_building.ipynb  04_evaluation.ipynb  05_colab_training.ipynb
├── tools/          capture_app.py  labelstudio_config.xml  live_inspect.py
├── data/           designs/  synth/  real/{raw,annotations,defect_log.csv,pieces.csv}  processed/  app_store/
├── models/         demo/   (weights for the offline demo)
├── results/  reports/{figures,screenshots}/  paper/{main.tex,refs.bib,tables/,figures/}
├── docs/           PROJECT_SPEC.md  SYNOPSIS.md  ARCHITECTURE.md  POLICY.md  DESIGN_SPEC_FORMAT.md  DATASHEET.md  MODEL_CARD.md
│                   CAPTURE_PROTOCOL.md  ANNOTATION_GUIDE.md  VIVA_NOTES.md  DEMO_SCRIPT.md  DECISIONS.md  TRACEABILITY.md
└── tests/
```

---

## 19. Phases and acceptance checks

**How to read this section.**
- Week numbers follow the synopsis timeline. The software can run ahead of the calendar; steps
  that need real data follow the team's capture schedule.
- Each phase ends with the workflow in CLAUDE.md: run checks, update docs, commit, report, stop.

### Phase 0: Foundations (Week 1)
**Tasks:**
- `git init` and `.gitignore`;
- venv instructions for Windows, macOS and Linux;
- `requirements.txt` with CPU torch by default, plus a note on CUDA;
- package skeleton, Typer CLI, config loader, `schemas.py`, logging;
- pytest and ruff set up;
- stubs: PROGRESS.md, DECISIONS.md, VIVA_NOTES.md, TRACEABILITY.md.

**Accept:**
- a fresh venv install succeeds;
- `python -m jewelinspect --help` lists the command groups;
- tests are green and `ruff check .` is clean;
- `reports/environment.md` records OS, Python, CPU/GPU and package versions.

### Phase 1: Design specs + JewelSynth (Weeks 1–2)
**Accept:**
- the ≥ 10 families in §8.1 each have a valid spec and a golden image;
- `synth --quick` makes ≈ 300 images in < 5 minutes, with labels, masks, metadata, manifest and
  datacard;
- contact sheets exist for every design × lighting × defect type;
- validators pass 100%;
- the determinism test passes;
- the split test proves that held-out designs and lighting are absent from train and val.

### Phase 2: Walking skeleton (Week 2)
**Tasks:**
- classical stone and empty-seat finder;
- basic Strategy B registration;
- Hungarian slot matching;
- simple severity and decision;
- `inspect` CLI writing InspectionResult JSON and an overlay PNG;
- a bare Inspect page.

**Accept:**
- `inspect` gives sensible results on 5 synthetic images: PASS, missing accent stone,
  misaligned stone, missing centre stone, and a glare case;
- the Streamlit page shows the overlay and the decision;
- an end-to-end pytest passes.

### Phase 3: Real-data tooling (must be ready by Week 3)
**Accept:**
- CAPTURE_PROTOCOL.md and ANNOTATION_GUIDE.md are complete;
- the tray PDF is generated, and its markers are detected in a synthetic render (test);
- the capture app runs (camera or upload fallback) and writes correctly named files plus a
  metadata CSV;
- the Label Studio config exists;
- importers pass round-trip tests on tiny fixtures (Label Studio JSON, COCO, YOLO);
- spec-driven pre-labelling produces draft boxes for a fixture;
- a DATASHEET.md template exists.

### Phase 4: Cleansing, preprocessing, registration, stone features (Weeks 6–7; synthetic now, real in Phase R)
**Accept:**
- `data validate` and `data clean` write `reports/cleaning_report.md` with before/after counts
  per check;
- the preprocessing figure exists;
- registration is evaluated on synthetic data for both strategies, per lighting and view bin;
- `stone_features.csv` is built;
- notebook 01 runs top-to-bottom.

### Phase 5: EDA (Weeks 6–7)
**Accept:**
- notebook 02 runs top-to-bottom;
- ≥ 20 figures, each with a written insight;
- the insight → decision table exists;
- the sim-vs-real section is present (as a placeholder until real data exists).

### Phase 6: Models (Weeks 8–10)
**Accept:**
- every model trains with `--quick` on CPU, with training times recorded;
- detector comparison, including the classical baseline and SAHI;
- stage 2: classical vs CNN;
- PatchCore plus the SSIM baseline;
- the design-agnostic baseline;
- weights and model cards are saved, and demo weights are copied to `models/demo/`;
- notebook 03 shows the justification table;
- notebook 05 runs `--full` training on Colab. Check its syntax; the team runs it. It must work
  both by `git clone` of the team's repo and by uploading a zip, and must zip the weights for
  download.

### Phase 7: Inspection engine (Weeks 11–12)
**Accept:**
- the full pipeline in §13 works;
- `calibrate` writes thresholds;
- unit tests cover matching, severity, decision rules, decision-relevant uncertainty and every
  edge case in §13.9;
- batch `inspect` runs over the synthetic test split;
- the determinism check passes.

### Phase 8: Evaluation (build in Weeks 11–12; final runs reported in Weeks 15–16)
**Accept:**
- `evaluate --all --quick` regenerates the results JSON, `reports/results.md`, figures and paper
  tables for E1–E7, E9 and the ablations;
- E8 reports "pending real data";
- confidence intervals are included;
- the error-analysis report exists;
- runtimes are recorded.

### Phase 9: Full GUI, database, analytics, simulator, reports (Weeks 13–14)
**Accept:**
- every MUST page works offline after `demo seed`;
- AppTest smoke tests are green;
- per-piece and batch PDFs open;
- the simulator flags an injected drift;
- `docs/DEMO_SCRIPT.md` has been walked through and timed;
- [SHOULD] screenshots of every page are saved to `reports/screenshots/`, if a headless browser
  is available.

### Phase 10: Hardening, docs, paper, demo (Weeks 15–16)
**Accept:**
- a fresh-clone test in a new venv (install → demo seed → app → tests), with timings recorded in
  the README;
- honesty audit: `python -m jewelinspect audit` traces every number in the README and paper back
  to `results/`;
- all docs are complete;
- the paper compiles (or is Overleaf-ready), with generated tables and only verified references;
- VIVA_NOTES has ≥ 40 questions and answers;
- every TRACEABILITY row links to evidence.

### Phase R: Real-data integration (from Week 5 onwards; repeat as the data grows)
**Trigger:** the team's images and annotations are in `data/real/raw/`.

**Accept:**
- the full chain runs on real data: import → validate → clean → features → EDA (real, plus
  sim-vs-real) → fine-tune the detector, stage 2 and PatchCore (on real good images) →
  calibrate on real val → E1–E8 on real data;
- README, results and paper are updated;
- real and synthetic numbers are never mixed.

---

## 20. Documentation and paper

- **README.md:**
  - problem, features, architecture image;
  - quickstart (Windows and macOS/Linux) and demo;
  - an auto-generated results summary;
  - datasets, limitations, licences;
  - team and guide (from the synopsis);
  - how to cite.
- **docs/:**
  - ARCHITECTURE (mermaid diagram), POLICY, DESIGN_SPEC_FORMAT;
  - DATASHEET, MODEL_CARD (per model: intended use, data, metrics, limitations);
  - CAPTURE_PROTOCOL, ANNOTATION_GUIDE;
  - VIVA_NOTES, DEMO_SCRIPT, DECISIONS, TRACEABILITY.
- **paper/:** IEEE conference format (IEEEtran), titled as in the synopsis.
  - **Sections:** Abstract, Introduction, Related Work, Problem Formulation (logical vs
    structural defects; the design specification), Dataset (StoneSet-Real + JewelSynth), Method,
    Experiments, Results, Discussion & Limitations, Conclusion.
  - **Tables** are generated from `results/`.
  - **Contributions** map one-to-one to synopsis Gaps 1–5 and are claimed only "to the best of
    our knowledge", as in the synopsis.
  - **References:**
    - start from the 10 synopsis papers;
    - verify each DOI or URL by web search and record the check in
      `paper/REFERENCES_CHECK.md`;
    - never add a reference you have not verified;
    - mark claims that need a source as `[CITE?]`, including the industry statistics in the
      synopsis introduction.

---

## 21. Demo script outline (8–10 min; write the full version to `docs/DEMO_SCRIPT.md`)

1. **Problem (30 s):** manual loupe inspection; logical vs structural defects; the design-aware
   idea.
2. **Design library (1 min):** the HALO-01 spec (roles, tolerances); register a new design from
   a golden image live.
3. **Inspect (2.5 min):**
   - good piece → PASS;
   - missing accent stone → REWORK, with slot ID and corrective action;
   - missing centre stone plus damaged prong → REJECT;
   - harsh-glare image → REVIEW, with reasons;
   - a dent caught only by the anomaly heatmap (an unlabelled defect type).
4. **Review queue (45 s):** override a REVIEW item.
5. **Reinspection (30 s):** before/after of the reworked piece.
6. **Batch + analytics (1 min):** PDF batch report, Pareto, per-slot heatmap.
7. **Production-line simulation (1 min):** drift at one slot → p-chart alarm, and the heatmap
   points to that slot.
8. **Results (1.5 min):** E2 headline, E1 by stone size, E6 risk–coverage, E7 robustness,
   sim-to-real, honest limitations.
9. **Close (30 s):** contributions vs Gaps 1–5; future work.

**Backups:** a screen recording, an offline laptop, and a sample-image folder.

---

## 22. What the team does (Claude Code cannot)

- **Weeks 1–2:** buy or borrow pieces, print the tray, set up lighting and the camera stand.
- **Weeks 3–5:** capture images and create controlled defects, keeping the defect log.
- Annotate and verify labels; double-annotate 10%.
- Run `--full` training on Colab if no local GPU is available.
- [SHOULD] Ask a jeweller or QC person to review the severity and decision policy, and record
  what they said, or that it was not possible.
- Study VIVA_NOTES, rehearse the demo, prepare slides, and show the guide progress weekly using
  PROGRESS.md.

---

## 23. Known pitfalls

- **Symmetric designs** make slot identity ambiguous. Use `symmetry_order` and tray orientation,
  and flag ambiguous results.
- **Glare** can wash a stone white, and a dark reflection can mimic an empty seat. Counter with
  hard negatives in synthetic data, the glare mask, and a REVIEW trigger.
- **Tiny stones:** use SAHI, tiles or a larger imgsz, and always report results by size bin.
- **Leakage:** the same piece under different lighting must stay in one split. Use group splits.
- **Synthetic optimism:** report real results separately and include a sim-to-real section.
- **Ultralytics output folders:** it writes to `runs/` by default; pass explicit `project` and
  `name`.
- **Version conflicts** (OpenCV 4 vs 5 and others): pin a set that has been tested together.
- **Windows:** multiprocessing spawn, `num_workers=0`, long paths.
- **Streamlit reruns:** use `st.cache_resource` for models and one DB connection per session.
- **Big files in git:** gitignore data and weights; keep demo assets ≤ 50 MB.

---

## 24. References

These come from the synopsis. Verify the DOIs in Phase 10.

1. B. H. Y. Chow, C. C. Reyes-Aldasoro, "Automatic Gemstone Classification Using Computer
   Vision," *Minerals*, vol. 12, no. 1, 2022.
2. X. Huo, "Multimodal Diamond Inclusion Detection and Clarity Grading via Enhanced YOLOv7 with
   ECA and ASFF Modules," *Informatica*, vol. 50, 2026.
3. P. Bergmann, K. Batzner, M. Fauser, D. Sattlegger, C. Steger, "Beyond Dents and Scratches:
   Logical Constraints in Unsupervised Anomaly Detection and Localization," *IJCV*, vol. 130,
   2022.
4. K. Roth, L. Pemula, J. Zepeda, B. Schölkopf, T. Brox, P. Gehler, "Towards Total Recall in
   Industrial Anomaly Detection," *CVPR*, 2022.
5. A. Baitieva, Y. Bouaouni, A. Briot, D. Ameln, S. Khalfaoui, S. Akcay, "Beyond Academic
   Benchmarks: Critical Analysis and Best Practices for Visual Industrial Anomaly Detection,"
   arXiv:2503.23451, 2025.
6. J. Chen, Z. Liu, H. Wang, A. Núñez, Z. Han, "Automatic Defect Detection of Fasteners on the
   Catenary Support Device Using Deep Convolutional Neural Network," *IEEE Trans. Instrum.
   Meas.*, vol. 67, 2018.
7. F. C. Akyon, S. O. Altinuc, A. Temizel, "Slicing Aided Hyper Inference and Fine-tuning for
   Small Object Detection," *ICIP*, 2022.
8. Z. Song, A. A. R. M. Abu Ebayyeh, "Learning from synthesized data for quality assurance in
   open-source microcontroller manufacturing," *Measurement*, vol. 253, 2025.
9. X. Zhu, P. Mårtensson, L. Hanson, M. Björkman, A. Maki, "Automated assembly quality inspection
   by deep learning with 2D and 3D synthetic CAD data," *J. Intell. Manuf.*, vol. 36, 2025.
10. D. Schraml, G. Notni, "Synthetic Training Data in AI-Driven Quality Inspection: The
    Significance of Camera, Lighting, and Noise Parameters," *Sensors*, vol. 24, 2024.

Tools and methods to cite after verification: Ultralytics YOLO, SAHI, "Datasheets for Datasets"
(Gebru et al.), "Model Cards for Model Reporting" (Mitchell et al.).
