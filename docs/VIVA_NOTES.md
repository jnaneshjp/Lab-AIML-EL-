# Viva notes — JewelInspect

How to use: each phase adds *what we built*, *why*, *alternatives we rejected*, and likely examiner
questions with short answers that point to evidence. Numbers are never typed here by hand; when an
answer needs a number, it names the `results/` file that holds it.

---

## Phase 0 — Foundations

**What.** A Python package `jewelinspect` (src layout) with a Typer CLI (`python -m jewelinspect`),
YAML configs, pydantic data contracts (`schemas.py`), a validated policy file, logging, pytest and ruff.

**Why.**
- *One package, many front-ends.* The CLI, notebooks and the Streamlit GUI all import the same code,
  so a number in the paper and a number in the GUI come from the same function.
- *pydantic contracts.* A design spec or an inspection result is validated whenever it crosses a
  module boundary, so mistakes fail loudly instead of silently corrupting metrics.
- *Policy as configuration.* Severity weights and decision thresholds are business choices, not
  code. They live in `configs/policy.yaml` so a jeweller can change them without a programmer.
- *Config hash.* Every result row stores a short SHA-256 of the configs that produced it.

**Alternatives.** argparse (more boilerplate) or Click (Typer is built on Click but uses type hints);
dataclasses (no validation); a JSON policy (YAML allows comments that document assumptions).

**Likely questions.**
1. *Q: Why is the policy in a YAML file and not in the code?*
   A: The weights (e.g. centre stone 1.0, accent 0.55) are assumptions about business cost, not
   facts. Keeping them in `configs/policy.yaml` means they can be reviewed by a jeweller, tuned on
   validation data by `calibrate`, and every inspection records the config hash it used.
2. *Q: How do you make results reproducible?*
   A: Fixed seeds (`config.set_seed`), YAML configs, pinned package versions in
   `requirements.txt`, SHA-256 file hashes in dataset manifests, and a config hash stored with
   every result.
3. *Q: Why pydantic?*
   A: It validates types and ranges (e.g. tolerance > 0, role ∈ {centre, side, accent}) at the
   point where data enters a module, and serialises results to JSON for the database and reports.

---

## Phase 1 — Design specifications and JewelSynth

**What.** Ten design families (8 seen, 2 held out) defined procedurally as slots + metal shapes;
a validated spec per design (`spec.json`, golden image, zone mask); and JewelSynth, a 2D procedural
renderer that produces photos of *piece instances* with controlled defects and exact ground truth
(YOLO labels, COCO, masks, per-image metadata including the exact homography).

**Why synthetic data first.** We need data from day 1, exact ground truth for every slot, and
controlled stress tests (tiny stones, glare, view angle). Papers [8]–[10] show synthetic training
data works for inspection when camera, lighting and noise are varied — which is why lighting presets,
tilt bins, blur, noise, white balance and JPEG quality are all randomised. Real photos (Phase R) stay
the test of truth.

**Key design choices.**
- *Piece instance → several captures.* Like a real photo session; all captures of a piece stay in
  one split, so the model is never tested on a piece it trained on (no leakage).
- *Acceptable variation.* Every stone is slightly off-centre/size inside tolerance and labelled `ok`,
  so the system learns not to flag normal manufacturing variation.
- *Hard negatives.* A glare-washed stone (looks white) and a dark reflection (looks like an empty
  seat) are labelled `stone`, to teach the hardest confusions from Gap 4.
- *Unlabelled anomalies* (dent, porosity, stain, solder blob) get masks but no boxes: they exist only
  to test the one-class anomaly model (S3).
- *Ground-truth decision* = the same policy applied to the injected defects, so decision errors measure
  how detection errors propagate.

**Likely questions.**
1. *Q: Isn't synthetic data "fake"? How can results on it mean anything?*
   A: It measures the method under exactly known conditions — we know every defect, so we can measure
   recall by stone size, lighting and view, which real data can't give us cheaply. We never present it
   as real-world performance; every result is labelled `synthetic`, and real data (Phase R) is the
   final test. Refs [8]–[10] use the same strategy.
2. *Q: How do you prevent leakage?*
   A: Splits are made per piece instance before rendering; all captures of a piece share a split.
   Held-out designs (PAVE-01, MARQ-01) and held-out lighting (L3) never reach train/val.
   `tests/test_splits.py` checks this on every piece the generator would create in quick and standard modes.
3. *Q: How do you know the labels are right?*
   A: The box for a stone is computed by pushing the same polygon that was drawn through the same
   homography that warped the image. `data validate` (3,887 checks on the quick set, see
   `reports/validation_quick.json`) and `tests/test_synth.py` (box centre vs true stone centre) check it.
