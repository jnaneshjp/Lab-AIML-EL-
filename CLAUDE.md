# CLAUDE.md — JewelInspect (Design-Aware AI for Jewellery Defect Inspection)

Before any work: read PROGRESS.md and the relevant part of docs/PROJECT_SPEC.md.

Sources of truth: `docs/PROJECT_SPEC.md` (primary build spec, the team's kickoff prompt, verbatim) ·
`docs/SYNOPSIS.md` (approved synopsis: objectives, gaps, team) · `docs/PROJECT_SPEC_DETAILED.md`
(starter-kit spec with field-level detail and MUST/SHOULD/COULD; used where the primary is silent) ·
`PROGRESS.md` (where we are) · `docs/DECISIONS.md` (every deviation and dependency).
Start of a session: read PROGRESS.md, `git log --oneline -20`, run `python -m pytest -q`.

## RULES (non-negotiable)
1. Never fabricate. No invented numbers, results, datasets, citations, DOIs, quotes or "expert feedback".
   Every number in README, notebooks, GUI, reports and paper is produced by code in this repo and is
   traceable to a file in `results/`. Report failures and negative results; never hide them.
2. Label the data source everywhere: `synthetic`, `real` or `simulated-demo` on every result, figure,
   table, GUI chart and DB row. Never present synthetic performance as real-world performance.
3. No leakage. Split by physical piece (real) or piece instance (synthetic), never by image. Held-out
   designs (PAVE-01, MARQ-01) and lighting (L3) stay unseen until final evaluation; tests enforce it.
4. Reproducible: fixed seeds + YAML configs in `configs/`; versions pinned only after they install
   together here (watch OpenCV 4 vs 5); manifests with SHA-256; one command regenerates every
   figure and table (`python -m jewelinspect evaluate --all`).
5. CPU-first, offline demo. `--quick` (minutes, tests) · `--standard` (CPU, ~2 h total, reported
   results) · `--full` (GPU/Colab). The GUI makes no network calls; a missing model shows a visible
   warning and degrades gracefully.
6. Cross-platform: pathlib, no shell-only scripts, entry point `python -m jewelinspect ...`; on
   Windows `num_workers=0` and guard multiprocessing with `if __name__ == "__main__":`.
7. Policy is configuration: severity weights, tolerances, thresholds, decision rules live in
   `configs/policy.yaml`, documented as assumptions in `docs/POLICY.md`. Never hard-code them.
8. No silent scope cuts: choose the closest alternative, record it in `docs/DECISIONS.md` (date,
   decision, reason, impact) and mention it in the phase report.
9. Permissions. Allowed: editing files in this folder, pip installs into `.venv`, downloads < 500 MB.
   Ask first: deleting files we did not create, downloads > 500 MB, system installs, anything costing money.
10. Keep it simple: every dependency gets a one-line reason in `docs/DECISIONS.md`; code must be
    explainable by 5th-semester students; docstrings say *why*, not just what.
11. Run long jobs (training, big data generation) in the background with a log file in `logs/`;
    check periodically and keep working meanwhile.

## WORKFLOW
- Work through Phases 0–10 in order without waiting between phases (team instruction).
- Before each phase re-read its section in docs/PROJECT_SPEC.md and list its tasks as a checklist.
- After each phase:
  1. run its acceptance checks for real;
  2. update PROGRESS.md (done, next, known issues, what the team must provide), docs/VIVA_NOTES.md
     (what, why, alternatives, examiner Q&A) and docs/DECISIONS.md;
  3. `ruff check .` clean and `python -m pytest -q` green;
  4. `git commit -m "phase N: …"`;
  5. print a short report with the real command output.
- Stop and ask ONLY if: an acceptance check still fails after a serious fix attempt; scope would be
  cut; something only the team can provide is needed (photos, GPU run, money, big download); or an
  action is irreversible. Never mark a check as passed unless it was run.

## Commands (keep current)
| Purpose | Command |
|---|---|
| Create venv (Windows) | `py -3.12 -m venv .venv` then `.venv\Scripts\activate` |
| Create venv (macOS/Linux) | `python3.12 -m venv .venv` then `source .venv/bin/activate` |
| Install | `python -m pip install -r requirements.txt` |
| CLI help | `python -m jewelinspect --help` |
| Environment report | `python -m jewelinspect env` |
| Synthetic data | `python -m jewelinspect synth --quick` (`--standard`, `--full`) |
| Validate / clean | `python -m jewelinspect data validate --dataset <dir>` · `data clean --dataset <dir>` |
| Per-stone features | `python -m jewelinspect data features --dataset <dir>` |
| Import / pre-label real data | `python -m jewelinspect data import --src <file> --format labelstudio\|coco\|yolo` · `data prelabel --design <id> --images <dir> --defect-log <csv>` |
| Train | `python -m jewelinspect train detector --quick` (also `stone-clf`, `anomaly`) |
| Inspect one image | `python -m jewelinspect inspect --design <id> --image <path>` |
| Registration evaluation | `python -m jewelinspect data registration --dataset <dir> --split val` |
| Calibrate REVIEW thresholds | `python -m jewelinspect calibrate --split val` |
| Batch-inspect a split / variant | `python -m jewelinspect batch --split test --variant full` (ablations: `--variant no_stage2` …) |
| All experiments | `python -m jewelinspect evaluate --all --quick` |
| GUI demo data | `python -m jewelinspect demo seed` · `demo reset` · `demo export` (copy models to models/demo/) |
| Fresh-clone test | `python tools/fresh_clone_test.py --python "py -3.12" --workdir <temp>` |
| **Start the demo** | `python -m jewelinspect demo start` (checks everything, opens the guided demo; `--check` only checks) |
| Film the guided demo again | `python -m jewelinspect demo record` (needs `requirements-dev.txt`; writes `docs/demo/guided_demo.webm`) |
| Browser tests | `python -m pytest -m e2e` (needs `requirements-dev.txt`) |
| Web app + API | `python -m jewelinspect serve` (`--no-browser`, `--port`) |
| Build the web app | in `web/`: `npm ci`, then `npm run build` (commit `web/dist`) · `npm run lint` · `npm run dev` |
| After an API change | `python tools/export_openapi.py`, then in `web/`: `npm run types` and `npm run build` |
| Design pictures for the web app | `python tools/render_piece_pictures.py` (writes `web/public/pieces/`) |
| Films of the opening page | `python tools/render_ring_film.py loop\|story --out <dir>` (needs Blender's `bpy`, see the file) |
| Sample gallery | `python -m jewelinspect demo cases` (renders `data/demo_cases/` again) |
| GUI (Streamlit, fallback) | `streamlit run app/Home.py` |
| Capture tool | `streamlit run tools/capture_app.py` |
| ArUco tray PDF | `python -m jewelinspect tools tray` |
| Run notebooks | `python -m jewelinspect notebooks run` |
| Honesty audit | `python -m jewelinspect audit` |
| Tests / lint | `python -m pytest -q` · `ruff check .` |

## Repository map
```
src/jewelinspect/  cli · schemas · config · designs · synth · data · preprocess · features
                   models · inspect · eval · store · reports · viz · api (FastAPI)
app/               Streamlit multipage GUI (Home.py + pages/)
web/               React app: src/ (screens, components, index.css = all colours) · dist/ (built, committed)
configs/           default.yaml · synth.yaml · train_*.yaml · policy.yaml
notebooks/         01_cleaning_preprocessing · 02_eda · 03_model_building · 04_evaluation · 05_colab_training
tools/             capture app · Label Studio config · live inspect
data/              designs · synth · real · processed · app_store   (gitignored)
models/            trained weights (gitignored) · models/demo/ (committed, ≤ 50 MB)
results/           metrics JSON/CSV: the source of every reported number
reports/           figures, screenshots, cleaning / EDA / results / error-analysis reports
paper/             IEEEtran draft; tables generated from results/
docs/              spec, synopsis, architecture, policy, datasheet, model cards, protocol, viva notes,
                   demo script, decisions, traceability
tests/             pytest suite (fast by default; `-m slow` for long tests)
```

## Conventions
- Logic lives in `src/jewelinspect/`; notebooks import it and must run top-to-bottom.
- Cross-module data structures are pydantic v2 models in `schemas.py` (DesignSpec, Slot, Zone,
  StoneObservation, SlotVerdict, Defect, InspectionResult, ReviewRecord).
- Geometry: image pixels, x right, y down. The design frame is the canonical reference image
  (`canonical_size` px). Tolerances are fractions of the expected stone diameter.
- `logging`, not `print`, in package code. Type hints everywhere.
- Outputs go to explicit paths (`models/`, `results/`, `reports/`), never a stray `runs/` folder.
- Streamlit: `st.cache_resource` for models; smoke-test pages with `streamlit.testing.v1.AppTest`.
- Tests use tiny fixtures from fixed seeds; default suite < 3 min on CPU; slow tests `@pytest.mark.slow`.
- Python here: `py -3.12` (system `python` is 3.10). Always use `.venv\Scripts\python.exe`.
