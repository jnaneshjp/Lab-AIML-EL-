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

---

## Phase 7 — Inspection engine

**What.** The full pipeline (quality → ArUco → segmentation → detector → registration → slot verification + stage-2 →
anomaly map → aggregation → severity → decision) with a cached front half so the back half can be re-run under another
policy (`Inspector.reinspect`); `calibrate` (grid search on val); `batch` runs over a split; tests for every edge case
(all stones missing, no detections, corrupt/blank image, wrong design, symmetric design, extreme glare, piece out of
frame, two pieces) and determinism.

**Likely examiner questions.**
1. *Q: What does `calibrate` optimise, and why on validation data?*
   A: It keeps the escape rate (defective → PASS) at or below 1% and, among the settings that achieve this, chooses the
   one with the lowest review rate. It uses val because test must stay untouched until the final evaluation; using
   test would tune the system to the very data that measures it (`results/calibration_val.json`).
2. *Q: Why is "unverified" different from "missing"?*
   A: Unverified means we did not see a stone but have no positive evidence of an empty seat (no empty_setting box, no
   dark culet, no stage-2 "empty"). It is an uncertain missing stone: it becomes REVIEW only if treating it as missing
   would change the decision.
3. *Q: How do you know the results are deterministic?*
   A: RANSAC uses a fixed seed, the CPU detector is deterministic, and `tests/test_engine.py::test_results_are_deterministic`
   inspects the same image twice and compares the full result JSON (apart from ids, timestamps and latency).
4. *Q: What happens if someone selects the wrong design?*
   A: The silhouette does not match and many detections fit no slot, so registration is flagged unreliable or the count
   mismatch trigger fires → REVIEW (tested with a halo photo inspected as a tennis bracelet).
5. *Q: Why do two pieces in the frame go to REVIEW instead of being inspected separately?*
   A: The segmentation finds two large components (`multiple_pieces` flag). Inspecting the wrong one would be worse than
   asking a human; the capture protocol asks for one piece per photo.

---

## Phase 8 — Evaluation

**What.** `evaluate --all` regenerates E1–E9 + ablations, `reports/results.md`, `reports/error_analysis.md`, figures,
`paper/tables/*.tex`, `paper/numbers.tex`, the model cards and the README results block, from batch runs stored in
`results/runs/`.

**Likely examiner questions.**
1. *Q: What is a bootstrap confidence interval and why resample pieces?*
   A: We redraw the test set many times with replacement and recompute the metric; the middle 95% of those values is the
   interval. Captures of one piece are correlated, so we redraw whole pieces — resampling single images would pretend
   we have more independent evidence than we do and give intervals that are too narrow.
2. *Q: Define escape rate and review rate.*
   A: Escape rate = share of truly defective pieces that were decided PASS. Review rate = share of all pieces sent to
   REVIEW. A good system keeps escapes low with a modest review rate (H4).
3. *Q: Your synthetic ground-truth decision comes from the same policy. Isn't that circular?*
   A: The policy is applied to the *injected* defects (what is really there) on one side and to the *detected* defects on
   the other. The comparison measures how detection errors propagate into decisions, not whether the policy itself is
   right; real ground truth will come from the team's decisions (Phase R).
4. *Q: What is AUPRO and why use it next to pixel AUROC?*
   A: The per-region overlap curve averages, over every ground-truth anomaly region, how much of that region is
   detected, as a function of the false-positive rate (integrated up to FPR 0.3). Pixel AUROC is dominated by large
   regions; AUPRO gives a small dent the same weight as a large stain.
5. *Q: How did you test "design-aware beats design-agnostic"?*
   A: E2 runs the full system and a detector-only baseline on the same test images and compares missing-stone recall and
   precision per image with bootstrap CIs; the outcome (H1) is written to `results/hypotheses.json` whichever way it goes.
