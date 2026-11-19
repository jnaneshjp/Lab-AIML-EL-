# Inspection policy — assumptions and reasoning

The policy turns findings into a decision. It lives in `configs/policy.yaml` (rule 7: *policy is
configuration*) and is validated by `schemas.Policy`. **Every value is an assumption**: the initial values come
from the project specification (§7), some uncertainty thresholds are tuned on the *validation* split by
`python -m jewelinspect calibrate`, and none has yet been reviewed by a practising jeweller. The team should
ask one (PROGRESS.md, "what the team must provide").

## 1. Severity of one defect

```
severity = clip(base[type] × role_weight[role] × zone_weight[zone] × extent, 0, 1)
```

| Parameter | Values | Reasoning (assumption) |
|---|---|---|
| `base` | missing 0.9, wrong 0.8, misaligned 0.8, prong 0.7, tilted 0.7, scratch 0.6, surface anomaly 0.5 | A missing stone is the most visible and costly defect; a scratch can be polished away. |
| `role_weight` | centre 1.0, side 0.75, accent 0.55 | The centre stone is the most valuable and most looked-at; accents are small. Defects without a stone (scratch, surface anomaly) use 1.0. Prong defects use the weight of the stone they hold (DECISIONS D17). |
| `zone_weight` | centre_setting 1.0, setting 0.8, metal_front 0.6, metal_edge 0.4 | Damage near the centre setting threatens the main stone; the metal edge is rarely seen. |
| `extent` | misalignment: offset_norm ÷ (2 × tolerance), max 1; scratch: length ÷ `scratch_ref_length`; surface anomaly: area ÷ `anomaly_ref_area`; missing/wrong: 1; tilted/prong: 1 (D16) | Larger deviations matter more; a still image gives no reliable extent for tilt or prong damage. |
| `levels` | minor < 0.3 ≤ major < 0.7 ≤ critical | With these values: missing accent = major, missing centre = critical, short scratch = minor (tested in `tests/test_severity.py`). |

Quality score: `100 × Π(1 − severity_i)` — every defect multiplies the remaining quality down.

## 2. Decision rules

1. **REJECT** if any defect is non-reworkable (configured combinations, e.g. a missing *centre* stone plus a
   prong defect on the same slot = damaged seat), or there are ≥ `max_critical_before_reject` (3) critical defects.
2. **REWORK** if any defect is major or critical, or the quality score < `pass_min_quality` (80).
3. **PASS** otherwise; minor findings are listed as notes.

## 3. Decision-relevant uncertainty → REVIEW

Each doubtful finding (borderline offset within ±`geometry_band` of the tolerance, detector confidence in
`det_conf_band`, small stage-2 margin, glare over a slot, anomaly score just above threshold within
`anomaly_band`) is marked *uncertain*. The decision is computed twice — uncertain findings counted as defects,
and not counted. **If the two decisions differ, the piece goes to REVIEW**; if they agree, the doubt is only a
note. Global triggers always force REVIEW: unusable image (blank, very blurry, over-exposed, out of frame, two
pieces), unreliable registration (residual, inlier ratio, silhouette IoU), many unassigned detections (wrong
design?), or a large count mismatch.

## 4. Costs (for the cost-weighted error, E6)

| Truth → decision | Cost | Reasoning |
|---|---|---|
| defective → PASS (escape) | 10 | A defective piece reaches a customer. |
| good → REJECT | 5 | A sellable piece is scrapped. |
| good → REWORK | 1 | A setter's time. |
| needs REJECT → REWORK | 2 | Wasted rework on a piece that is scrapped later. |
| any → REVIEW | 0.5 | An inspector's time. |

## 5. Calibration

`calibrate` searches `geometry_band`, `det_conf_band`, `stage2_margin_min` and `anomaly_band` on the validation
split, keeps the setting with the lowest review rate whose escape rate is ≤ `escape_target` (1%), and writes it to
the `calibrated:` block of `configs/policy.yaml` (with the date, data source and split) as *overrides*; the
hand-written values above remain visible as the documented assumptions. If no setting meets the target, the block
says so and keeps the lowest escape rate. The full grid is in `results/calibration_val.json`.

## 6. Ground truth on synthetic data

The synthetic ground-truth decision is this same policy applied to the *injected* defects. Decision metrics on
synthetic data therefore measure how detection errors propagate into decisions, not whether the policy itself is
right. For real data the team assigns ground-truth decisions using this policy.
