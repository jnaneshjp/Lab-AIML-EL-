# U0 audit: what exists, what works, what is broken (2026-12-31)

Checked on commit `de1e1c7`, on Linux with 4 CPU cores and Python 3.12. All packages are the pinned versions;
PyTorch 2.14.1 came from conda-forge because its usual download site was blocked. Timings are from this
machine, **not from the demo laptop**.

## What works

- `pytest`: 104 passed (run as 4 parallel groups, after `synth --quick`). `ruff check .`: clean.
- `audit`: 10 result-like numbers checked, 0 untraced. It does not yet cover the GUI.
- `synth --quick`: 306 images. `demo seed`: 62 simulated-demo inspections in 56 s, 3 waiting for review.
- All 10 Streamlit pages open in a browser with no exception and no outside requests from the browser.
- The simulator named the drifting slot (H01) at piece 28; the drift was injected from piece 16. The 40-piece run took 47 s.
- One inspection took 0.6 to 4.4 s across the 80 runs below (four at a time). One case was over the 3 s target.

## The current GUI pages

| Page | What it does |
|---|---|
| Home | KPIs, decision mix, recent inspections |
| Inspect | Sample, upload or camera; overlay, gauge, reasons, slot table, save, send to review, PDF |
| Review queue | Pending pieces, final decision and note, override counts |
| Batch | Files, zip or folder; KPIs, Pareto, per-slot rates, CSV and PDF |
| History | Filters, open an inspection, reinspect, before/after |
| Analytics | Pareto, defects per design, defect rate drawn on the design, trend |
| Design library | View specs, register from a golden image, JSON import and export |
| Simulator | Live inspected stream with p-chart and drift alert |
| Model and data | EDA figures, evaluation, model cards, datasheet, policy |
| Settings | Edit `policy.yaml` with validation |

## What is broken or missing

1. **The final evaluation was never run.** `results/` has no E1 to E9 files, and `reports/results.md`, `results/runs/` and
   `paper/tables/` do not exist. There are no test-split numbers and no confusion matrices, only validation and
   training results. `docs/TRACEABILITY.md` still ticks these files as done, which is wrong.
2. **The anomaly stage is not offline on a fresh clone.** PatchCore downloads ResNet-18 weights at run time. Without a
   network it logs a warning and inspects without the anomaly map. The tests still pass. Fix in U1: commit only the layers PatchCore uses.
3. `docs/DEMO_SCRIPT.md` is out of date. It says the missing-accent sample gives REWORK (it gives REVIEW), it
   explains the glare REVIEW with decide-twice (it comes from a count mismatch), and it still contains the unfilled marker `MEASURED_TIMES_TABLE`.
4. `results/eda_standard.json` stores 23 absolute Windows paths that include a personal folder name. The API will use only the file names.
5. Small GUI faults: the Batch page opens on an empty demo batch; the top-defect KPI is cut off; the sidebar says
   "synthetic" beside simulated-demo data; badge contrast is too low (D74).
6. `PROGRESS.md` lists phases 8 to 10 as not started, although most of their code is committed.
7. `data/designs/` is not committed, so a fresh clone needs `synth --quick` before anything opens. `demo start` must handle this.

## What the pipeline really returns on the sample cases (synthetic, HALO-01)

| Sample | Intended by the generator | Real decision | Use |
|---|---|---|---|
| Defect-free | PASS | PASS | Tour step 2 |
| Missing centre stone | REWORK | REWORK, quality 10, 12 of 13 stones | Tour step 3 |
| Missing accent stone | REWORK | REVIEW: REWORK if the doubt counts, PASS if not | Tour steps 4 and 5 |
| Misaligned centre | REWORK | REWORK | Gallery |
| Wrong colour | REWORK | REWORK | Gallery |
| Harsh glare | PASS | REVIEW, from a count mismatch | Gallery |
| Missing centre + bent prong | REJECT | REWORK | Gallery, a known miss |
| Dent | REWORK | PASS | Gallery, a known miss |
| Scratch | PASS (minor) | PASS, scratch not found | Gallery |
| All stones missing | REWORK | REWORK, but still counts 7 stones as found | Gallery |

I ran the same 10 cases on 8 designs. None of the 80 runs returned REJECT. Use HALO-01 for the tour: the defect-free
sample is sent to REVIEW on SOL-01, NAVR-01, TENN-01 and ETER-01, and to REWORK on CLUS-01.

## Conflicts between the brief and CLAUDE.md or the spec

| Conflict | Proposal |
|---|---|
| The brief says `results/` holds every metric; the final evaluation is missing | Show validation results, labelled as validation, and "not yet measured" for the rest. The team decides before U5 whether to run it once on the current models or after optional phase M |
| The spec's GUI is Streamlit; the brief adds React and FastAPI | Follow the brief, keep Streamlit working, record each dependency |
| CLAUDE.md says to continue between phases; the brief says to stop | Follow the brief |
| The brief lists Verify before Anomaly; the code runs Anomaly first | Show the order that really runs |
| "Preprocess" has no timing of its own (it is counted inside detection) and stages are not reported live | Add an optional progress callback and timer that change no result, with a test that proves it |
| `.gitignore` excludes `dist/` and `data/*`, but the brief wants `web/dist` and `data/demo_cases` committed | Add two exceptions |
| Committed demo weights must stay at or below 50 MB (32 MB now); full ResNet-18 is 47 MB | Commit only the layers in use, about 11 MB |
| An 8 to 10 minute demo script exists; the brief wants 5 minutes | Keep the old one as the Streamlit fallback script and write a new one |
| "R resets the demo" against a 56 s seeding time | Restore a saved copy of the seeded database |
