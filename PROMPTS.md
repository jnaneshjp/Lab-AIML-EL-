# Prompts for building JewelInspect with Claude Code

This kit has two parts:
- the `jewel-inspect/` folder, which is the project Claude Code builds in;
- this file, which is for you, the team.

Claude Code automatically reads `jewel-inspect/CLAUDE.md` in every session. That file points it to
`docs/PROJECT_SPEC.md` (the full build spec) and `docs/SYNOPSIS.md` (your approved synopsis).

## Setup (once)
1. Unzip the kit. Install Python 3.11 or 3.12 and Git.
2. Open Claude Code in the `jewel-inspect` folder.
3. Paste the **kickoff prompt** below. Read its plan, answer its questions, then reply `go`.
4. After each phase, try the result yourselves: run the app, open the reports. Ask "why" about
   anything you couldn't explain in a viva. Then paste the **continue** prompt.
5. When a conversation gets long, start a new session and paste the **resume** prompt.
   `CLAUDE.md` and `PROGRESS.md` carry the context over.

---

## 1. Kickoff (paste first)
```
Read CLAUDE.md, docs/PROJECT_SPEC.md and docs/SYNOPSIS.md completely before doing anything else.

Do not write any code yet. First reply with:
1. What we are building and how it will be judged, in at most 10 bullets.
2. My machine: OS, Python version, free disk space, CPU, whether a CUDA or Apple-silicon GPU is
   available, and whether git is installed. Run commands to check; don't guess.
3. The 8 biggest risks or ambiguities you see in the spec, each with your proposed resolution.
4. Your concrete plan for Phase 0 and Phase 1: the files you'll create, the commands you'll run,
   and how you'll prove each acceptance check.

Then wait for my "go". After that, follow the per-phase workflow in CLAUDE.md: finish one phase,
prove every acceptance check with real command output, update PROGRESS.md, commit, report, and
stop for my "continue".
```

## 2. Continue to the next phase
```
Continue with Phase <N> of docs/PROJECT_SPEC.md. Re-read that section and PROGRESS.md first.
Start by listing the phase's tasks as a checklist. Finish by actually running every acceptance
check, then update the docs, commit, and report.
```

## 3. Run several phases without stopping (once you trust the process)
```
Run Phases <N> to <M> back to back. Keep following the CLAUDE.md workflow for each phase
(checks, docs, commit), but don't wait for me between phases. Stop immediately if an acceptance
check fails, if you would need to cut scope, or if you need a decision from us.
```

## 4. Examiner check (after any phase)
```
Act as a strict external examiner for Phase <N>. From a clean state, re-run every acceptance check
and show the real output. Then list: (a) anything untested, (b) any number not traceable to
results/, (c) anything a viva examiner could attack, (d) gaps against the rubric (spec §4) and the
synopsis (spec §3). Fix what you can and record the rest in PROGRESS.md.
```

## 5. Resume in a new session
```
New session. Read CLAUDE.md, PROGRESS.md and `git log --oneline -15`, run the tests, then tell me
in 5 bullets where we are and what's next. Don't change anything until I say go.
```

## 6. Something is broken
```
This is failing: <paste the error or describe what happens>. Find the root cause before changing
code. Write a failing test that reproduces it, fix it, show the test passing, and add a line to
docs/DECISIONS.md if the fix changes behaviour.
```

## 7. Our real photos are ready (Phase R; repeat as the data grows)
```
Our real photos are in data/real/raw/<session>/, the defect log is data/real/defect_log.csv, the
piece list is data/real/pieces.csv, and the Label Studio export is in data/real/annotations/.
Run Phase R from the spec: import, validate and clean (show the cleaning report), build stone
features, update the EDA with real data and the sim-vs-real comparison, fine-tune and calibrate on
real data, and re-run evaluation including E8. Keep real and synthetic results separate
everywhere. Tell us honestly what the real results show.
```

## 8. Viva practice
```
Quiz us for the viva. Ask one question at a time about our project (data, models, metrics,
design decisions, limitations), wait for our answer, then grade it and give the ideal answer with
the file or result that supports it. Mix easy and hard questions; 15 questions in total.
```

## 9. Demo rehearsal
```
Rehearse docs/DEMO_SCRIPT.md. Reset and re-seed the demo database, check that nothing needs the
internet, and walk every step. Time each step, fix anything slow or broken, and give us a one-page
checklist for demo day.
```

## 10. Paper draft
```
Draft the paper in paper/ following §20 of the spec. Pull every number from results/ through the
generated tables. Verify every reference by web search and record the checks in
paper/REFERENCES_CHECK.md. Mark any claim without a verified source as [CITE?]. Don't add
references you haven't verified.
```

## 11. Final audit before submission
```
Final audit: run the honesty audit, the full test suite, a fresh-clone install in a new venv, and
the demo script. Check every row of docs/TRACEABILITY.md and the rubric mapping in spec §4
against real evidence. Give us a pass/fail table, then fix the fails.
```

---

## Fitting this to your synopsis timeline
You can build the software faster than this calendar. Don't skip the real-data work, though: it
is what makes Gap 1 (the dataset) a genuine contribution.

| Synopsis weeks | Claude Code phases | Your team's own work |
|---|---|---|
| 1–2 | 0, 1, 2, 3 | buy or borrow imitation CZ/AD pieces, print the ArUco tray, set up lighting and a camera stand |
| 3–5 | Phase R as batches arrive | capture photos, create controlled defects with the defect log, annotate |
| 6–7 | 4, 5 | check the cleaning and EDA outputs; learn to explain every plot |
| 8–10 | 6 | run `--full` training on Colab if you have no GPU |
| 11–12 | 7, 8 (evaluation built and run on synthetic data) | ask a jeweller or QC person to review the severity and decision policy, if you can |
| 13–14 | 9 | try the GUI as real users; collect feedback |
| 15–16 | 10, plus final evaluation runs including real data | rehearse the demo, finish the paper and slides |

**Only a few days left?** Do the minimum demo from spec §0: Phases 0–3, the core of Phases 6–7,
and the Inspect, Review, History and Design-library pages.

## Tips
- One phase per session is a good rhythm.
- Whenever it says something works, ask "show me the real output".
- If it wants to cut scope, ask what you lose, and make sure the decision is in
  `docs/DECISIONS.md`.
- Push to a private GitHub repo after every phase. It's your backup, and the Colab training
  notebook can clone from it.
- Every team member should be able to explain every module. Read `docs/VIVA_NOTES.md` as it grows.