4. *Q: Is the generator reproducible?*
   A: Yes — each image has its own seed list `[seed, design, piece, capture]`, so output does not depend
   on the order or the number of worker processes. A test regenerates a dataset with 2 workers and
   compares SHA-256 hashes of every image, label, mask and metadata file.
5. *Q: Why render at 2× and downsample?*
   A: Anti-aliasing. Tiny stones are only ~10 px wide at 640 px; drawing them at 2× and averaging
   gives realistic partial-pixel edges instead of jagged ones.
6. *Q: Why is symmetry_order part of the spec?*
   A: A halo with 12 identical accents looks the same after a 30° rotation, so slot identities are
   ambiguous. Registration tries those rotations and flags ambiguity instead of silently guessing.

---

## Phase 2 — Walking skeleton (classical finder → registration → slot verification → decision)

**What.** The whole pipeline runs end to end with no learned model: quality gate → piece segmentation →
classical stone/empty-seat finder → Strategy B registration → Hungarian slot matching → severity → decision
with decision-relevant uncertainty → InspectionResult JSON + overlay, via `python -m jewelinspect inspect`
and a bare Streamlit Inspect page.

**How the classical finder works.** A set stone is surrounded by a dark *girdle* ring between the bright
stone and the bright metal. A ring-shaped convolution kernel (positive inside and outside, negative on the
ring) lights up exactly there. Empty seats are dark discs with a black culet hole in the middle; the
"centre is nearly black" test separates them from dark coloured stones like ruby.

**How registration works (Strategy B).** We guess correspondences: two detections and two slots of
compatible size define a similarity transform; we count how many other slots land on detections (RANSAC).
Then trimmed ICP refines it on tight inliers only, so a misaligned stone cannot pull the frame towards
itself. Symmetric designs: all `symmetry_order` rotations are tried and ties are flagged as ambiguous.

**Likely questions.**
1. *Q: Why Hungarian matching instead of nearest neighbour?*
   A: Nearest neighbour can give two slots the same stone. Hungarian (`linear_sum_assignment`) finds the
   one-to-one assignment with minimum total cost (distance ÷ diameter), and the gate forbids absurd pairs.
2. *Q: How do you tell "missing" from "we just didn't see it"?*
   A: An unmatched slot is only **missing** if a second opinion confirms an empty seat (an empty_setting box,
   stage-2 classifier, or the dark-seat heuristic). Otherwise it is **unverified** — an uncertain finding —
   and if that doubt changes the decision, the piece goes to REVIEW.
3. *Q: Why divide the size ratio by the median of the other stones?*
   A: Every detector measures size with a small systematic bias. All stones in one photo share that bias,
   so dividing by the piece's own median cancels it — a wrong-size stone still stands out from its peers.
4. *Q: Why not fit a homography straight away?*
   A: With few stones a flexible model can explain away a defect: 3 points fit an affine map exactly, so a
   misaligned stone would look perfectly placed. We only use affine/homography when there are enough
   well-spread inliers.
5. *Q: What does the walking skeleton get right and wrong?*
   A: On HALO-01 the 5 required cases give PASS / REWORK (H05) / REWORK (C01 misaligned) / REWORK (C01
   missing, critical) / REVIEW (glare) — `results/phase2_cases/`. Known weak spots: false positives on brushed
   metal, tiny stones and harsh glare (L3) — the learned detector (Phase 6) targets exactly these.

---

## Phase 3 — Real-data tooling

**What.** Everything needed to build StoneSet-Real: capture protocol, printable ArUco tray, a capture app with
live checks and automatic naming, a Label Studio config, importers (Label Studio JSON, COCO, YOLO), spec-driven
and model-assisted pre-labelling, inter-annotator agreement, and a datasheet template.

**Likely questions.**
1. *Q: Why an ArUco tray?*
   A: Four markers with known size and position give millimetres per pixel (stone size in mm), orientation
   (which way is up — this resolves symmetric designs), and a homography that removes camera tilt.
2. *Q: How does spec-driven pre-labelling work?*
   A: We register a top-view photo to the design (same Strategy B as inspection), project each slot as a box
   with its slot id, and fill the status from the defect log the team wrote while creating defects. The
   annotator only corrects. This is the design-aware idea (Gap 3) applied to labelling.
3. *Q: How do you know your labels are reliable?*
   A: Two people label the same 10% of images; we report IoU-matched F1 for boxes and Cohen's κ for statuses
   (κ corrects for chance agreement). Those numbers go into the datasheet — whatever they turn out to be.
4. *Q: Why split real data by physical piece?*
   A: Photos of one piece under different lights are near-duplicates. If one is in training and another in
   testing, the test measures memory, not generalisation.
