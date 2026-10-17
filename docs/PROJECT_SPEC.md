You are the lead engineer for our college AI/ML project. Build the complete, working, demonstrable project described below in this folder, end to end: code, synthetic data, trained models, experiments, GUI, documentation and a paper draft. Keep working through every phase until the Definition of Done is met.

PROJECT: "Design-Aware AI for Jewellery Defect Inspection". System name: JewelInspect. Python package: jewelinspect.
CONTEXT: RV College of Engineering, Bengaluru. AI & ML (IS353IA) Experiential Learning, 2026–27. We are judged on three things:
(a) The lab rubric: data cleansing and preprocessing; complete EDA; algorithm selection and model building; evaluation with proper metrics; prediction/classification results; a GUI.
(b) The Experiential Learning (EL) scheme: journal-paper preparation (Phase I, 20 marks) and analysis/completion/submission (Phase II, 20 marks).
(c) A viva in which we must explain every part.

# STEP 0: START OR RESUME (always do this first)
A. If PROGRESS.md exists, this is a RESUME:
   - Read CLAUDE.md, PROGRESS.md, docs/PROJECT_SPEC.md and `git log --oneline -20`, run the tests, and continue from the first unfinished phase.
   - Never redo finished work.
   - If data/real/raw/ now contains our photos and Phase R is not done, run Phase R after the current phase.
B. Otherwise this is a fresh START:
   1. Run `git init` and add a .gitignore covering .venv, data/, models/ (except models/demo/), caches and runs/.
   2. Save this ENTIRE prompt, verbatim, to docs/PROJECT_SPEC.md. It is the spec for every future session.
   3. Create CLAUDE.md, under 150 lines, containing:
      - the RULES and WORKFLOW sections below;
      - a commands table (keep it current) and a repo map;
      - the line "Before any work: read PROGRESS.md and the relevant part of docs/PROJECT_SPEC.md."
   4. Create PROGRESS.md listing every phase (0–10 and R) as unchecked.
   5. Check the machine for real: OS, Python version, CPU, RAM, free disk, CUDA or Apple GPU, git. Write the results to reports/environment.md.
   6. Use Python 3.11 or 3.12 in a project venv (.venv). If neither is installed, tell us exactly how to install it, then stop.

# RULES (non-negotiable)
1. Never fabricate. No invented numbers, results, datasets, citations, DOIs, quotes or "expert feedback".
   - Every number in the README, notebooks, GUI, reports and paper must be produced by code in this repo and be traceable to a file in results/.
   - If something fails or a result is bad, say so. Report negative results; never hide them.
2. Label the data source everywhere. Every result, figure, table, GUI chart and database row is tagged synthetic, real or simulated-demo. Never present synthetic performance as real-world performance.
3. No leakage. Split by physical piece (real data) or piece instance (synthetic data), never by image. Held-out designs and held-out lighting stay unseen until final evaluation, and tests must enforce this.
4. Reproducible:
   - fixed seeds and YAML configs in configs/;
   - pinned versions, pinned only after confirming they install together here (watch for OpenCV 4 vs 5 conflicts);
   - dataset manifests with SHA-256 hashes;
   - one command regenerates every figure and table.
5. CPU-first, offline demo. Everything must run on an ordinary laptop CPU. Three training modes:
   - --quick: minutes, used by tests;
   - --standard: feasible on CPU, about 2 hours total across all models; used for reported results when there is no GPU;
   - --full: GPU or Colab.
   The GUI makes no network calls at runtime. If a model file is missing, it shows a visible warning and degrades gracefully.
6. Cross-platform (Windows, macOS, Linux):
   - use pathlib and no shell-only scripts;
   - the entry point is `python -m jewelinspect ...`;
   - on Windows use num_workers=0 and guard multiprocessing with if __name__ == "__main__".
7. Policy is configuration. Severity weights, tolerances, thresholds and decision rules live in configs/policy.yaml and are documented as assumptions in docs/POLICY.md. Never hard-code them.
8. No silent scope cuts. If something is infeasible, choose the closest alternative, record it in docs/DECISIONS.md (date, decision, reason, impact), and mention it in the phase report.
9. Permissions:
   - Allowed without asking: creating or editing files in this folder, pip installs into .venv, and downloading pretrained weights or packages under 500 MB.
   - Ask first for: deleting files you did not create, downloads over 500 MB, system-level installs, and anything that costs money.
10. Keep it simple.
   - Every dependency gets a one-line reason in docs/DECISIONS.md.
   - Code must be explainable by 5th-semester students; docstrings say why, not just what.
11. Run long jobs (training, large data generation) in the background with a log file. Check progress periodically and keep working on other tasks meanwhile.

# WORKFLOW
- Work through Phases 0–10 in order WITHOUT waiting for us between phases.
- Before each phase, re-read its section in docs/PROJECT_SPEC.md (your context may have been compacted). List the phase's tasks as a checklist.
- After each phase:
  1. Run its acceptance checks for real.
  2. Update PROGRESS.md (done, next, known issues, what the team must still provide), docs/VIVA_NOTES.md (what, why, alternatives, likely examiner questions with answers) and docs/DECISIONS.md.
  3. Get `ruff check .` clean and `python -m pytest -q` green.
  4. Commit with `git commit -m "phase N: …"`.
  5. Print a short report that includes the real command output.
- Stop and ask us ONLY if:
  - an acceptance check still fails after a serious attempt to fix it;
  - you would have to cut scope;
  - you need something only we can provide (real photos, a GPU run, money, a large download);
  - an action is irreversible.
- Never mark a check as passed unless you ran it.

