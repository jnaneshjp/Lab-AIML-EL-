# Capture protocol — StoneSet-Real

This is how the team photographs real pieces so the photos are consistent, can be split without
leakage, and can be labelled quickly. Everything saved here is tagged **real**.

## 1. Equipment

| Item | Notes |
|---|---|
| Camera | Phone (12 MP or more) or a webcam, on a fixed stand or tripod. Turn off digital zoom, beauty filters and HDR "auto-enhance" if possible. Lock focus and exposure (tap-and-hold on most phones). |
| Stand | Fixed height so the 128 mm tray frame fills ~80–90% of the photo width. Mark the stand position with tape. |
| Tray | Print `tools/aruco_tray_A4.pdf` (`python -m jewelinspect tools tray`) on A4 at **100% / actual size**. Measure the 50 mm scale bar with a ruler; if it is not 50 ± 0.5 mm, reprint with scaling switched off. Tape it flat; keep it clean and uncreased. |
| Lighting L1 | DIY lightbox: a cardboard box lined with white paper, or a translucent plastic box, lit from outside → soft, even light. |
| Lighting L2 | Ring light around the lens. |
| Lighting L3 | Desk lamp from one side at ~40° → harsh spot with glare. (Held out in synthetic data; we still capture it.) |
| Lighting L4 | Room light only (warm, ambient). |
| Backgrounds | The tray is the default. For extra robustness, a few captures on plain white and black cloth (no markers; record as background in notes). |
| Tools for defects | Tweezers, a needle, fine sandpaper (600+), a small flat screwdriver, blu-tack to temporarily hold a stone. |

## 2. Pieces

- Inexpensive **imitation CZ / American Diamond ("AD") pieces** from a local market — at least **6 different
  designs**, ideally **2 identical pieces** for some designs (to support the seen-design protocol).
- Prefer designs similar to our families: solitaire, three-stone, halo, cluster, Navratna-style, mango/paisley,
  tennis segment, pavé.
- **Never photograph proprietary designs without written permission.** No hallmarks, logos or people in frame.
- Give each physical piece an id `P01`, `P02`, … and record it in `data/real/pieces.csv`
  (template: `data/real/pieces_template.csv`): piece_id, design_id (or `NEW`), metal colour, shop/source,
  bought date, cost, permission (yes/no), twin_of (id of an identical piece, if any).

## 3. Design specification for each real design
Before photographing defects, register the design: take one clean, top-view (V1), L1 photo of a defect-free
piece on the tray and use the **Design library → Register from golden image** page (Phase 9) to propose slots,
then fix roles and tolerances. Save; the spec id is the piece's `design_id`.

## 4. Capture matrix
For each piece and each **state** (S0 = as bought/defect-free; S1, S2, … = after each controlled defect):

| Factor | Levels |
|---|---|
| Lighting | L1, L2, L3, L4 |
| View | V1 top (0°), V2 ~15°, V3 ~30° (tilt the camera, keep the tray in view) |
| Repeats | 2 (lift and re-place the piece between repeats) |

= 4 × 3 × 2 = **24 photos per state**. With ~6 designs × 1–2 pieces × 3–4 states this gives ~400–800 photos.
A credible real **test set** needs at least ~150 photos from pieces never used for fine-tuning.

**Placement:** piece on the centre cross, top of the design pointing towards **marker 0** (top-left).
All four markers must be visible. The capture app refuses (warns) when fewer than 3 are found.

## 5. Controlled defects (one change per new state)

| Defect | How | Record as `defect_type` |
|---|---|---|
| Missing stone | Lift one stone out with tweezers (keep it in a labelled bag) | `missing_stone` |
| Misaligned stone | Loosen prongs slightly, nudge the stone off-centre, re-press gently | `misaligned_stone` |
| Wrong stone | Swap in a stone of different size or colour (blu-tack is fine for a photo) | `wrong_stone` |
| Tilted stone | Lift one side of a stone in its seat | `tilted_stone` |
| Prong defect | Bend a prong outward or lift it with a flat screwdriver | `prong_defect` |
| Scratch | One stroke with a needle or sandpaper on the metal | `scratch` |
| Dent | Press a blunt point into the metal | `surface_anomaly` (dent) |

Do defects in an order that can be **reversed** where possible (missing → re-set), so "after rework" photos
can also be taken (`state` = next number, notes "reworked").

## 6. Defect log (`data/real/defect_log.csv`)
One row per defect present in a state (template: `data/real/defect_log_template.csv`):

```
piece_id,state_id,slot_id,defect_type,notes,photo
P03,S1,H05,missing_stone,"removed with tweezers",
P03,S2,H05,missing_stone,"still missing",
P03,S2,,scratch,"needle, lower shank",
```

`slot_id` uses the ids of the design spec (see the Design library page). Leave it empty for scratches and dents.
The defect log drives **spec-driven pre-labelling** (`python -m jewelinspect data prelabel`).

## 7. File naming
`P{piece}_S{state}_L{light}_V{view}_R{rep}.jpg`, e.g. `P03_S2_L1_V2_R1.jpg`.
The capture app (`streamlit run tools/capture_app.py`) names files automatically, increments `R` and appends
a row to `capture_metadata.csv` (time, size, SHA-256, sharpness, clipping, markers found, mm per pixel).
Save sessions under `data/real/raw/<session>/`.

## 8. Quality checks before saving (shown live in the capture app)
- ≥ 3 of 4 tray markers detected;
- sharpness (variance of the Laplacian) ≥ 60;
- clipped highlights ≤ 8% (L3 will often fail this — that is expected; save anyway and note "glare").

## 9. Safety and ethics
- Needles, sandpaper and screwdrivers: work on a mat, away from the camera lens; wash hands after sanding.
- Imitation jewellery may contain nickel or lead: do not put pieces in the mouth; wash hands.
- Only pieces we own or have permission to photograph. No personal data in photos or metadata.

## 10. After a session
1. Copy the session folder to `data/real/raw/<session>/` (it is gitignored — back it up separately).
2. Update `pieces.csv` and `defect_log.csv`.
3. Run `python -m jewelinspect data prelabel --design <id> --images data/real/raw/<session> --defect-log data/real/defect_log.csv`
   and import the JSON into Label Studio as predictions (see `docs/ANNOTATION_GUIDE.md`).
