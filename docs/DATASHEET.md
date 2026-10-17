# Datasheet — StoneSet-Real (and JewelSynth)

Format: "Datasheets for Datasets" (Gebru et al., [CITE? — verify in Phase 10]). Sections marked
**[TEAM]** can only be filled by the team after capture; do not fill them with guesses.
JewelSynth's per-version facts are generated automatically in `data/synth/<mode>/datacard.md`.

## Motivation
- **Purpose.** Evaluate design-aware inspection of *set* stones (missing, misaligned, wrong, tilted stones,
  prong defects, metal scratches) — no public dataset of stone-setting defects was found (synopsis Gap 1).
- **Creators.** Jnanesh J P, JHENKAR H N, LIKHITH (RV College of Engineering), guide Prof. Sahana D Shejwadkar.
- **Funding.** [TEAM] (e.g. self-funded purchase of imitation pieces).

## Composition
- **Instances.** Photos of imitation CZ/AD pieces on the ArUco tray, under lighting L1–L4 and views V1–V3,
  in several *states* (defect-free and after controlled defects).
- **Counts.** [TEAM] photos, [TEAM] physical pieces, [TEAM] designs, [TEAM] states. Per-split counts are
  produced by `python -m jewelinspect data validate --dataset data/real/<version>`.
- **Labels.** Boxes (stone, empty_setting, prong_defect, scratch), per-stone slot id and status, per-image
  decision; unlabelled surface anomalies (dents etc.) are deliberately not boxed.
- **Missing information.** Looseness cannot be observed in still images; only visible proxies are labelled.
- **Relationships.** Photos of the same physical piece are linked by `piece_id`; identical twins by `twin_of`.
- **Splits.** By physical piece (never by photo). Two protocols: seen-design and leave-design-out.
- **Errors / noise.** [TEAM] Inter-annotator agreement on the double-annotated 10%: box F1 = [TEAM],
  status Cohen's κ = [TEAM] (computed with `jewelinspect.data.agreement`).
- **Confidential / personal data.** None: no people, no hallmarks, no proprietary designs without permission.

## Collection process
- **How.** `tools/capture_app.py` following `docs/CAPTURE_PROTOCOL.md`; metadata CSV with SHA-256 per photo.
- **Who / when.** [TEAM] names and dates (weeks 3–5 of the synopsis timeline).
- **Equipment.** [TEAM] camera model, stand, lights.
- **Defects.** Created deliberately with tweezers, needle, sandpaper; logged in `data/real/defect_log.csv`.

## Preprocessing / cleaning / labelling
- Cleaning: `python -m jewelinspect data clean` (report in `reports/cleaning_report.md`).
- Labelling: Label Studio with spec-driven and model-assisted pre-labels (`docs/ANNOTATION_GUIDE.md`);
  raw photos are kept unchanged in `data/real/raw/`.

## Uses
- Intended: research and teaching on visual QC of stone-set jewellery; evaluating JewelInspect.
- Not intended: grading real diamonds, valuing jewellery, certifying products.
- Risks: imitation stones and lab lighting differ from production; results may not transfer to fine jewellery.

## Distribution
- [TEAM] decide whether to publish (e.g. on Zenodo with a CC BY-NC licence). Pieces must be ones we own.

## Maintenance
- [TEAM] contact person. Versions are identified by the manifest hash; errata go in `docs/DECISIONS.md`.

## JewelSynth (synthetic companion)
Procedurally rendered, exact ground truth, 10 designs (2 held out), 5 lighting presets (L3 held out), tilt
0–30°, hard negatives and unlabelled anomalies. Facts per version: `data/synth/<mode>/datacard.md`.
Always reported separately from real data and labelled **synthetic**.