# PROJECT CONTEXT (from our approved synopsis)
PROBLEM. Stone setting is one of the main sources of defects and rework in jewellery manufacturing.
- Common defects: missing stones; loose or tilted stones; incorrectly positioned stones; damaged or wrongly shaped prongs; scratches on the surrounding metal.
- Inspection today is manual (loupes, special lighting, reference designs), and suffers from fatigue, limited speed and variation between inspectors.
- Jewellery is hard for machine vision: stones are tiny, look alike, reflect and refract light, and the metal glares.
AIM. Detect and localise defects, verify stone count and placement against the design specification, assess severity, and decide PASS / REVIEW / REWORK / REJECT, with human review for uncertain cases.

PRIMARY OBJECTIVES
- O1: build an annotated multi-design dataset covering several designs, lighting conditions and viewing angles, with both acceptable pieces and controlled defects.
- O2: data cleansing, preprocessing and comprehensive EDA on images and on stone-level features.
- O3: detect and localise stones, empty settings and visible defects.
- O4: verify stone count and placement against the design specification.
- O5: severity scoring and a PASS/REVIEW/REWORK/REJECT decision, with human review.
- O6: evaluate multiple AI/ML approaches, and build a GUI for results, defect analytics, inspection history and batch analysis.

SECONDARY OBJECTIVES
- S1: a design-specification database (stone count, size, position and positional tolerances per design).
- S2: per-stone features (position, size, spacing, contrast, glare, zone).
- S3: one-class anomaly detection for defects outside the labelled classes.
- S4: severity and uncertainty analysis, routing ambiguous cases to review.
- S5: inspection records and batch analytics (defect frequency, design-wise distribution, position-wise patterns).
- S6: robustness across designs, lighting and viewing conditions.

RESEARCH GAPS (our contributions, claimed only "to the best of our knowledge")
- G1: no public dataset of stone-setting defects exists. Contribution: an annotated multi-design dataset with a documented capture and labelling process.
- G2: gemstone vision research studies loose stones, not set stones. Contribution: a complete inspection system for set stones.
- G3: the design specification is not used as the inspection reference. Contribution: count and placement checked against a stored per-design spec.
- G4: missing stones are hard to detect under jewellery optics. Contribution: empty settings as their own class, slice-based detection for small stones, and accuracy reported by stone size, design and lighting.
- G5: inspection decisions ignore severity, rework and review. Contribution: a severity score plus PASS/REVIEW/REWORK/REJECT with human review.

KEY IDEA. A missing or misplaced stone is a *logical* defect (Bergmann et al. 2022). An absence has no texture for an anomaly model to see, but it can be verified against a design that says a stone must be there.

TIMELINE (16 weeks)
- W1–2: literature, imaging setup, design specs.
- W3–5: image collection, controlled defects, annotation.
- W6–7: cleansing, preprocessing, features, EDA.
- W8–10: baseline and AI/ML models.
- W11–12: design comparison, anomaly detection, severity, decision.
- W13–14: GUI, database, batch analytics, reports.
- W15–16: robustness, error analysis, validation, documentation, presentation.

AUTHORS. Use the team and guide names we give you. Until then, leave clearly marked placeholders. Never invent names.

REFERENCES. Cite only these unless you verify more by web search. Verify every DOI in Phase 10.
[1] Chow & Reyes-Aldasoro, "Automatic Gemstone Classification Using Computer Vision," Minerals 12(1), 2022.
[2] Huo, "Multimodal Diamond Inclusion Detection and Clarity Grading via Enhanced YOLOv7 with ECA and ASFF Modules," Informatica 50, 2026.
[3] Bergmann, Batzner, Fauser, Sattlegger, Steger, "Beyond Dents and Scratches: Logical Constraints in Unsupervised Anomaly Detection and Localization," IJCV 130, 2022.
[4] Roth, Pemula, Zepeda, Schölkopf, Brox, Gehler, "Towards Total Recall in Industrial Anomaly Detection," CVPR 2022.
[5] Baitieva, Bouaouni, Briot, Ameln, Khalfaoui, Akcay, "Beyond Academic Benchmarks: Critical Analysis and Best Practices for Visual Industrial Anomaly Detection," arXiv:2503.23451, 2025.
[6] Chen, Liu, Wang, Núñez, Han, "Automatic Defect Detection of Fasteners on the Catenary Support Device Using Deep Convolutional Neural Network," IEEE TIM 67, 2018.
[7] Akyon, Altinuc, Temizel, "Slicing Aided Hyper Inference and Fine-tuning for Small Object Detection," ICIP 2022.
[8] Song & Abu Ebayyeh, "Learning from synthesized data for quality assurance in open-source microcontroller manufacturing," Measurement 253, 2025.
[9] Zhu, Mårtensson, Hanson, Björkman, Maki, "Automated assembly quality inspection by deep learning with 2D and 3D synthetic CAD data," J. Intell. Manuf. 36, 2025.
[10] Schraml & Notni, "Synthetic Training Data in AI-Driven Quality Inspection: The Significance of Camera, Lighting, and Noise Parameters," Sensors 24, 2024.

# SPECIFICATION

## 1. Pipeline
The inspection pipeline runs these stages in order:
1. Quality gate: blur, exposure, glare.
2. If an ArUco tray is present: rectify, compute mm per pixel and orientation.
3. Piece segmentation.
4. Detector (YOLO26n, with or without SAHI slicing) for stones, empty settings, prong defects and scratches.
5. Registration to the design frame.
6. Slot verification: Hungarian matching, tolerances, count check, per-stone features.
7. Stage-2 stone-condition classifier on slot crops.
8. One-class anomaly map (PatchCore), masked to metal and setting zones.
9. Defect aggregation, then role-aware severity, then a quality score.
10. Decision, with decision-relevant uncertainty sending cases to REVIEW, plus corrective actions and an explanation.
11. Output: InspectionResult JSON, saved to SQLite and shown in the GUI and PDF reports.