6. *Q: Where do the error-analysis causes come from?*
   A: Explicit rules over stored measurements (registration error against the true transform, quality flags,
   per-slot ground truth) — not hand-written explanations (`eval/report.py::_causes`).

---

## Phase 9 — GUI, database, analytics, simulator, reports

**What.** A Streamlit app with 10 pages, an SQLite store (designs, batches, pieces, inspections, slot results, defects,
reviews, review requests), per-piece and per-batch PDFs, a production-line simulator with a p-chart and per-slot drift
alerts, `demo seed`/`demo reset`, and AppTest smoke tests for every page.

**Likely examiner questions.**
1. *Q: Is the demo data fake?*
   A: The pieces are synthetic renders inspected by the real pipeline; the timestamps, batch names and the simulated
   reviewer are made up for the demonstration and every such row is tagged `simulated-demo`, shown in a banner and
   removable with `demo reset`.
2. *Q: How does the simulator know which slot is drifting?*
   A: For every slot it compares the number of defects in the last pieces with that slot's baseline rate using a
   one-sided binomial test; the slot with the smallest p-value below 0.01 (and at least 3 recent defects) is named.
3. *Q: What is a p-chart?*
   A: A control chart of the defective fraction per subgroup of n pieces with limits p̄ ± 3·√(p̄(1−p̄)/n), where p̄ comes
   from a baseline period. A point above the upper limit signals that the process has changed.
4. *Q: How does reinspection work?*
   A: A new photo of the same piece is inspected with `parent_inspection_id` set; `store.db.compare` lists slot-level
   problems that were resolved, remain or are new.
5. *Q: Why must "Send to review" not change the decision?*
   A: The database must show what the system decided and, separately, what a human decided; overwriting would destroy
   the evidence needed for the override statistics.

---

## Phase 10 — Hardening, docs, paper, demo

**What.** A fresh-clone test (`tools/fresh_clone_test.py` → `reports/fresh_clone_test.md`), the honesty audit
(`python -m jewelinspect audit` → `results/audit.json`), the README with an auto-generated results block, the
architecture/policy/model-card/demo/traceability docs, and an IEEEtran paper whose numbers are macros generated from
`results/` and whose ten references were each verified by web search (`paper/REFERENCES_CHECK.md`).

**Likely examiner questions.**
1. *Q: How do you prove that no number in the paper was typed by hand?*
   A: The running text uses LaTeX macros from `paper/numbers.tex` and the tables are `\input` from `paper/tables/`;
   both are regenerated from `results/*.json` by `evaluate --all`. `audit` then scans README, paper, results.md and the
   model cards for result-like numbers (decimals, percentages) and fails if one cannot be found in `results/`
   (parameters may trace to `configs/`).
2. *Q: Did you verify your references?*
   A: Yes — each of the ten was found on the publisher's page or two bibliographic indexes, with its DOI or arXiv id,
   logged in `paper/REFERENCES_CHECK.md`. Industry claims without a verified source are marked [CITE?] in the draft.
3. *Q: Can someone else reproduce your results?*
   A: Fixed seeds, YAML configs, pinned versions (`requirements.txt`, tested together), dataset manifests with SHA-256,
   and one command per stage; `evaluate --all` regenerates every table and figure. The fresh-clone test installs into a
   new venv and runs the demo and the tests.
4. *Q: What is the single biggest limitation?*
   A: Everything is measured on synthetic images from our own renderer. The real-data pipeline is ready (protocol, tray,
   capture app, annotation config, importers, pre-labelling), but until the team photographs real pieces, the numbers
   say how the method behaves under controlled conditions, not how it performs in a workshop.
5. *Q: What would you do with one more month?*
   A: Capture and annotate the real dataset (Phase R), fine-tune the detector on it, run E8 (sim-to-real and the few-shot
   curve), retrain the detector on a GPU (`--full`) to learn the rare prong/scratch classes, and have a jeweller review the
   policy weights.

---

## UI upgrade U1 — the web API

