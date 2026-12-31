# Decisions log

Format: date · decision · reason · impact. Newest last. Scope changes are marked **SCOPE**.

## Phase 0

| # | Date | Decision | Reason | Impact |
|---|---|---|---|---|
| D1 | 2026-10-17 | `docs/PROJECT_SPEC.md` holds the team's kickoff prompt verbatim. The starter-kit spec is kept as `docs/PROJECT_SPEC_DETAILED.md`; the synopsis as `docs/SYNOPSIS.md`. | The kickoff prompt says to save itself as the spec. The starter spec has field-level detail and MUST/SHOULD/COULD priorities that the prompt does not repeat. | Precedence: PROJECT_SPEC (scope, process) → SYNOPSIS (objectives, gaps) → PROJECT_SPEC_DETAILED (detail where the others are silent). Conflicts are logged here. |
| D2 | 2026-10-17 | The root `CLAUDE.md` was rewritten to the prompt's required structure (RULES, WORKFLOW, commands, repo map, < 150 lines). | Required by Step 0.B.3. | The original starter `CLAUDE.md` is unchanged inside `jewel-inspect-starter/`. |
| D3 | 2026-10-17 | The starter kit (`jewel-inspect-starter/`, `jewel-inspect-starter.zip`, root `PROJECT_SPEC.md`) is left in place but gitignored. | We did not create those files, so we do not delete them (rule 9); their content is now in `docs/`. | The team may delete them by hand. `PROMPTS.md` stays tracked. |
| D4 | 2026-10-17 | A new git repo was created in the project folder. | `git` resolved to a repo at the user's home folder (no commits). A nested repo keeps project history separate. | The home-folder repo is untouched. |
| D5 | 2026-10-17 | Python 3.12.10 venv in `.venv` created with `py -3.12` (the system `python` is 3.10). | The spec requires 3.11/3.12. | On this machine always use `.venv\Scripts\python.exe`. |
| D6 | 2026-10-17 | **OpenCV pinned to 4.14.0.94** (both `opencv-python` and `opencv-python-headless`). | An unpinned install picked OpenCV 5.0.0.93, which removed `cv2.AKAZE_create`, `BRISK_create` and `KAZE_create` from the main package (verified). The spec lists AKAZE/ORB/SIFT for registration Strategy A. ultralytics needs `opencv-python` while albumentations needs `opencv-python-headless`; both provide `cv2`, so they must be the same version. | YOLO26n/YOLO11n predict, SAHI sliced prediction, albumentations, ArUco, ORB, AKAZE and ECC were all smoke-tested together on 4.14. |
| D7 | 2026-10-17 | CPU PyTorch wheels come from `--extra-index-url https://download.pytorch.org/whl/cpu`, with `torch==2.14.1` (resolves to `+cpu`). | CPU-first rule; avoids the multi-GB CUDA wheels on Linux. | GPU users install CUDA torch first (README). |
| D8 | 2026-10-17 | `requirements.txt` pins the top-level packages and ends with `-e .`; `requirements-lock.txt` is the full `pip freeze` (Windows). | Reproducibility: pinned only after a working install plus a smoke test here. | macOS/Linux use `requirements.txt` (its pins are cross-platform); the lock file documents the exact tested set. |
| D9 | 2026-10-17 | The project lives in a OneDrive-synced Desktop folder. We keep `.venv/` and `data/` there, as the spec requires, and warn in `reports/environment.md`. | OneDrive was not running at setup time. Moving the project is the team's choice. | If OneDrive sync starts, it may upload several GB or lock files during installs. Advice: pause OneDrive or move the repo to `C:\dev`. |
| D10 | 2026-10-17 | Team and guide names come from `docs/SYNOPSIS.md` (Jnanesh J P, JHENKAR H N, LIKHITH; guide Prof. Sahana D Shejwadkar). | The prompt says to use the names the team gives; the approved synopsis gives them. | The team should confirm spelling and capitalisation before submission. |
| D11 | 2026-10-17 | Ultralytics analytics sync is switched off (`settings.update({"sync": False})`), and pretrained weights live in `models/pretrained/`. | Offline rule; Ultralytics otherwise writes weights to the current folder and `runs/`. | Weights `yolo26n.pt` (5.5 MB) and `yolo11n.pt` (5.6 MB) were downloaded from the Ultralytics GitHub assets (v8.4.0). |

## Dependencies (one line each)

