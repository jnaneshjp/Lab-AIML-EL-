# PROGRESS — JewelInspect

Last updated: 2026-10-17 (Phase 0 done; Phase 1 in progress)

## Phases
- [x] Phase 0 — Foundations [W1] (2026-10-17)
- [ ] Phase 1 — Design specs + JewelSynth [W1–2]
- [ ] Phase 2 — Walking skeleton [W2]
- [ ] Phase 3 — Real-data tooling [by W3]
- [ ] Phase 4 — Cleansing, preprocessing, registration, features [W6–7]
- [ ] Phase 5 — EDA [W6–7]
- [ ] Phase 6 — Models [W8–10]
- [ ] Phase 7 — Inspection engine [W11–12]
- [ ] Phase 8 — Evaluation [W11–12 build; W15–16 final]
- [ ] Phase 9 — Full GUI, database, analytics, simulator, reports [W13–14]
- [ ] Phase 10 — Hardening, docs, paper, demo [W15–16]
- [ ] Phase R — Real-data integration [from W5; repeat as data grows] (blocked: no real photos yet)

## Done
### Phase 0 (2026-10-17)
- Git repo, `.gitignore`, `.venv` (Python 3.12.10), pinned `requirements.txt` (+ `requirements-lock.txt`).
- Package `jewelinspect` (src layout), Typer CLI with all command groups (later phases are stubs that
  say which phase implements them), `config.py` (paths, YAML, config hash, seeds), `schemas.py`
  (all pydantic contracts + validated Policy), `policy.py`, logging, `env` command.
- `configs/default.yaml`, `configs/policy.yaml` (spec initial values, marked as assumptions).
- Docs: PROJECT_SPEC (verbatim prompt), PROJECT_SPEC_DETAILED, SYNOPSIS, DECISIONS, VIVA_NOTES,
  TRACEABILITY stubs; `reports/environment.md`.
- Checks run: fresh venv install from requirements.txt → exit 0 in 878 s (logs/fresh_install_phase0.log);
  `python -m jewelinspect --help` OK; 9 tests pass; ruff clean.

## Next
Phase 1 — design specs + JewelSynth.

## Known issues
- OpenCV 5.0 is incompatible with the spec (no AKAZE); pinned 4.14.0.94 (DECISIONS D6).
- The repo sits in a OneDrive-synced folder (DECISIONS D9).
- Only ~1.4 GB RAM was free when measured; heavy training may need other apps closed.

## What the team must still provide
- Real photos of imitation CZ/AD pieces + defect log + annotations (Phase R).
- Optional: a Colab `--full` training run; a jeweller's review of `configs/policy.yaml`.