5. *Q: Why "imitation CZ/AD" pieces?*
   A: They are cheap enough to damage deliberately, have the same setting structure (prongs, seats, halos),
   and avoid any ethical or ownership issue with fine jewellery. The limitation (optics differ from diamonds)
   is stated in the datasheet.

---

## Phase 4 — Cleansing, preprocessing, registration, per-stone features

**What.** `data clean` runs eight checks (corrupt files, exact/near duplicates, quality flags, labels, spec
consistency, metadata, leakage, class balance) and writes `reports/cleaning_report.md` with before/after counts
and a fault-injection self-test. Preprocessing = gray-world → CLAHE on L → glare mask → ArUco → segmentation →
registration → letterbox / SAHI slices / slot crops (`reports/figures/preprocessing_pipeline.png`). Registration
keeps the best of Strategy A (AKAZE + multi-start ECC on silhouettes), Strategy B (RANSAC + ICP on stones) and
A→B (A refined by ICP), judged by *silhouette IoU + 0.25 × slot support*. `data features` writes one row per slot
per image with ~40 columns (`stone_features.csv`) using the same function the inspector calls.

**Why.**
- *Flag, do not drop.* Blurry or glary images are exactly what the inspector must handle at run time, so the
  cleaning step keeps them and records the flag; only unusable rows (corrupt, broken labels, leakage) are dropped.
- *Prove the checks work.* A check that never fires on clean synthetic data proves nothing, so `data clean`
  copies a few images, injects 8 known faults, and verifies that every one is caught (`results/cleaning_standard.json`).