| Package | Why we need it |
|---|---|
| numpy | Array maths for rendering, features and metrics. |
| opencv-python / -headless | Image I/O, drawing for JewelSynth, CLAHE, Hough, ORB/AKAZE/SIFT, ArUco, warps. Both are needed because ultralytics and albumentations each require a different one; pinned to the same 4.x version. |
| pandas | Tables: manifests, stone features, results. |
| scipy | Hungarian matching (`linear_sum_assignment`), KD-trees, statistics tests, Gaussian smoothing. |
| scikit-learn | Classical stage-2 models, GroupKFold, calibration, metrics (AUROC, F1). |
| scikit-image | SSIM baseline map, LBP and GLCM texture features, ΔE2000 colour difference. |
| torch / torchvision | PatchCore backbone features, MobileNetV3/ResNet-18 stage-2 CNN (CPU wheels). |
| ultralytics | YOLO26n / YOLO11n detector training and inference (AGPL-3.0). |
| sahi | Slicing-aided inference for small stones (ref [7]). |
| albumentations | Train-only augmentation of slot crops (brightness, blur, noise, flips). |
| pydantic | Validated data contracts in `schemas.py` and the policy file. |
| typer | The `python -m jewelinspect` CLI with automatic `--help`. |
| PyYAML | Config and policy files. |
| psutil | RAM/CPU facts for the environment report (also an ultralytics dependency). |
| streamlit | Offline multipage GUI and the capture app. |
| plotly | Interactive GUI charts. |
| matplotlib | Static figures for reports, notebooks and the paper. |
| reportlab | Per-piece and per-batch PDF reports. |
| nbformat / nbclient / ipykernel | `notebooks run`: execute notebooks top-to-bottom in the venv. |
| pytest | Test suite. |
| ruff | Linting. |

## Phase 1

| # | Date | Decision | Reason | Impact |
|---|---|---|---|---|
| D12 | 2026-10-17 | Canonical design frame = 1024 px = 40 mm (0.039 mm/px). | Gives realistic stone sizes: SOL-01 centre 6.0 mm, HALO accents 1.0 mm, PAVE stones 0.64 mm. | `mm_per_px` stored in specs and per image meta. |
| D13 | 2026-10-17 | Camera in-plane rotation limited to ±25° (±15° on the tray). | The capture protocol places pieces roughly upright on the tray's alignment cross. Fully random rotation would make symmetric layouts (HALO 12-fold, CLUS 6-fold) unidentifiable by slot id without the tray. | Registration still tries all `symmetry_order` rotations and flags ambiguity; a rotation prior plus the piece silhouette break ties. |
| D14 | 2026-10-17 | The synthetic ArUco tray is a scaled replica (4.7 mm markers, 10 mm scale bar) of the printed tray. | The synthetic frame shows only 40 mm, so a printed-size tray would not fit. | The marker layout (DICT_4X4_50 ids 0–3 at the corners, scale bar, centre cross) is the same, so the same detection code works; physical marker size is a parameter. |
| D15 | 2026-10-17 | `test_unseen_lighting` (L3 renders of test pieces) and `test_corrupt` (graded copies of test images) belong to the **test** split group. | The spec defines them as derived from test pieces. | The leakage rule is "a piece is in exactly one of train / val / test-group / test_unseen_design"; tested on the full quick and standard plans. |
| D16 | 2026-10-17 | Severity extent = 1 for tilted stones and prong defects. | The spec defines extent only for misalignment, scratches and missing/wrong stones; a still image gives no reliable size measure for tilt or prong damage. | Documented as an assumption in POLICY.md (Phase 7). |
| D17 | 2026-10-17 | Prong defects use the role weight of the slot they belong to. | A broken prong on the centre stone risks losing the most valuable stone. "Role weight 1" applies only to defects with no stone (scratch, surface anomaly). | Prong defect on centre = critical; on an accent = major. |
| D18 | 2026-10-17 | Rendering: the piece is drawn and warped at 2× and downsampled with INTER_AREA. Background, shadow, lens blur and sensor noise are applied at output resolution. | Meets the spec's 2× rule where it matters (anti-aliased stones and edges) and the ≥ 3 images/s target. Sensor noise belongs to output pixels anyway. | Single-process quick generation measured at 3.45–3.47 images/s (`generation_stats.json`). |
| D19 | 2026-10-17 | Tolerances by role: `tol_offset` centre 0.15 / side 0.20 / accent 0.25; `tol_size` 0.15. | The spec gives no numbers; tighter tolerance for more visible stones is the usual jewellery practice (assumption). | Misalignment injection samples densely in 0.6–1.6 × tol (E3). Wrong-size stones (×0.65–0.8, ×1.2–1.35) are always outside ±0.15. |
| D20 | 2026-10-17 | A slot with several defects gets one status by priority missing > wrong_stone > misaligned > tilted > prong_defect; the defect list keeps all of them. | One status per slot is needed for slot-level metrics; severity needs every defect. | A missing centre stone plus a prong defect stays two defects, which triggers the non-reworkable rule (REJECT). |
| D21 | 2026-10-17 | The generator keeps the spec's misalignment range 0.1–0.6 × diameter even where large offsets would physically collide with neighbouring stones (e.g. a HALO centre). | The spec range is a stress test; clipping by clearance would be a silent scope change. | Some synthetic misalignments are physically implausible. The hand-made `misaligned` test case uses 0.3 × d (2 × the centre tolerance). |

