# Annotation guide — StoneSet-Real

Labels are what the models learn from and what the test set measures, so they must be consistent.
Tool: **Label Studio** (free, runs locally: `pip install label-studio` in a *separate* venv, then
`label-studio start`). Config: `tools/labelstudio_config.xml`.

## 1. Project setup
1. Create a project, paste `tools/labelstudio_config.xml` into *Labeling Interface → Code*.
2. Import the session's photos.
3. Import pre-labels as **predictions** so you correct instead of drawing from scratch:
   - spec-driven (design-aware): `python -m jewelinspect data prelabel --design <id> --images <session folder> --defect-log data/real/defect_log.csv --mode spec`
   - model-assisted (detector): same command with `--mode model`.
   Import the resulting JSON (`data/real/annotations/prelabel_*.json`) via *Import*.
4. Record the time spent per image for a sample of images (we report the time saved by pre-labelling).

## 2. What to box (4 classes)

| Class | Box | Do NOT box |
|---|---|---|
| `stone` | The visible girdle outline of every stone that is present, including glare-washed or dark-looking stones. Tight box around the outline (not the prongs). | Reflections of stones on metal. |
| `empty_setting` | The seat (cup) of every stone that is missing, sized as the stone would be. | Shadows that are not a seat. |
| `prong_defect` | A box around a missing, bent, short or lifted prong (where it is, or where it should be). | Normal prongs. |
| `scratch` | A box enclosing the visible scratch on metal. | Dents, pits, stains, porosity — **leave unlabelled** (they test the one-class anomaly model). |

## 3. Per-box attributes (stone and empty_setting boxes)
- **slot id**: the design spec's id (e.g. `H05`). Use the Design library page overlay to read ids. If unsure, leave empty.
- **slot status**: `ok`, `missing`, `misaligned` (beyond tolerance), `tilted`, `wrong_stone`, `prong_defect`, or
  `unverified` (you cannot tell from the photo). The defect log is the ground truth for what was done to the piece;
  if the photo does not show it clearly (e.g. glare), choose `unverified` and add a note.

## 4. Per-image attributes
- **image decision**: what the policy (docs/POLICY.md) says for this piece state: PASS / REVIEW / REWORK / REJECT.
  Decide from the defect log + the policy table, not from how the photo looks.
- **notes**: glare, blur, piece partly out of frame, anything unusual.

## 5. Rules for consistency
- Zoom in. Boxes must touch the stone outline within ~1–2 px.
- One box per stone; never merge neighbouring stones.
- Tilted views (V2/V3): box the visible (elliptical) outline.
- A stone is "misaligned" only if it is clearly off-centre in its seat (beyond tolerance); small variation is `ok`.
- A still photo cannot prove a stone is *loose*; label only what is visible (tilt, shift, gaps).

## 6. Double annotation (quality check)
Two team members independently annotate the **same 10%** of images (pick whole pieces, all their photos).
Export both projects as JSON and compute agreement:

```python
from jewelinspect.data.importers import read_labelstudio
from jewelinspect.data.agreement import box_f1, status_kappa
a, b = read_labelstudio("annotator_A.json"), read_labelstudio("annotator_B.json")
print(box_f1(a, b), status_kappa(a, b))
```

Report IoU-matched F1 (boxes) and Cohen's κ (slot status) in `docs/DATASHEET.md` — the real values, whatever
they are. Discuss disagreements and update this guide.

## 7. Export
Export as **JSON** (Label Studio format) to `data/real/annotations/`. Then
`python -m jewelinspect data import --src data/real/annotations/<export>.json --format labelstudio`.
COCO and YOLO exports are also supported (`--format coco|yolo`).
