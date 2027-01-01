# Demo script of the old Streamlit app (fallback only)

The demo uses the web app: see `docs/DEMO_SCRIPT.md`. This page is kept for the case that the web app cannot be used.
Read every decision from the screen: the outcomes noted below were written for an earlier state of the models, and for example
*missing_accent* now gives REVIEW instead of REWORK.

**Before the demo** (once, offline): `python -m jewelinspect demo seed` (simulated-demo database) and
`streamlit run app/Home.py`. Close other heavy applications (the laptop has little free RAM). Every page shows its data
source; say "synthetic" or "simulated demo" out loud whenever a number is on screen.

The *planned talk time* is a plan for the presenter. The machine time has **not been measured yet**. To measure it, run
`python -c "from jewelinspect.store.demo_timing import time_demo; time_demo()"`, which drives each step through
Streamlit's AppTest on the laptop.

| # | Page | What to show and say | Planned talk time |
|---|---|---|---|
| 1 | Home | The problem in one sentence; the KPI tiles (inspections, first-pass yield, review rate, top defect); point at the **SIMULATED DEMO** banner — these are synthetic pieces inspected by the real pipeline, with simulated timestamps. | 0:45 |
| 2 | Inspect → sample case *missing_accent* | Run. Overlay: the empty accent slot in red with its id. Decision badge + "why" (major missing stone → REWORK), corrective action "re-set accent stone in slot …", per-stage latency. Download the PDF. | 1:30 |
| 3 | Inspect → *misaligned* | The centre stone is offset by 2× its tolerance; show offset/d in the slot table and the misalignment extent in the severity. | 0:45 |
| 4 | Inspect → *glare* | Harsh light (L3, never seen in training): glare mask toggle; the decision becomes REVIEW only because a doubtful finding would change the outcome ("decision-relevant uncertainty"). | 1:00 |
| 5 | Review queue | Pick the item, read the two hypothetical decisions, enter a reviewer name and a final decision; show the agreement/override statistics. | 1:00 |
| 6 | Batch | A demo batch: decision mix, first-pass yield, defect Pareto, per-slot defect rate; download CSV and batch PDF. | 0:45 |
| 7 | History & reinspection | Open the rework pair: before (missing accent) → after (repaired) → "resolved / remaining / new". | 0:45 |
| 8 | Analytics | Per-slot defect rate drawn on the design image ("which setter needs attention"), trend per day. | 0:45 |
| 9 | Design library | A spec over its golden image; "Register from a golden image": upload `data/designs/TENN-01/golden_L1.jpg`, the slots are proposed automatically, edit one role, preview (do not save during the demo). | 1:00 |
| 10 | Simulator (SIMULATION) | 20–40 pieces, drift at slot k after N pieces: watch the p-chart cross the upper limit and the alert that **names the slot**. | 1:00 |
| 11 | Model & data | One EDA figure, the headline table (E2 design-aware vs design-agnostic) and the honest limitations: synthetic data only, real photos pending. | 0:45 |

Planned total: about 9:15.

## If something fails during the demo

- *A page shows "No inspections yet"*: run `python -m jewelinspect demo seed` again (it replaces the demo data).
- *"No trained YOLO detector found"*: the committed demo weights are missing — `python -m jewelinspect demo export`
  on a machine with trained models, or train with `train detector --quick`.
- *The app is slow*: close the browser tabs and other apps; the first inspection loads the models (cold start).