## Phase 2

| # | Date | Decision | Reason | Impact |
|---|---|---|---|---|
| D22 | 2026-10-17 | Classical finder = **ring (girdle) kernel** + dark-disc kernel instead of plain template matching. | Template NCC at true stones was only 0.05–0.35. A zero-mean ring kernel (`0.5·inside + 0.5·outside − ring`) targets the dark girdle that separates a stone from metal. On 48 quick-train images: recall 0.87 → 0.73 after design-aware caps, stone/empty accuracy 0.97, size-ratio IQR [0.98, 1.07]. | Baseline for E1. False positives on brushed metal remain (documented); RANSAC and the "extra" definition tolerate them. |
| D23 | 2026-10-17 | Design-aware candidate caps: at most 2n + 3 candidates per stone-size group (n = slots of that size in the spec); larger stones are found first and suppress nested candidates only if confident. | Facets of a big stone and texture blobs otherwise flood the candidate list and suppress true accents. | Uses the spec as prior knowledge (Gap 3 idea applied to detection). |
| D24 | 2026-10-17 | **Size self-calibration**: each stone's diameter ratio is divided by the median ratio of all matched stones in the same photo. | Every detector has a systematic size bias (tight/loose boxes); stones of one piece share it. A wrong-size stone still differs from its peers. | Needs ≥ 3 matched stones; otherwise no correction. SOL-01 (1 stone) cannot detect wrong size from the stone alone. |
| D25 | 2026-10-17 | Shape-aware references: box detectors are compared with the box of the spec outline projected through H; circle fits are compared with the outline's circle-fit equivalent diameter. | A princess or oval "diameter" is not what a box or circle measures. | Removes false wrong-size flags on non-round stones. |
| D26 | 2026-10-17 | Registration refit = **trimmed ICP** (fit only on tight inliers) with model selection: similarity (< 5 inliers), affine (5–7 spread inliers), homography (≥ 8 spread inliers). | With 3 points an affine map fits anything exactly, so a misaligned stone would be explained away. | Misalignment is measurable on TRIO/HALO/NAVR; single-stone SOL-01 needs Strategy A (Phase 4). |
| D27 | 2026-10-17 | "Extra detection" = a confident (≥ `extra_min_conf`), stone-sized detection inside the stone layout that overlaps no slot. | Texture blobs on the shank are not "a stone where the design has none". A wrong design is still caught by registration failure and count mismatch. | New policy keys `extra_min_conf`, `glare_in_slot_measure_max`. |
| D28 | 2026-10-17 | Glare is measured on the matched stone (not the whole slot) for appearance doubts; on the empty slot area only when nothing matched. Glare mask thresholds tightened to V ≥ 250, S ≤ 30. | Bright white-gold metal exposed next to a shifted stone is not glare on the stone. | Fewer spurious REVIEWs; true glare (L3) still triggers doubt. |
| D29 | 2026-10-17 | When both decision passes agree, the result is explained with the certain findings only and the doubts become notes. | Listing an uncertain finding as the reason for REWORK was misleading. | Matches the spec ("keep the decision and note the uncertainty"). |
| D30 | 2026-10-17 | Corrective-action texts live in `configs/actions.yaml`. | They are workshop wording, not code; editable without a programmer. | — |

## Phase 3

| # | Date | Decision | Reason | Impact |
|---|---|---|---|---|
| D31 | 2026-10-17 | Printed tray = same normalised layout as the design frame at 128 mm (markers 15 mm, ids 0–3 in the frame corners, centre cross, 50 mm scale bar). | One detection code path for synthetic (40 mm replica) and real trays; 128 mm fits A4 with margins and holds pieces up to ~50 mm. | `tray_info(img, frame_mm)` returns mm/px, rotation and a rectifying homography; verified on the printed raster (0.3% scale error) and a tilted synthetic render (median slot error < 2 px). |
| D32 | 2026-10-17 | Capture logic lives in `jewelinspect.data.capture` and is unit-tested; the Streamlit capture app is a thin UI over it. | AppTest cannot drive `st.camera_input`, so the saving/naming/metadata logic must be testable without a camera. | Camera and upload both call `save_capture`. |
| D33 | 2026-10-17 | Label Studio is used through its JSON export only; it is not a project dependency. | It is a separate app (installed in its own venv); our importers read its JSON. | `labelstudio_config.xml` names are tested against the importer constants. |
| D34 | 2026-10-17 | Pre-labels are written as Label Studio *predictions* (spec-driven and model-assisted). | Annotators correct drafts instead of drawing from scratch; predictions are never mistaken for ground truth. | The team records time per image to report the saving. |