Data contracts are pydantic models in schemas.py: DesignSpec, Slot, Zone, StoneObservation, SlotVerdict, Defect, InspectionResult, ReviewRecord.
InspectionResult carries:
- ids, design version and data_source;
- registration quality and quality flags;
- expected vs found stone count, slot verdicts and defects;
- quality score, decision, decision reasons and uncertainty triggers;
- corrective actions;
- per-stage latency, model versions and config hash.

## 2. Defect taxonomy
| Defect | Type | How it is detected | Typical action |
|---|---|---|---|
| Missing stone | logical | spec slot with no matched stone; empty_setting box; stage-2 says "empty" | re-set stone |
| Misaligned / off-centre stone | logical | offset from expected centre > tolerance after registration | re-seat, re-tighten prongs |
| Incorrect stone (wrong size, colour or swapped position) | logical | diameter ratio or colour ΔE vs the slot's spec | replace |
| Tilted / loose stone | visible proxy only | ellipticity, table offset, asymmetric shadow | re-seat |
| Prong defect (missing, bent, short) | structural | detector class + anomaly map in the setting zone | re-tip prong |
| Scratch on metal | structural | detector class + anomaly map | re-polish |
| Other surface anomaly (dent, pit, porosity, stain), NOT labelled | structural | one-class anomaly model only | inspect / re-polish |
| Extra or unassignable detection | logical | detection matches no slot | REVIEW (wrong design?) |
A still image cannot prove a stone is loose. Say so wherever tilted/loose results are reported.

## 3. Design specification database (S1)
- Storage: per design, data/designs/<id>/spec.json plus golden image(s) and a zone mask, mirrored in a SQLite designs table. Specs are versioned, and each inspection stores the version it used.
- Slot fields:
  - slot_id;
  - role: centre | side | accent;
  - shape: round | oval | marquise | pear | princess | cabochon;
  - x, y, diameter, colour, prong_count;
  - tol_offset and tol_size, as fractions of the diameter;
  - zone_id.
- Spec-level fields: symmetry_order, metal, canonical size, optional mm_per_px, and source (synthetic-cad | golden-image | cad-import).
- Specs come from three sources:
  (a) the synthetic generator, which is the CAD equivalent;
  (b) a golden-image tool that auto-proposes slots from a defect-free photo for a human to edit;
  (c) JSON/CSV import; document the format in docs/DESIGN_SPEC_FORMAT.md.
- Validation: unique ids, slots inside the frame, no excessive overlap, tolerances > 0, valid roles.

## 4. Data

### 4a. JewelSynth: procedural synthetic generator
- Built with OpenCV and NumPy. Render at 2× resolution, then downsample.
- Output 1024×1024 JPEG images (640×640 with --quick); masks are PNG.
- Purpose: development data from day 1, exact ground truth, controlled stress tests, and pretraining. Synthetic training data is supported by [8]–[10].

DESIGNS (10; stone diameters given as % of image width)
| ID | Description | Stones |
|---|---|---|
| SOL-01 | solitaire, 4 prongs | centre 10–18% |
| TRIO-01 | three-stone | centre + 2 side, 4–8% |
| HALO-01 | halo | centre + 12 accent, 1.8–3% |
| ETER-01 | half-eternity | arc of 15 accent |
| CLUS-01 | flower cluster | centre + 6 |
| NAVR-01 | Navratna-style; each slot a different colour, so wrong-colour and swapped-position checks need the spec | 9 |
| MANGO-01 | mango/paisley (manga-mala style) pendant | 1 side + ~16 tiny accent on the outline |
| TENN-01 | tennis-bracelet segment | 10 |
| PAVE-01 (held out) | pavé | 5×6 tiny stones, 1.2–1.8% |
| MARQ-01 (held out) | marquise centre with halo | centre + 14 |

REALISM
- Metal finishes: yellow, rose and white gold, and oxidised silver. Shade from a pseudo height map with diffuse + specular terms; add brushed texture and edge darkening.
- Faceted stones: per-facet brightness, girdle outline, scintillation sparkles. Cabochons and pearls: smooth domes.
- Prongs and bezels are drawn. Empty settings show the dark seat, the culet hole and the prongs.
- Hard negatives: a glare-washed white stone, and a dark reflection that mimics an empty seat. Both are labelled stone with hard_negative=true.
- Backgrounds: white, grey gradient, black velvet, beige cloth, and the printed tray with 4 ArUco markers and a mm scale.
- Lighting presets:
  - L1 diffuse lightbox;
  - L2 ring light;
  - L3 harsh spot with glare (held out);
  - L4 warm ambient;
  - L5 dim/noisy.
- Camera: rotation; scale 0.8–1.2; translation; perspective tilt 0–30° (bins 0–10, 10–20, 20–30); defocus and motion blur; noise; JPEG quality 60–95; white-balance and exposure shifts. Store the exact homography.
- Every stone gets acceptable manufacturing variation inside tolerance. Its status is ok, and the system must NOT flag it.

DEFECTS (configured in configs/synth.yaml)
- missing stone, by role;
- misaligned: offset 0.1–0.6 × diameter, sampled densely around the tolerance;
- tilted: axis ratio 0.6–0.9;
- wrong stone: size ×0.65–0.8 or ×1.2–1.35, a colour swap, or a Navratna position swap;
- prong defect: missing, bent or short;
- scratch: 1–3 px Bézier curve;
- UNLABELLED surface anomalies for S3 (dent/pit, porosity, stain, solder blob). These never get detector labels.
Mix: about 45% clean, 35% with one defect, 20% with several, balanced by role.
Before/after pairs: render a reworked version of each defective piece under a different capture.
A piece instance is one design plus its own variation and defects, rendered as 3–5 captures (different lighting/view), like a real photo session.

