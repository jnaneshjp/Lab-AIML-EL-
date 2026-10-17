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
