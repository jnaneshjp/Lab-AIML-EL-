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