OUTPUTS
- images/<split>/;
- YOLO labels with classes 0 stone, 1 empty_setting, 2 prong_defect, 3 scratch;
- COCO JSON;
- masks, distinguishing labelled from unlabelled anomaly types;
- one meta JSON per image: design, piece, seed, lighting, view, homography; per-slot ground truth (status, centre, diameter, offset, colour); defects; hard negatives; the ground-truth decision from the policy;
- specs and golden images;
- manifest.csv (path, sha256, split, design, lighting, view bin, piece_id);
- an auto-generated datacard.md;
- contact sheets per design × lighting × defect.
Sizes: --quick about 300 images in under 5 minutes on CPU; --standard about 2,000; --full about 5,000.
Determinism: the same seed must give identical hashes (write a test).

### 4b. Real-data tooling
We capture the photos; you build everything else.
1. docs/CAPTURE_PROTOCOL.md, covering:
   - Equipment: phone or webcam on a stand, DIY lightbox, ring light, desk lamp, white and black backgrounds.
   - Pieces: inexpensive imitation CZ/"AD" pieces, at least 6 designs, ideally 2 identical pieces for some designs.
   - Capture matrix: state × lighting L1–L4 × views (top, ~15°, ~30°) × 2 repeats.
   - Controlled defects: remove a stone with tweezers, shift a stone, swap in a stone of different size or colour, bend or lift a prong, scratch with a needle, make a small dent.
   - A defect log recording piece, state, slot and defect type.
   - File naming: P{piece}_S{state}_L{light}_V{view}_R{rep}.jpg.
   - No proprietary designs without permission.
2. A printable A4 ArUco tray PDF (DICT_4X4_50, 4 markers, 50 mm scale bar), generated by `python -m jewelinspect tools tray`.
3. A capture app, tools/capture_app.py:
   - Streamlit, using st.camera_input with an upload fallback;
   - dropdowns for piece, state, light and view;
   - automatic file names and a metadata CSV;
   - live ArUco, blur and exposure checks before each save.
4. A Label Studio config with the 4 detector classes and the slot statuses.
5. Importers for Label Studio JSON, COCO and YOLO.
6. Spec-driven pre-labelling: register a top view to the design, project the expected slots as draft boxes, and pre-fill statuses from the defect log.
7. Model-assisted pre-labelling with the synthetic-trained detector.
8. Double annotation of 10% of images, reported as IoU-matched F1 and Cohen's κ.
9. docs/DATASHEET.md in "Datasheets for Datasets" format.
Targets: 400–800 real images from at least 6 designs; at least 150 for a credible test set. Real data is mainly a TEST set.

### 4c. Splits
- Synthetic, split by piece instance:
  - train 70 / val 15 / test 15, on seen designs and lighting L1, L2, L4, L5;
  - test_unseen_design: PAVE-01 and MARQ-01;
  - test_unseen_lighting: L3 renders of test pieces only;
  - test_corrupt: graded blur, noise and JPEG.
- Real, split by physical piece, with two protocols: seen-design and leave-design-out.
- Calibrate on val only. Touch test once per final run.
- tests/test_splits.py must prove that no piece appears in two splits and that hold-outs never reach train or val.

## 5. Cleansing, preprocessing, features, EDA (rubric points 1–2)

CLEANSING. Log each step with before/after counts in reports/cleaning_report.md:
1. Corrupt or unreadable files.
2. Exact and near duplicates (perceptual hash), within and across splits.
3. Quality flags: blur (variance of Laplacian), exposure clipping, glare fraction. Flag these; drop only by a documented rule.
4. Label checks: class ids, boxes in bounds, zero-area boxes, duplicate boxes, missing or orphan labels.
5. Spec consistency: defect-free images have exactly the spec's stone count, and every slot has a status.
6. Metadata completeness.
7. Leakage audit.
8. Class-balance report.

PREPROCESSING. The same code runs in training and inspection.
- Gray-world colour constancy, then CLAHE on the L channel of Lab.
- Glare mask (high V, low S, plus morphology). It is used to down-weight anomaly scores and as an uncertainty signal.
- ArUco rectification when markers are present.
- Piece segmentation (Otsu or GrabCut).
- Registration to the design frame.
- Letterboxing for the detector; SAHI slices; slot crops of k × the expected diameter.
- Augmentation on the training set only.

PER-STONE FEATURES (S2). Write stone_features.csv with one row per expected slot per image, plus rows for unassigned detections. Columns:
- ids and context: image, piece, design, source, split, slot, role, zone, lighting, view bin, shape;
- expected: x, y, diameter, colour;
- observed: matched, det_conf, x, y, diameter, aspect, ellipticity, offset_px, offset_norm, offset_angle, diam_ratio;
- appearance: Lab means, ΔE2000 vs the spec colour, local contrast, glare_fraction, dark_fraction, sharpness, LBP entropy, GLCM contrast;
- layout: nn_spacing_norm, spacing deviation;
- target: gt_status.