**What.** `src/jewelinspect/api/` puts a small FastAPI server around the package: `app.py` (routes), `engine.py` (runs the
inspector and keeps the last 20 runs in memory), `pictures.py` (overlay, heatmap and stage images), `analytics.py`
(store → charts), `evidence.py` (`results/` and EDA files), `models.py` (the shape of every answer).

**Likely examiner questions.**
1. *Q: Does the web app change the AI's answer?*
   A: No. It calls the same `Inspector` as the command line, and a test compares the two results field by field.
2. *Q: Why FastAPI and not Flask?*
   A: Our data contracts are already pydantic models. FastAPI uses them directly, checks every request against them, and
   produces a schema from which the frontend's TypeScript types are generated.
3. *Q: What are Server-Sent Events, and why not WebSockets?*
   A: One normal HTTP answer that stays open while the server sends lines of text. We only need server → browser messages
   (stage finished, piece finished), so the two-way WebSocket protocol would add work and no benefit.
4. *Q: What happens when two people press Inspect together?*
   A: A lock lets one inspection run at a time, because the models share memory. The second waits about a second.
5. *Q: Is it safe to run?*
   A: It listens only on this computer, limits upload sizes, accepts only known design ids, and never shows a stack trace.
   There is no login, so it is a demo server and not one for the internet.
6. *Q: Where do the numbers on the Research screen come from?*
   A: `/api/results` sends the files in `results/` unchanged, with file name and data source. An experiment without a file
   is listed as "not yet measured".

---

## UI upgrade U2 — the web app's shell

**What.** `web/src/`: `main.tsx` (list of addresses and screens), `nav.ts` (sidebar), `index.css` (every colour and font),
`components/` (sidebar, top bar, badges, cards, charts, empty and error states), `screens/` (one file per screen),
`lib/api.ts` (all requests to the server).

**Likely examiner questions.**
1. *Q: How does the page know the shape of the data?*
   A: FastAPI writes a schema, `openapi-typescript` turns it into types, and TypeScript refuses to build if a screen uses a
   field that does not exist. A test fails when the committed schema is older than the API.
2. *Q: How do the dark theme and projector mode work?*
   A: Components use names such as `bg-card`, never a colour code. A class on the page changes what the names mean. All sizes
   are relative to the root font size, so projector mode sets it to 125% and everything grows.
3. *Q: What happens if the server stops or has no data?*
   A: Each screen has four states: loading (grey blocks), empty (what to do next), error (a sentence and "Try again") and data.
4. *Q: Can a colour-blind person use it?*
   A: Yes. Each decision also has its own icon and word, and next to the bar the exact numbers are written out.

## UI upgrade U3 — the Inspect screen

**What.** `screens/Inspect.tsx` runs an inspection and shows it; `components/inspect/` holds its parts; `concepts.ts` holds
the explanation of each stage; `lib/explain.ts` turns findings into sentences.

**Likely examiner questions.**
1. *Q: Is the animation real?*
   A: Yes. The server sends an event when each stage ends, with that stage's own picture and its measured time. The screen only
   holds each stage for a moment, because some take a few milliseconds.
2. *Q: Where do the bars next to each model come from?*
   A: From the JSON files our training and calibration commands wrote to `results/`. The file name is printed below the bars.
   They are validation results on synthetic images, not a final test.
3. *Q: Why does it say 13 of 13 stones when one is missing?*
   A: The detector drew a box on the empty seat, so it was counted. The classifier disagrees, which makes the seat uncertain.
   That conflict is why the piece goes to a person.
4. *Q: What is "Decide twice"?*
   A: The rules run once with the uncertain findings and once without them. Only if the two decisions differ does the doubt
   matter.
5. *Q: How can you compare the piece with the design although it was photographed at an angle?*
   A: Registration gives a homography. We use it to warp the photo into the frame of the design, so both show the same seat at
   the same place.

## UI upgrade — the opening page