- *Judge registration by the whole outline.* Detections can be wrong or missing; the metal outline is always
  there. The silhouette also breaks rotational symmetry (a halo's shank points one way).
- *Same feature code at train and test time.* Stage-2 sees exactly what it was trained on.

**Alternatives rejected.** Dropping near-duplicates (would delete legitimate captures of the same piece);
a single registration strategy (each fails differently — `results/registration_eval_standard_val.json`);
features from the *true* homography (would hide registration errors that exist at inspection time).

**A bug we found and fixed (good viva story).** The first registration evaluation showed very high failure
rates. The cause was not the algorithm: the generator rounded every float in the meta file to 4 decimals,
including the homography's perspective terms (~1e-4), which moved the "ground truth" by up to 16 px. We now
store H at full precision, the evaluator uses the renderer's exact slot projections, and both datasets were
regenerated (same seed → identical images). Then the remaining real failures were analysed: Strategy A's
feature matches between look-alike stones produced ±160° rotations, fixed with a rotation-plausibility check
and multi-start ECC.

**Likely examiner questions.**
1. *Q: What exactly is a "near duplicate" and why not delete them?*
   A: Two images whose 64-bit perceptual hashes differ in ≤ 4 bits. Most pairs are captures of the same piece
   (expected); pairs across split groups were checked by the leakage audit, and pairs of *different designs*
   show the hash is fooled by small pieces on plain backgrounds — so it only flags (`reports/cleaning_report.md`).
2. *Q: Why gray-world before CLAHE?*
   A: Gray-world removes the colour cast of the light (so ΔE colour checks are fair); CLAHE then boosts local
   contrast on the lightness channel only, so it never changes hue. Fig. `eda_07_colour_cast` shows the effect.
3. *Q: How is registration evaluated?*
   A: On synthetic images we know where every slot truly is. Error = distance between slot centres projected with
   the estimated and the true transform, ÷ stone diameter; failure = mean error > 0.25 × diameter; reported by
   lighting, view bin and design for A, B and auto (`results/registration_eval_standard_val.csv`).
4. *Q: What does "silhouette IoU" mean?*
   A: Warp the design's outline mask into the photo with the candidate transform and compute
   intersection ÷ union with the segmented piece. 1 = perfect overlap. It is independent of the detector.
5. *Q: Why exclude rows with bad registration from stage-2 training?*
   A: If the slot is projected onto the wrong place, the crop does not show the stone the label describes —
   that is label noise. We exclude them only from *training* and report how many (`results/train_stage2_*.json`).
6. *Q: Name three per-stone features and why they matter.*
   A: `offset_norm` (centre offset ÷ diameter: misalignment), `dark_fraction` (dark seat: empty setting),
   `lbp_entropy` (facet texture vs smooth seat or glare). All 22 model inputs are listed in `features/stone.py`.

---

## Phase 5 — Exploratory data analysis

**What.** `viz/eda.py` produces 23 figures (composition, image statistics, annotations, stone features, designs, data
quality), four statistical tests, a sim-vs-real placeholder and an insight→decision table; notebook 02 runs it.

**Why.** Every insight sentence is an f-string over measured numbers (`results/eda_standard.json`), so the text can
never drift from the data. The EDA directly shaped design decisions: tiny stones → SAHI and recall by size; lightness
dominating ΔE → the chromaticity colour check (D42); dark reflections looking like empty seats → the conflict rule
(D43) and REVIEW.

**Likely examiner questions.**
1. *Q: Name an EDA finding that changed the system.*
   A: Fig. `eda_19_shift_by_lighting` showed the ΔE of acceptable stones moving with lighting alone. That led us to
   find that the full-ΔE colour check flagged half of all good stones, and to switch to chromaticity (D42,
   `results/colour_tolerance_train.json`).
2. *Q: Why a Mann–Whitney test and not a t-test for dark fraction?*
   A: Dark fraction is bounded in [0, 1] and strongly skewed (most stones 0, empty seats 1), so a rank test without a
   normality assumption is appropriate; we also report its AUC as an effect size.
3. *Q: What does the χ² test on view bins tell you?*
   A: Whether the ground-truth decision mix depends on the camera tilt bin. If it did, a robustness drop by view could
   be caused by a different defect mix rather than by the view itself.
4. *Q: Why is there a "sim-vs-real" section with no numbers?*
   A: Real photos do not exist yet. The section states that and lists the comparisons the same code will run in
   Phase R. Writing numbers there would be fabrication.

---

## Phase 6 — Models

**What.** Detectors: YOLO26n and YOLO11n fine-tuned for 4 CPU epochs at 640 px (± SAHI at inference) vs the classical
ring-kernel finder. Stage-2: LR, RF, HistGradientBoosting, SVM-RBF on 22 stone features (GroupKFold by piece, class
weights, permutation importance), MobileNetV3-Small on slot crops, and their fusion. Anomaly: an in-repo PatchCore
(ResNet-18, per-design and shared banks) vs registered 1−SSIM. Design-agnostic baseline: detector only. Model cards in
`docs/MODEL_CARD_*.md`, demo weights in `models/demo/` (`demo export`), Colab notebook 05 for `--full`.

**Why these choices.** YOLO-n models are the smallest current detectors that still train on a laptop CPU; the
classical finder needs no data and is explainable; HistGradientBoosting handles mixed-scale tabular features and class
weights well; the CNN sees appearance cues (tilt, prong) that hand-made features miss; fusion combines both. PatchCore
needs only good images — essential for defects nobody labelled.

**Negative results we report.** The rare detector classes (prong defect, scratch) were not learned in 4 CPU epochs
(val AP50 0.0). The empty-class ablation drops the class at inference instead of retraining (D51).

**Likely examiner questions.**
1. *Q: Why GroupKFold by piece and not ordinary k-fold?*
   A: Captures of one piece are near-duplicates. If one capture is in the training fold and another in the test fold,
   the score measures memory of that piece, not generalisation (the same rule as our dataset splits).
2. *Q: Why is CV macro-F1 lower than val macro-F1?*
   A: The CV folds are smaller and contain fewer examples of the rare classes, and macro-F1 averages over the classes
   present in each fold. We report both and treat CV mean ± sd as the model-selection signal
   (`results/train_stage2_standard.json`).
3. *Q: What does permutation importance tell you, and why not use coefficients?*
   A: It measures how much val macro-F1 drops when one feature is shuffled. It works for any model and is not fooled
   by correlated features the way linear coefficients are (EDA found ρ ≈ 0.99 between offset_norm and offset_norm_tol).
4. *Q: What is temperature scaling?*
   A: Dividing the CNN's logits by one scalar T chosen on validation data to minimise the negative log-likelihood. It
   makes the probabilities calibrated without changing the predicted class, which matters before averaging them with
   another model's probabilities (fusion).
5. *Q: Explain PatchCore in three sentences.*
   A: A frozen ImageNet CNN turns every local patch of good images into a feature vector, and a greedy coreset keeps a
   small subset that covers them all (the memory bank). At test time each patch's distance to its nearest neighbour in
   the bank is its anomaly score, which is upsampled and smoothed into a map. The image score is the map's maximum.
6. *Q: Why mask the stones out of the anomaly map?*
   A: Stones sparkle differently in every photo, and a missing stone is a logical defect already handled by slot
   verification. The anomaly map's job is metal and settings (dents, porosity, stains, solder), where nobody labelled
   anything.
7. *Q: What exactly is the design-agnostic baseline?*
   A: Count the detector's confident stone boxes. If there are fewer than the design's count, or a prong/scratch box is
   present, say REWORK; otherwise PASS. It knows how many stones there should be, but not *where*, so it cannot see a
   misaligned or swapped stone or tell a centre stone from an accent.