## Phase 4

| # | Date | Decision | Reason | Impact |
|---|---|---|---|---|
| D35 | 2026-11-18 | Registration `auto` = best of {B, B's symmetric alternatives, A, A→B (A refined by trimmed ICP)} by **silhouette IoU + 0.25 × slot support**; hypotheses rotated > 45° from the prior are dropped. Strategy A now runs ECC from several starts (feature estimate if its rotation is plausible, silhouette moments at prior, ±20°) and keeps the best IoU. | Old rule (lower slot residual) picked B even when A was right; A's AKAZE matches between look-alike stones gave ±160° rotations. Rule chosen on *quick* train+val (177 images): failure 51% (B) / 47% (A) → 7.3% (auto); oracle 4.5%. | Standard val (classical detector): `results/registration_eval_standard_val.json`. New policy key `reg_min_silhouette_iou` (0.6). Registration costs ~1 s per image (multi-start ECC). |
| D36 | 2026-11-18 | **Bug fix:** meta JSON now stores `H_design_to_image` at full precision; the registration evaluator uses the renderer's exact per-slot `expected_xy`. Both datasets regenerated (same seed). | `_r()` rounded all floats to 4 decimals, destroying the homography's perspective terms (up to 16 px error in the ground truth). | Images are byte-identical (deterministic renderer); meta files changed; the registration numbers previously written in PROGRESS were invalid and are superseded. |
| D37 | 2026-11-18 | `--standard` detector training: 4 epochs at 640 px, batch 8, all 1,140 training images, for both YOLO26n and YOLO11n. | A short timing run suggested ~1 s/image/epoch (it included start-up and validation); the real run measured ~0.45 s/image (≈ 8.5 min/epoch). 4 epochs × 2 models fit the CPU budget together with the other models. | The detector is under-trained compared with a GPU run; `--full` (100 epochs, 1024 px) is prepared for Colab (notebook 05). Real times in `results/train_detector_*.json`. |
| D38 | 2026-11-18 | Near duplicates are **flagged, not dropped**; only exact duplicates (same SHA-256) are dropped. | Several captures of one piece are legitimately similar; the 64-bit pHash also pairs *different designs* (hash false alarms, counted in the report). | `flags` column in `clean_manifest.csv`; leakage is handled by the exact piece-level audit. |
| D39 | 2026-11-18 | Quality flags never drop data, except `blank` images outside `test_corrupt`. | Blur/glare/exposure are run-time conditions the inspector must handle, and the robustness study (E7) needs them. | Flags are available for EDA and error analysis. |
| D40 | 2026-11-18 | Per-stone features are computed by the real inspection front-end (estimated registration) and stored with `reg_ok`, `reg_err_frac` (vs truth) and the detector name; slot crops (2 × expected diameter, 64 px) are saved next to them (`slot_crops.npz`). | No train/inference skew; registration failures stay visible instead of being hidden by an oracle transform. | Features must be rebuilt when the default detector changes (classical → YOLO); the file records which detector produced it. |
| D41 | 2026-11-18 | Notebooks are generated from `src/jewelinspect/notebooks.py` and executed by `notebooks run` (nbclient). | Keeps notebook text reviewable and guarantees they run top-to-bottom. | Hand edits to `.ipynb` files are overwritten on the next run; edit `notebooks.py` instead. |

## Phase 5

| # | Date | Decision | Reason | Impact |
|---|---|---|---|---|
| D42 | 2026-11-19 | **Colour check uses chromaticity only** (CIEDE2000 with the measured lightness set to the spec lightness); `colour_de_tol` 18 → **20.0** = 99th percentile of acceptable stones on the *train* split. | With YOLO features, 11,785 of 22,000 acceptable slots were flagged `wrong_stone`; 97% of them by full ΔE2000 > 18, driven by lightness (lighting, facet sparkle). A stone's identity lives in a*/b*. On train: chroma ΔE flags 84% of wrong-colour stones at a 1.0% false-alarm rate on acceptable stones. | `results/colour_tolerance_train.json`. The stage-2 feature `delta_e` keeps the full ΔE2000 (no feature rebuild); `SlotVerdict.delta_e` is now the chroma ΔE used for the decision. |
| D43 | 2026-11-19 | **Empty-seat conflict rule**: a matched *stone* box on a seat that looks empty (dark cup + black culet) becomes *missing*; if the detector is confident (≥ upper `det_conf_band`) it stays a doubt (uncertain, alternative "missing") instead. | 186 GT-missing slots were matched to "stone" boxes (YOLO confused empty seats); the seat cue says empty for 92% of matched missing slots on train but only 2.2% of acceptable stones (mostly the deliberate dark-reflection hard negatives). | Fewer escapes; dark-reflection hard negatives with confident boxes become REVIEW candidates only if that changes the decision. |
| D44 | 2026-11-19 | EDA insights are f-strings over measured numbers; qualitative claims that the data did not support were removed or made conditional. | Rule 1 (never fabricate) — an insight must stay true when the data change. | `results/eda_standard.json`, `reports/eda_summary.md`. |

## Phase 6

| # | Date | Decision | Reason | Impact |
|---|---|---|---|---|
| D45 | 2026-11-19 | YOLO26n remains the registered default detector although YOLO11n had a slightly higher *validation* mAP50 after 4 epochs. | The spec names YOLO26n as primary; choosing on test would leak, and the difference after 4 CPU epochs is small. E1 reports both. | `models/registry.json`; switch with `train detector --model yolo11n` + registry. |
| D46 | 2026-11-19 | The YOLO26n wall-clock training time (32,924 s) includes the laptop sleeping overnight; compute time is read from the per-epoch `time` column of `results.csv` (epochs 1–2 ≈ 8.6 min each). | Honest timing (rule 1). | Model card and results quote the per-epoch measure. |
| D47 | 2026-11-19 | Rare detector classes (prong_defect, scratch: AP50 0.0 on val) are reported as not learned in the CPU budget; prong defects rely on stage-2 (label `prong_defect`) and scratches/surface damage on the anomaly map. | Few, small boxes (EDA Fig. 10) and 4 epochs. | Visible in E1; `--full` on GPU is the remedy. |
| D48 | 2026-11-19 | Stage-2 CNN = MobileNetV3-Small (ImageNet) on 64 px crops resized to 96 px, class-balanced sampling (6,000 samples/epoch), label smoothing 0.05, best epoch by val macro-F1, temperature scaling on val; fusion weight chosen on val (grid 0–1). | CPU budget; the spec allows MobileNetV3-Small or ResNet-18. | `results/train_stage2_standard.json`. |
| D49 | 2026-11-19 | Stage-2 trains only on rows whose true registration error ≤ 0.25 × diameter; GroupKFold(5) by piece; class weights. | A mis-registered crop does not show the labelled stone (label noise). | Excluded counts are reported (train and test). |
| D50 | 2026-11-19 | PatchCore: training images rectified with the **true** homography; input = 256 px square crop of the piece's design-frame bounding box; stone interiors (0.55 × d) masked out; shared bank = coreset of the per-design coresets; thresholds = 95th (image) / 99.9th (pixel) percentile on val *good* images. | Clean memory bank; stones are judged by slot verification/stage-2; the full union of patches would not fit in RAM (~1 GB free). | Unseen designs use the shared bank. E5 uses the true H (oracle registration) to isolate the anomaly model. |
| D51 | 2026-11-19 | **SCOPE (closest alternative):** the H2 ablation "without the empty_setting class" drops that class's detections at inference instead of retraining a 3-class detector. | A retrained detector costs another ~35 min of CPU per model; dropping the predictions isolates what the class contributes downstream. | Reported as such in E2/H2 and the paper. |
| D52 | 2026-11-19 | Design-agnostic baseline = detector only: stones with conf ≥ 0.5 counted; REWORK if count < expected or any confident prong/scratch box; otherwise PASS. | Spec §6: no registration, no slot identity, no role-aware severity. | E2 headline comparison. |
| D53 | 2026-11-19 | Model cards are generated from `results/` by `evaluate --all`. | No hand-typed numbers. | `docs/MODEL_CARD_*.md`. |

## Phase 7

| # | Date | Decision | Reason | Impact |
|---|---|---|---|---|
| D54 | 2026-11-19 | The pipeline is split into a cached *front half* (load → quality → ArUco → segmentation → detection → registration → anomaly map) and a *back half* (verification → aggregation → decision); `Inspector.reinspect(art, policy)` re-runs only the back half, with stage-2 answers memoised per slot. | Calibration searches 54 policy variants per validation image; re-running detection and registration each time would take hours. | `calibrate` cost ≈ one inspection + 54 cheap re-decisions per image. |
| D55 | 2026-11-19 | `calibrate` writes **overrides** into the trailing `calibrated:` block of `policy.yaml` (date, data source, split, val metrics); the loader applies them on top of the documented assumptions; `load_policy(apply_calibration=False)` returns the assumptions. | Rewriting the whole YAML would destroy the documented reasoning (comments). | Settings page and POLICY.md show both. |
| D56 | 2026-11-19 | `anomaly_band` is expressed in multiples of the anomaly model's own pixel threshold; anomaly regions on a slot that already has a slot-level defect are dropped. | Thresholds differ per model/design; a missing stone also looks anomalous (no double counting). | Policy comment updated. |
| D57 | 2026-11-19 | Stage-2 label "empty" maps to slot status "missing" wherever stage-2 suggests an alternative status. | Bug found by the quick evaluation (pydantic rejected status "empty"). | Fixed in `verify_slots`. |

## Phase 8

| # | Date | Decision | Reason | Impact |
|---|---|---|---|---|
| D58 | 2026-11-19 | Batch inspections are stored per variant and split in `results/runs/*.csv.gz`; every experiment computes its metrics from these files; `--fresh` recomputes each run once per invocation. | One run feeds several experiments; traceability of every number. | `evaluate --all` re-uses runs unless `--fresh`. |
| D59 | 2026-11-19 | Bootstrap CIs: 500 piece resamples (100 for detection mAP and AUROC, which are costlier); 3 seeds only where retraining is cheap (classical stage-2). | Spec §8 ("3 seeds wherever training is cheap"); CPU budget. | Stated in results.md. |
| D60 | 2026-11-19 | Size bins for recall use the box side at a 640 px detector input. | The spec's bins (< 12, 12–24, 24–48, > 48 px) only make sense at a fixed input scale. | E1 and EDA Fig. 11 use the same definition. |
| D61 | 2026-11-19 | Error-analysis causes are assigned by explicit rules over stored measurements (registration error vs truth, flags, per-slot GT), several per image. | Reproducible, no hand-written "causes". | `reports/error_analysis.md`. |
| D62 | 2026-11-19 | Paper numbers are LaTeX macros (`paper/numbers.tex`) generated from `results/`; the audit scans README, paper and model cards. | Rule 1 + Phase 10 audit. | `python -m jewelinspect audit`. |

## Phase 9

| # | Date | Decision | Reason | Impact |
|---|---|---|---|---|
| D63 | 2026-11-19 | `demo seed` renders JewelSynth pieces and inspects them with the **real** pipeline; only timestamps (previous 14 days), batch names and a "demo-reviewer (simulated)" whose final decision is the synthetic ground truth are simulated; everything is tagged `simulated-demo` and removed by `demo reset`. | The GUI needs data offline; no fabricated results. | Banner on every page with demo rows. |
| D64 | 2026-11-19 | "Send to review" records an operator request in a `review_requests` table; the system's own decision is never changed. | Keeps the audit trail honest. | Review queue = REVIEW decisions ∪ requests without a review. |
| D65 | 2026-11-19 | Design suggestion on the Inspect page = Hu-moment shape match of the segmented piece with each design's zone mask (operator confirms). | Fast and model-free; the spec asks for an auto-suggested best match. | Suggestions shown with scores. |
| D66 | 2026-11-19 | Golden-image slot proposer = Hough circles over radius bands + ring-closure test + duplicate/container/overlap suppression; roles and default tolerances proposed by size; a person edits the table before saving. | Spec §3(b): auto-propose → human edits. On six golden images it proposed valid specs covering 50 of 53 true slots (tested). | `designs/golden.py`, Design library page. |
| D67 | 2026-11-19 | Simulator alerts = p-chart (3σ, baseline from the first N pieces, p̄ floored at 0.5/N) + per-slot one-sided binomial test vs the slot's Laplace-smoothed baseline rate (α = 0.01, ≥ 3 recent defects). | Names the drifting slot; robust to a perfect baseline. | Unit-tested with and without drift. |
| D68 | 2026-11-19 | Committed demo weights (`models/demo/`, `demo export`): detector, best classical stage-2 + CNN, PatchCore banks + SSIM thresholds, ≤ 50 MB. | Fresh clone → offline demo without training. | Loaders fall back to `models/demo/` when `models/registry.json` is absent. |

## Phase 7 (continued) — findings from the first calibration on val

The first calibration (24 grid points) could not meet the 1% escape target on val (best: escape 8.0%, review 37.4%,
accuracy on auto-decided pieces 67.5%; the run is superseded but its outcome is recorded here). Error analysis of a full
batch run on val (`results/runs/standard__full__val.csv.gz`) found three systematic causes, fixed on val/train data only:

| # | Date | Decision | Reason | Impact |
|---|---|---|---|---|
| D69 | 2026-11-19 | **Per-colour chroma tolerance** (`verification.colour_de_tol_by_colour`) = 99th percentile of acceptable stones of that spec colour on *train* (never below the global 20.0); the colour *rank* check fires only when the stone is also > 0.75 × its own tolerance away from its spec colour. | 91 good slots on val were called `wrong_stone`, mostly in the multi-colour designs (NAVR-01 51, MANGO-01 25): coloured stones' saturation varies far more with lighting than white stones' (train 99th percentiles 17–39 vs 19 for white). | On train: same wrong-colour detection (84%), false alarms on good stones 1.0% → 0.47% (`results/colour_tolerance_train.json`). |
| D70 | 2026-11-19 | `out_of_frame` is decided **after registration** (a projected stone ± 0.6 d outside the image); a piece merely touching the border is only the note `touches_border`. | 20 of 33 image-quality REVIEW triggers on val were ring shanks that run to the image edge by design. | The partly-out-of-frame edge-case test still goes to REVIEW. |
| D71 | 2026-11-19 | **Bug fix:** the anomaly map was warped back into the photo with the inverse matrix (all-zero maps in the GUI and in E5 pixel metrics; E5's evaluation mask had the same bug). | `cv2.warpPerspective` without `WARP_INVERSE_MAP` expects the forward (crop → photo) transform. | Image-level scores and region boxes were unaffected; pixel-level E5 metrics computed before the fix are invalid and were re-run. |
| D72 | 2026-11-19 | Anomaly thresholds are **re-fitted under inspection conditions**: val good images, *estimated* registration, glare down-weighting; same quantiles (95th image / 99.9th pixel). | Thresholds fitted with the true homography were too low: a few pixels of registration error make metal edges look anomalous (41 certain `surface_anomaly` defects on good val pieces). | `results/anomaly_thresholds_val.json` (old and new values); demo weights re-exported. |

## UI upgrade

| # | Date | Decision | Reason | Impact |
|---|---|---|---|---|
| D73 | 2026-12-31 | The demo tour, script and speaker notes are planned for **one presenter**; all three team members stay credited. | Team request. | Wireframes have one presenter window; keys work in both windows. |
| D74 | 2026-12-31 | Gold #C9A24A is used only as a fill, border or marker on light backgrounds; gold text uses #7A5D16. Decision badges use darker fills in the light theme and lighter fills with dark text in the dark theme. | Gold text on ivory has a contrast of 2.15:1 and the Streamlit PASS and REVIEW badges have 3.34:1 and 1.83:1; WCAG AA asks for 4.5:1. | `docs/design/style_tile.html`. The colour meanings do not change. |
| D75 | 2026-12-31 | The web app talks to a **FastAPI** layer (`src/jewelinspect/api/`) that only wraps the package. New dependencies: `fastapi` (typed routes, OpenAPI schema for the TypeScript types), `uvicorn` (the server that runs it), `python-multipart` (photo uploads), `httpx` (FastAPI's test client). FastAPI's own `/docs` page is off because it loads scripts from the internet. | The brief asks for this backend; the last three were already installed with Streamlit and other packages. | A test checks that the API returns exactly what a direct pipeline run returns. Server listens on 127.0.0.1 only. |
| D76 | 2026-12-31 | **Bug fix:** the two ResNet-18 blocks PatchCore uses are committed (`models/demo/anomaly/backbone_resnet18.pt`, 11 MB). | On a fresh offline copy torchvision tried to download the weights, and the anomaly stage switched itself off. | Features are bit-identical to the full weights; `models/demo/` is 42 MB (limit 50). |
| D77 | 2026-12-31 | `inspect_full` accepts an optional `on_stage` callback, and preprocessing has its own timer (it was counted inside "detect"). | The stepper must show real stages and real times. | No result changes: 80 sample runs before and after were identical. The screen shows Anomaly before Verify, the order in which the code runs. |
| D78 | 2026-12-31 | **Bug fix:** a missing registration residual (infinity, stored as `null`) is read back as infinity. | Inspections that stop early, such as a blank photo, were saved but could not be opened again. | Tested by saving and reopening a blank photo. |
| D79 | 2026-12-31 | Ten sample photos are committed in `data/demo_cases/` with SHA-256 and the defects built into them (`demo cases` renders them again). | The demo needs the same photos on every laptop. | They are labelled `synthetic`. Outcomes are never stored with them, only computed. |
| D80 | 2026-12-31 | Policy editing and design registration get their API routes in U4, demo start/reset/record in U6. | Each route is built with the screen that uses it. | Streamlit covers both until then. |
| D81 | 2026-12-31 | The web app is **redesigned with the ui-ux-pro-max skill** (MIT licence; its advice is used, no code copied): "App Shell" layout, "Minimalism & Swiss Style", jewellery palette. Replaced from the U0 style tile: ivory #F5F2EA → stone #FAFAF9, navy #151E2C → near-black #0C0A09 / #1C1917, gold on light #C9A24A → #A16207 with white text, soft shadows → 1-px borders, decision donut → labelled bar. Kept from the brief: decision and slot colours, both themes, #C9A24A in the dark theme, the three fonts. | Team request. The skill suggests Cormorant + Montserrat or Fira; the brief's fonts read better on a projector and have tabular figures. | All colours are in `web/src/index.css`. Text contrast is at least 4.5:1 and controls 3:1 in both themes and in projector mode. |
| D82 | 2026-12-31 | Frontend packages (`web/package.json`), only needed to build: `react`, `react-dom` (screens), `react-router` (addresses such as /inspect), `@tanstack/react-query` (loading, caching, retry), `recharts` (charts), `motion` (Framer Motion's current name), `lucide-react` (icons), `radix-ui` (accessible menu and dialog, the base of shadcn/ui), `class-variance-authority` + `clsx` + `tailwind-merge` (shadcn/ui's way to combine classes), `@fontsource-variable/*` (local fonts), `tailwindcss`, `vite`, `typescript` 5.9 (openapi-typescript does not support 7 yet), `openapi-typescript` (types from the API), `eslint`. | The brief asks for this stack. | shadcn/ui parts are written by hand in its style, because we need only a few. The built app (`web/dist`) is committed, so the demo laptop needs no Node. |
| D83 | 2026-12-31 | FastAPI sets the file types of `.js` and `.woff2` itself. | On Windows they come from the registry, and with a wrong entry the browser refuses to run the app. | The app runs on the team's Windows laptop. |
| D84 | 2026-12-31 | Numbers **fade in** instead of counting up (the brief asked for a count-up). | A count-up shows values that are not in the data; on a slow machine they stayed for about half a second, long enough to be read or photographed. | Every number on screen is true from its first frame. |
| D85 | 2026-12-31 | **Richer look** after the presenter's feedback: sidebar, hero and every photo panel are near-black in both themes, headings use the skill's "Luxury Serif" font Cormorant (replaces Space Grotesk), cards have a soft shadow, and the designs are shown on black velvet (`web/public/pieces/`, rendered by `tools/render_piece_pictures.py`). | "Make it look rich in design". Jewellery is presented on dark velvet. | About 1 MB more in the repository. The pictures come from our own renderer and are synthetic. |
| D86 | 2026-12-31 | Each pipeline stage on Inspect has a page with its AIML idea, how it works, why it was chosen, what it did on this piece, and evidence. The texts are in `web/src/concepts.ts`; every number is read from `results/`, the EDA file or the live result. | The examiner marks AIML concepts, and one person must be able to explain them. | A test checks that every file, figure and experiment named there exists. Results on the test split say "not yet measured" until E1 to E9 are run. |
| D87 | 2026-12-31 | While an inspection runs, each stage's picture is sent inside its event, and the screen shows every stage for at least 350 ms. The printed times are the measured ones. | Several stages take under 60 ms and could not be seen. | A sample takes about 2.5 s on screen while the pipeline itself needs under 1 s (cloud machine). No pause if the system asks for reduced motion. |
| D88 | 2026-12-31 | The photo with slots is one SVG in photo pixels, zoomed by its `viewBox`; `react-zoom-pan-pinch` from the brief is not used. | Marks can never slide off the stones, and there is one dependency less. | Zoom by buttons, double click, or Ctrl + wheel / pinch; the plain wheel scrolls the page. |
| D89 | 2026-12-31 | For our own samples the result also says what was built in, and whether the system missed it. | Rule 1: failures are reported. `scratch` and `dent` pass although a defect is there. | Visible only for the ten samples, whose truth is known. |
| D90 | 2026-12-31 | For an own photo the designs are sorted by outline but **none is chosen in advance** (the brief asked for an automatic suggestion). | Different designs can share an outline: the halo ring is ranked as a solitaire first. A wrong default would check the piece against the wrong design. | One extra click. |
| D91 | 2026-12-31 | `serve` loads the models and runs one sample in the background at start; that run is thrown away. | The first inspection took about 17 s on the laptop. | Moved forward from U6. |