**What.** `screens/Opening.tsx` and `components/opening/`: the film, the story that plays by scrolling, the seven AI ideas
with the pictures of a live run, and what the system cannot do yet.

**Likely examiner questions.**
1. *Q: Is the film a result of your system?*
   A: No. It is a 3D illustration we rendered with Blender from the measurements of our halo ring design. The inspection
   pictures further down are real output of our pipeline on a synthetic photo.
2. *Q: How does the film follow the scrolling?*
   A: The scroll position is a number from 0 to 1. We set the video to that part of its length. Every frame is stored as a
   complete picture, so the browser can jump to any of them quickly.
3. *Q: Did you train on these films?*
   A: No. The training images come from our own generator in `synth/`.

## UI upgrade U4 — the working screens

**What.** Review queue, Batch, History with a second inspection, Analytics, Design library, Simulator and Settings, all in
`web/src/screens/`. Each has one line at the top that names its AIML idea. Long jobs (batch, simulator, demo data) send one
event per piece, so the screen fills while the work goes on.

**Likely examiner questions.**
1. *Q: What does the person's answer change?*
   A: It is stored next to the machine's answer, which is never overwritten. The override rate shows how often a person
   disagrees with a decision the machine took alone. We do not retrain on these answers yet.
2. *Q: How does the simulator find the bad slot?*
   A: Two tests. The p-chart follows the share of pieces that did not pass and has a limit three standard deviations above the
   average. A binomial test at each slot asks how likely this many recent problems are at its usual rate. Only the second can
   name the slot.
3. *Q: Why can the limit of the chart be 100%?*
   A: The limits are learned from the first few pieces. If those already vary a lot, three standard deviations reach 100%,
   and the chart cannot signal. The screen says so. More pieces before the fault give a better limit.
4. *Q: Is every simulated piece really inspected?*
   A: Yes. It is drawn by our generator and goes through the same pipeline as a photo.
5. *Q: Can you add a new design without training?*
   A: Yes. The stones are found in one photo with Hough circles, a person corrects them, and the slots become the reference.
   The models never saw the design, so expect more pieces to go to a person.
6. *Q: What if somebody writes nonsense into the rules?*
   A: The file is checked before it is saved. A wrong value is refused with the name of the field.

## UI upgrade U5 to U7 — Research, About, the guided demo and its checks

**What.** Research has one tab per rubric point: cleaning, exploration, models, results and limits. The guided demo (`web/src/tour.ts`)
moves through the real screens with one key. `demo start` checks the laptop first, `demo record` films the whole demo.

**Likely examiner questions.**
1. *Q: Where do the numbers on Research come from?*
   A: From files that our commands wrote to `results/` and `reports/`. The name of the file is printed below each table. If a file
   does not exist, the screen says "not yet measured".
2. *Q: Is the guided demo a recording?*
   A: No. It opens the real screens, and the rings are inspected live. Only the order and the spoken sentences are fixed. The
   recording is a separate file for emergencies.
3. *Q: What if the live run fails in front of us?*
   A: The app then shows a real result from the check before the demo, with a badge that says so. It never does this for your own photo.
4. *Q: Why does the production line start before you show it?*
   A: Every simulated piece is really inspected, so an alert needs most of a minute. It runs while I explain the seven steps. If the
   laptop is slow, the app shows a run recorded on the same laptop and labels it as recorded.
5. *Q: How do you know the web app works?*
   A: Automatic tests open it in a real browser, click through every screen and compare what is shown with the API.
6. *Q: Did you think about people who see less well?*
   A: We checked the contrast and the labels of every screen with a standard tool (axe), a decision always has a word and a symbol
   next to its colour, everything works with the keyboard, and projector mode makes the text larger.
7. *Q: Why does the line also name seat H07?*
   A: It is a false alarm, and the screen says so. Each test accepts a small risk, and we run one for every seat after every piece
   (multiple testing). A Bonferroni correction would lower that risk, but the real fault would be found later.