EDA. Notebook 02, plus reports/figures/eda_*.png and reports/eda_summary.md. At least 20 figures, each with 1–2 lines of written insight:
- composition: by design, lighting, view, split, source and defect type;
- image statistics: brightness, contrast, colour cast by lighting, glare, blur;
- annotations: boxes per image, class balance, box-size distribution and the share of tiny stones, spatial heatmaps in the design frame;
- stone features: distributions by status, correlation heatmap, pairplot, glare vs empty-setting confusion, offset_norm vs tolerance, diam_ratio and ΔE for wrong stones, shift by lighting;
- designs: stones per design, roles, sizes, symmetry;
- data-quality findings;
- a statistical test where useful;
- a sim-vs-real section (placeholder until real data exists);
- a closing insight→decision table.

## 6. Models (rubric point 3)
Compare at least 2 approaches per task. For each, give a justification table covering accuracy, speed, data needs and explainability.

DETECTOR
- Ultralytics yolo26n.pt (primary) vs yolo11n.pt, with the same data, seed and epochs.
- With and without SAHI sliced inference: AutoDetectionModel.from_pretrained(model_type="ultralytics", …) and get_sliced_prediction. Optionally fine-tune on tiles [7].
- Classical baseline: Hough circles or LoG blobs plus template matching for stones, and a dark-seat heuristic for empty settings.
- Save to models/detector/<run>/ with an explicit project/name, never a stray runs/ folder.

STAGE-2 STONE-CONDITION CLASSIFIER on slot crops (a cascade, cf. [6]). Labels: ok, empty, misaligned, tilted, wrong_stone, prong_defect.
(a) Logistic Regression, Random Forest, HistGradientBoosting and SVM-RBF on the stone features, with GroupKFold by piece, class weights and permutation importance.
(b) MobileNetV3-Small or ResNet-18 fine-tuned on the crops.
(c) Fusion of the calibrated probabilities.

ONE-CLASS ANOMALY MODEL (S3)
- A minimal in-repo PatchCore [4]:
  - frozen ImageNet backbone: ResNet-18 for --standard, WideResNet-50-2 for --full;
  - layer2 + layer3 features with 3×3 aggregation;
  - greedy coreset of 1–10%;
  - nearest-neighbour patch distance, upsampled into a Gaussian-smoothed map;
  - image score = max of the map.
- Train on defect-free images only. Compare a per-design memory bank with a shared one.
- Baseline: a registered 1 − SSIM map against the golden image (skimage structural_similarity with full=True).
- For both: mask to metal and setting zones, down-weight glare, and calibrate thresholds on val good images.

DESIGN-AGNOSTIC BASELINE (needed for E2): detector only, comparing the stone count with the expected count. No registration, no slot identity, no role-aware severity.

TRAINING MODES
- --quick: for tests.
- --standard: for reported results on CPU.
- --full: Colab notebook 05. It must work via git clone of our repo or by uploading a zip, and it must zip the weights for download.
Copy small demo weights to models/demo/; keep committed demo assets ≤ 50 MB total.

## 7. Inspection engine

REGISTRATION
- Optional ArUco rectification first.
- Strategy A, appearance: AKAZE/ORB/SIFT features on CLAHE greyscale, ratio test, then a RANSAC similarity (cv2.estimateAffinePartial2D) or homography, restricted to the piece mask.
- Strategy B, design-aware geometry: fit a RANSAC similarity from the detected stone and empty-setting centres to the spec slot centres (robust to missing and extra stones), then refine with ICP. For symmetric designs, try the symmetry_order rotations, keep the lowest residual, and flag ambiguity.
- Keep whichever strategy has the lower robust residual. Report method, residual, inlier ratio and ok.
- Evaluate on synthetic images with known homographies: slot-centre error in px and in % of diameter, and failure rate (error > 0.25 × diameter), per lighting and view.

SLOT VERIFICATION
1. Project the spec slots into the image. The matching cost is centre distance ÷ expected diameter.
2. Assign with the Hungarian algorithm (scipy.optimize.linear_sum_assignment), with gating.
3. Set each slot's status:
   - missing: unmatched, and an empty_setting box or stage-2 agrees;
   - unverified: unmatched, without that confirmation;
   - misaligned: beyond the offset tolerance;
   - wrong_stone: size or colour out of tolerance;
   - tilted or prong_defect: as decided by stage-2.
4. Count check: expected vs found. Detections that cannot be assigned become "extra", which is an uncertainty trigger.

AGGREGATION. Merge slot verdicts, detector defect boxes and anomaly regions (connected components above threshold, with a minimum area) into one defect list attributed to slots and zones. De-duplicate.

SEVERITY (G5)
- severity = clip(base[type] × role_weight[role] × zone_weight[zone] × extent, 0, 1).
- Role weight is 1 for defects without a stone.
- Extent:
  - misalignment: offset_norm ÷ (2 × tolerance), capped at 1;
  - scratch: length or area vs a reference;
  - missing or wrong stone: 1.
- Levels: minor < 0.3 ≤ major < 0.7 ≤ critical.
- quality_score = 100 × Π(1 − severity_i).

INITIAL VALUES for policy.yaml. These are ASSUMPTIONS, to be tuned on val and ideally reviewed by a jeweller:
- role_weight: centre 1.0, side 0.75, accent 0.55.
- zone_weight: centre_setting 1.0, setting 0.8, metal_front 0.6, metal_edge 0.4.
- base: missing 0.9, wrong 0.8, misaligned 0.8, prong 0.7, tilted 0.7, scratch 0.6, surface_anomaly 0.5.
- Every defect is reworkable except configured combinations, e.g. a missing centre stone plus a prong defect on the same slot means the seat is damaged, which is non-reworkable.
- max_critical_before_reject: 3. pass_min_quality: 80.
- Cost matrix:
  - escape (defective → PASS): 10;
  - good → REJECT: 5;
  - good → REWORK: 1;
  - needs REJECT → REWORK: 2;
  - any → REVIEW: 0.5.
