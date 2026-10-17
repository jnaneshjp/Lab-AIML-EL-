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