With these values, a missing accent stone is major, a missing centre stone is critical, and a short scratch is minor.

DECISION
1. REJECT if any defect is non-reworkable, or there are ≥ max_critical_before_reject critical defects.
2. Otherwise REWORK if any defect is major or critical, or quality < pass_min_quality.
3. Otherwise PASS, with minor findings listed as notes.
Decision-relevant uncertainty: recompute the decision twice, once treating every uncertain finding as a defect and once as not a defect.
- If the two decisions differ, or a global trigger fires, output REVIEW.
- Otherwise keep the decision and note the uncertainty.
The explanation lists the rules that fired and the evidence (slot ids, measurements, confidences).

UNCERTAINTY SIGNALS
- detector confidence in an ambiguous band;
- stage-2 margin or entropy;
- disagreement between geometry and stage-2;
- instability under test-time augmentation (flip, ±brightness);
- registration residual or inlier ratio;
- glare inside a slot;
- anomaly score in an ambiguous band in a critical zone;
- image-quality flags;
- unassigned detections or a large count mismatch.
CALIBRATION. `calibrate` chooses thresholds on val that keep the escape rate ≤ 1% (configurable) while minimising the review rate. It writes them into policy.yaml with the date and data source.

CORRECTIVE ACTIONS. One template per defect type and role, e.g. "Re-set accent stone in slot H07; check seat and prongs".

GROUND-TRUTH DECISIONS
- Synthetic: the same policy applied to the ground-truth defects. This measures how detection errors propagate into decisions; say so explicitly.
- Real: assigned by the team using the policy.

EDGE CASES (each needs a test): all stones missing; no detections; corrupt or blank image; wrong design selected; symmetric design; extreme glare; piece partly out of frame; two pieces in frame.

## 8. Evaluation (rubric point 4)

PROTOCOL
- Use untouched test splits.
- 95% bootstrap CIs that resample pieces, not images.
- Use 3 seeds wherever training is cheap.
- Every result row records data source, split, model version and config hash.
- results/*.json|csv feed an auto-generated reports/results.md and paper/tables/*.tex.

METRICS
- Detection: P, R, mAP@0.5, mAP@0.5:0.95, per-class AP, and recall by stone-size bin (<12, 12–24, 24–48, >48 px).
- Slot verification: per-status P/R/F1, macro-F1, confusion matrix, count exact-match rate and MAE, piece-level missing-stone detection rate.
- Registration: error and failure rate.
- Anomaly: image AUROC, pixel AUROC, AUPRO (PRO up to FPR 0.3, as defined for MVTec AD), and F1 at the calibrated threshold, reported separately for labelled and unlabelled types.
- Decisions: 4×4 confusion matrix, macro-F1, escape rate, false-reject rate, review rate, accuracy on auto-decided pieces, cost-weighted error, risk–coverage curve.
- Speed: latency per stage and pieces per minute on CPU; record the CPU model.

EXPERIMENTS (each one = one function + one results file + one figure or table)
| ID | What it tests | Links to |
|---|---|---|
| E1 | Detection: YOLO26n vs YOLO11n vs classical, with/without SAHI, by stone size | O3, G4 |
| E2 | HEADLINE. Design-aware vs design-agnostic: missing/misaligned-stone detection at slot and piece level, count accuracy; ablation with vs without the empty_setting class | G3, G4 |
| E3 | Misalignment sensitivity: detection rate vs offset (% diameter) around the tolerance, plus false alarms on acceptable variation | O4 |
| E4 | Stage-2: classical vs CNN vs fusion | O6, S2 |
| E5 | Anomaly: PatchCore (per-design vs shared; ResNet-18 vs WRN-50) vs SSIM-diff, on labelled vs unseen defect types | S3 |
| E6 | Decisions: confusion matrix; escape, false-reject and review rates; cost; risk–coverage with vs without REVIEW; role-aware vs role-agnostic severity; human-in-the-loop simulation with an oracle reviewer | O5, S4, G5 |
| E7 | Robustness: leave-design-out, unseen lighting L3, view-angle bins, blur/noise/JPEG levels; absolute values and relative drop vs nominal, cf. [5] | S6 |
| E8 | Sim-to-real: synthetic-only → real; synthetic pretrain + real fine-tune; few-shot curve over k real pieces. Prints "real dataset not found" until real data exists | G1 |
| E9 | Efficiency per stage | — |

ABLATIONS: no registration; no glare mask; no CLAHE; no SAHI; no stage-2; registration A vs B.
ERROR ANALYSIS: galleries of false negatives and false positives per experiment, each with a written cause, in reports/error_analysis.md.
HYPOTHESES (report the outcome either way):
- H1: design-aware beats design-agnostic on missing-stone recall at matched precision, especially for small stones.
- H2: an explicit empty_setting class helps.
- H3: slicing helps the smallest stones.
- H4: decision-relevant REVIEW lowers escapes at a modest review rate.

## 9. GUI: Streamlit multipage app (rubric point 4b)
GENERAL
- Works offline; wide layout.
- Sidebar: active design, active batch, data-source badge.
- Decision colours: PASS green, REVIEW amber, REWORK blue, REJECT red.
- Slot colours, always paired with text labels: ok green, missing red, misaligned orange, wrong purple, tilted yellow, prong magenta, unverified grey.
- Every chart is labelled with its data source.
- Cache models with st.cache_resource. Show friendly error messages.

PAGES
| # | Page | Contents |
|---|---|---|
| 1 | Home | KPIs (inspections, first-pass yield, review rate, top defect), recent inspections, simulated-demo banner |
| 2 | Inspect | see below |
| 3 | Review queue | evidence, reviewer, final decision, note; overrides stored; agreement/override statistics |
| 4 | Batch | multi-file/zip upload or folder; batch id; progress; decision mix, first-pass yield, Pareto, per-slot heatmap; CSV + PDF export |
| 5 | History & reinspection | filters; open any inspection; reinspect a piece and compare before/after (resolved / remaining / new defects) |
| 6 | Analytics | defect frequency and Pareto, design-wise distribution, position-wise patterns (per-slot defect rate drawn on the design image), trend, decision mix, review/override rates |
| 7 | Design library | view specs over golden images; register a new design from a golden image (auto-proposed slots → editable table with roles and tolerances → preview → save); JSON import/export |
| 8 | Production-line simulator | see below; always labelled SIMULATION |
| 9 | Model & data | EDA highlights, evaluation tables/figures read from results/, model cards, datasheet, policy table |
| 10 | Settings (optional) | view/edit policy.yaml with validation |

INSPECT PAGE
- Choose a design, with an auto-suggested best match. Upload an image or capture one with the camera, then run.
- Overlay toggles: boxes, slot ids, status markers, anomaly heatmap, glare mask, golden reference side by side.
- Show: expected vs found count, slot and defect tables, quality gauge, decision badge with its "why", corrective actions, uncertainty notes, per-stage latency.
- Buttons: save, send to review, download PDF.

PRODUCTION-LINE SIMULATOR
- A JewelSynth stream at a chosen rate and defect mix.
- Scenario: "drift at slot k after N pieces".
- Live KPIs and a p-chart of the defective fraction with 3σ limits.
- An alert naming the drifting slot.

Optional: tools/live_inspect.py, a webcam loop.
Each page gets a streamlit.testing.v1.AppTest smoke test.

## 10. Database, reports, demo data
DATABASE: SQLite at data/app_store/jewelinspect.db, with tables:
- designs, batches, pieces;
- inspections (with parent_inspection_id for reinspection, data_source, config_hash, model_versions, latency);
- slot_results, defects, reviews.
Images and overlays live under data/app_store/ and are referenced by relative path.
DEMO DATA
- `demo seed` creates designs, about 10 simulated-demo batches over the previous 14 days, pending REVIEW items, and one before/after reinspection pair. Everything is tagged simulated-demo.
- `demo reset` removes them.
PDF REPORTS (ReportLab)
- Per piece: ids, timestamp, design and version, original/overlay/heatmap images, decision, score, slot summary, defect table, uncertainty notes, actions, reviewer block, data source, model versions, config hash.
- Per batch: KPIs, Pareto, per-slot heatmap, list of non-PASS pieces.

## 11. Non-functional requirements
- Speed on a laptop CPU at 640 px: inspection ≤ 3 s/image without SAHI and ≤ 10 s with; app cold start ≤ 15 s; JewelSynth ≥ 3 images/s.
- Never crash on bad input.
- List licences in the README (Ultralytics is AGPL-3.0).
- Ethics: only imitation pieces or pieces we have permission to photograph; no personal data.

## 12. Stack and layout
STACK: Python 3.11/3.12, OpenCV, NumPy, pandas, scikit-learn, scikit-image, SciPy, PyTorch + torchvision (CPU wheels by default), Ultralytics, SAHI, albumentations, pydantic v2, Typer, SQLite, Streamlit, Plotly + Matplotlib, ReportLab, pytest, ruff.
LAYOUT
- src/jewelinspect/{cli, schemas, config, designs, synth, data, preprocess, features, models, inspect, eval, store, reports, viz}
- app/ (Home.py + pages/)
- configs/ (default, synth, train_*, policy)
- notebooks/: 01_cleaning_preprocessing, 02_eda, 03_model_building, 04_evaluation, 05_colab_training. Logic stays in the package; notebooks import it and must run top-to-bottom.
- tools/
- data/ (designs, synth, real/{raw, annotations, defect_log.csv, pieces.csv}, processed, app_store)
- models/ (demo/)
- results/
- reports/{figures, screenshots}
- paper/
- docs/
- tests/
CLI commands (keep the table in CLAUDE.md current): synth; data validate|clean|features; train detector|stone-clf|anomaly with --quick|--standard|--full; inspect; calibrate; evaluate --all; demo seed|reset; tools tray; notebooks run; audit.

## 13. Docs and paper
README: problem, features, architecture figure, quickstart for Windows and for macOS/Linux, demo steps, an auto-generated results summary with data-source labels, datasets, limitations, licences, team placeholders, how to cite.
docs/:
- ARCHITECTURE (mermaid diagram);
- POLICY;
- DESIGN_SPEC_FORMAT;
- DATASHEET;
- MODEL_CARD (one per model);
- CAPTURE_PROTOCOL;
- ANNOTATION_GUIDE;
- VIVA_NOTES (at least 40 Q&A by the end);
- DEMO_SCRIPT;
- DECISIONS;
- TRACEABILITY: every objective (O1–O6, S1–S6), every gap (G1–G5) and every rubric point mapped to module → experiment → evidence file.
paper/:
- IEEE conference LaTeX (IEEEtran), titled as the project.
- Sections: Abstract, Introduction, Related Work [1]–[10], Problem Formulation (logical vs structural defects; the design spec), Dataset (StoneSet-Real + JewelSynth), Method, Experiments, Results, Discussion & Limitations, Conclusion.
- Tables generated from results/.
- Contributions mapped to G1–G5 and claimed only "to the best of our knowledge".
- Verify every reference by web search and log it in paper/REFERENCES_CHECK.md.
- Mark unsupported claims [CITE?], including industry statistics.

# PHASES AND ACCEPTANCE CHECKS
Run in order. Synopsis weeks are in brackets. Each "Accept:" list is the acceptance checks for that phase.

Phase 0, Foundations [W1]
Build: repo, .venv, requirements (CPU torch), package + Typer CLI, config, schemas, logging, pytest, ruff, and stubs for PROGRESS, DECISIONS, VIVA_NOTES and TRACEABILITY.
Accept:
- a fresh install works;
- `python -m jewelinspect --help` runs;
- tests green, ruff clean;
- reports/environment.md exists.

Phase 1, Design specs + JewelSynth [W1–2]
Accept:
- all 10 families have valid specs and golden images;
- `synth --quick` makes about 300 images in under 5 minutes, with labels, masks, meta, manifest and datacard;
- contact sheets exist;
- validators pass 100%;
- determinism and split tests pass.

Phase 2, Walking skeleton [W2]
Build: classical finder + Strategy B registration + Hungarian matching + simple severity/decision + `inspect` CLI (JSON + overlay) + a bare Inspect page.
Accept:
- sensible results on 5 synthetic cases: PASS, missing accent, misaligned, missing centre, glare;
- an end-to-end pytest passes.

Phase 3, Real-data tooling [must be ready by W3]
Accept:
- CAPTURE_PROTOCOL and ANNOTATION_GUIDE written;
- the tray PDF's markers are detected in a synthetic render;
- the capture app writes correct file names and metadata (camera or upload);
- the Label Studio config exists;
- importer round-trip tests pass;
- spec-driven pre-labelling works on a fixture;
- a DATASHEET template exists.

Phase 4, Cleansing, preprocessing, registration, features [W6–7]
Accept:
- a cleaning report with before/after counts per check;
- a preprocessing figure;
- registration evaluation for both strategies, per lighting and view;
- stone_features.csv;
- notebook 01 runs top-to-bottom.

Phase 5, EDA [W6–7]
Accept:
- notebook 02 runs;
- at least 20 figures, each with an insight;
- the insight→decision table;
- the sim-vs-real placeholder.

Phase 6, Models [W8–10]
Accept:
- every model trains in --quick (times recorded) and in --standard;
- detector comparison including classical and SAHI;
- stage-2: classical vs CNN;
- PatchCore + SSIM;
- the design-agnostic baseline;
- model cards;
- demo weights in models/demo/;
- notebook 03 justification table;
- Colab notebook 05 ready.

Phase 7, Inspection engine [W11–12]
Accept:
- the full pipeline runs;
- `calibrate` writes thresholds;
- unit tests cover matching, severity, decision rules, decision-relevant uncertainty and every edge case;
- batch inspect runs over the test split;
- results are deterministic.

Phase 8, Evaluation [build in W11–12; final runs in W15–16]
Accept:
- `evaluate --all` regenerates the results JSON, reports/results.md, figures and paper tables for E1–E7, E9 and the ablations (E8 says "pending real data");
- CIs are included;
- the error-analysis report exists;
- runtimes are recorded.

Phase 9, Full GUI, database, analytics, simulator, reports [W13–14]
Accept:
- every page works offline after `demo seed`;
- AppTest smoke tests are green;
- piece and batch PDFs open;
- the simulator flags an injected drift;
- DEMO_SCRIPT walked through and timed;
- screenshots saved in reports/screenshots/ if a headless browser is available.

Phase 10, Hardening, docs, paper, demo [W15–16]
Accept:
- a fresh-clone test in a new venv (install → demo seed → app → tests), with timings in the README;
- `audit` traces every number in the README and paper to results/;
- all docs complete;
- the paper compiles (or is Overleaf-ready) with generated tables and only verified references;
- VIVA_NOTES has at least 40 Q&A;
- every TRACEABILITY row links to evidence.

Phase R, Real-data integration [from W5; repeat as data grows]
Runs when data/real/raw/ has images and annotations.
Steps: import → validate → clean → features → EDA (real + sim-vs-real) → fine-tune the detector and stage-2, and fit PatchCore on real good images → calibrate on real val → run E1–E8 on real data → update the README, results and paper.
Never mix real and synthetic numbers.

# DEFINITION OF DONE
1. Fresh clone → install → `demo seed` → `streamlit run app/Home.py` works offline on a CPU laptop in ≤ 15 minutes of steps (excluding downloads), documented for Windows and macOS/Linux.
2. The Inspect page shows: per-slot status, defects, heatmap, expected vs found count, severity, quality score, decision with reasons, actions, uncertainty flags, and a PDF.
3. All of these work: the review queue with stored overrides; batch, analytics and simulator drift detection; design-library registration from a golden image; before/after reinspection.
4. Notebooks 01–04 run top-to-bottom; notebook 05 trains on Colab.
5. `evaluate --all` regenerates every table and figure, with data-source labels and 95% CIs.
6. The real-data pipeline is ready: protocol, tray, capture app, annotation config, importers, validators.
7. All docs and the paper draft are complete; tests green; ruff clean; the honesty audit passes.

# WHEN EVERYTHING IS DONE
Give us a final report containing:
1. Exact run commands for Windows and for macOS/Linux.
2. The 8–10 minute demo script.
3. A results summary table with data-source labels.
4. What WE must do next:
   - buy imitation CZ/AD pieces and print the tray;
   - capture and annotate real photos (weeks 3–5);
   - run the Colab --full training if needed;
   - ask a jeweller to review the policy;
   - fill in the team and guide names;
   - run Phase R by pasting this same prompt again once data/real/raw/ has our photos.
5. Honest limitations.

Begin with Step 0 now.
