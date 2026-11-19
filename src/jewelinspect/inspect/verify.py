"""Slot verification: compare what we see with what the design says (O4, Gap 3).

For every slot in the spec:
1. project its centre and diameter into the photo with the registration homography;
2. Hungarian-match projected slots to detected stones / empty seats (cost = distance ÷ diameter,
   with a gate so far-away detections are never forced onto a slot);
3. decide the status:
   - matched to an ``empty_setting`` box → **missing** (confirmed);
   - matched to a stone → check offset (misaligned), size and colour (wrong_stone);
   - not matched → ask the second opinion (stage-2 classifier, or the dark-seat heuristic when no
     classifier is loaded): if it says "empty" → **missing**, otherwise **unverified** (we did not see
     a stone, but we have no proof it is missing — an *uncertain* finding).
4. Count check: expected vs found, and detections that match no slot are reported as *extra*.

Uncertainty is attached per slot so the decision stage can ask "would this doubt change the outcome?".
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import cv2
import numpy as np

from jewelinspect.preprocess.color import bgr_to_lab_float, delta_e, hex_to_lab
from jewelinspect.preprocess.glare import glare_fraction_in_disc
from jewelinspect.preprocess.register import apply_h, local_scale, match_slots
from jewelinspect.schemas import DesignSpec, Detection, Policy, SlotVerdict, StoneObservation
from jewelinspect.synth.geometry import stone_outline


@dataclass
class SlotContext:
    """Per-slot measurements reused by stage-2, features and the GUI."""

    slot_id: str
    xy: tuple[float, float]
    diameter: float
    det_index: int | None
    glare_frac: float
    dark_frac: float
    lab_mean: tuple[float, float, float] | None


def chroma_de(lab: np.ndarray, ref: np.ndarray) -> float:
    """CIEDE2000 at equal lightness: lighting and facet sparkle change a stone's lightness, its colour identity
    lives in a*/b* (see results/colour_tolerance_train.json)."""
    m = np.array(lab, dtype=np.float64, copy=True)
    m[0] = ref[0]
    return delta_e(m, ref)


def disc_lab_mean(lab: np.ndarray, cx: float, cy: float, r: float) -> np.ndarray | None:
    h, w = lab.shape[:2]
    R = int(math.ceil(r))
    x0, x1, y0, y1 = max(0, int(cx) - R), min(w, int(cx) + R + 1), max(0, int(cy) - R), min(h, int(cy) + R + 1)
    if x1 <= x0 or y1 <= y0:
        return None
    yy, xx = np.mgrid[y0:y1, x0:x1]
    m = (xx - cx) ** 2 + (yy - cy) ** 2 <= r * r
    if not m.any():
        return None
    return lab[y0:y1, x0:x1][m].mean(axis=0)


_CF_CACHE: dict[tuple[str, float], float] = {}


def circle_fit_factor(shape: str, aspect: float) -> float:
    """Median outline radius × 2 ÷ spec diameter: what a circle fit 'sees' for this cut (1.0 for round).

    A princess (square) of side a has a median radius of about 0.54·a, an oval less than half its
    length, so their circle-fit diameter differs from the spec 'diameter' by a fixed, known factor."""
    key = (shape, round(aspect, 3))
    if key not in _CF_CACHE:
        pts = stone_outline(shape, 0.0, 0.0, 1.0, aspect, 0.0, n=96)
        ang = np.arctan2(pts[:, 1], pts[:, 0])
        rad = np.hypot(pts[:, 0], pts[:, 1])
        grid = np.linspace(-np.pi, np.pi, 32, endpoint=False)
        r_at = [rad[np.argmin(np.abs((ang - g + np.pi) % (2 * np.pi) - np.pi))] for g in grid]
        _CF_CACHE[key] = float(2 * np.median(r_at))
    return _CF_CACHE[key]


def dark_seat_fraction(gray: np.ndarray, cx: float, cy: float, r: float) -> float:
    """Share of the slot interior that is much darker than the metal ring around it (empty-seat cue)."""
    from jewelinspect.models.classical import seat_emptiness

    return seat_emptiness(gray.astype(np.float32) / 255.0, cx, cy, r)[1]


def looks_empty(gray: np.ndarray, cx: float, cy: float, r: float) -> bool:
    """Dark-seat heuristic (second opinion when no stage-2 model is loaded)."""
    from jewelinspect.models.classical import seat_emptiness

    return seat_emptiness(gray.astype(np.float32) / 255.0, cx, cy, r)[0]


def slot_feature_rows(img, lab, gray, glare, spec: DesignSpec, proj: np.ndarray, dproj: np.ndarray,
                      stones: list[Detection], match: dict, ref_for, asp_ref: dict, size_bias: float,
                      spec_labs: dict) -> list[dict]:
    """Feature dict per slot: geometry of the matched box + appearance where the stone is (or should be)
    + layout. Unmatched slots are described at their projected position."""
    from jewelinspect.features.stone import appearance_features, geometry_features, layout_features

    rows = []
    obs_xy = np.zeros((len(spec.slots), 2))
    matched = np.zeros(len(spec.slots), bool)
    for j, s in enumerate(spec.slots):
        det = stones[match[j][0]] if j in match else None
        if det is not None:
            ref_xy, ref_size = ref_for(j, det)
            bias = size_bias if det.cls == "stone" else 1.0
            cx, cy, r = det.centre[0], det.centre[1], 0.5 * det.diameter
            obs_xy[j] = det.centre
            matched[j] = True
        else:
            ref_xy, ref_size, bias = (float(proj[j, 0]), float(proj[j, 1])), float(dproj[j]), 1.0
            cx, cy, r = float(proj[j, 0]), float(proj[j, 1]), 0.5 * float(dproj[j])
        f = geometry_features(det, ref_xy, ref_size, float(dproj[j]), bias, asp_ref[j], s.tol_offset)
        f.update(appearance_features(img, lab, gray, glare, cx, cy, r, spec_labs[s.slot_id]))
        f.update({"exp_x": float(proj[j, 0]), "exp_y": float(proj[j, 1]), "exp_diameter": float(dproj[j])})
        rows.append(f)
    for f, lay in zip(rows, layout_features(obs_xy, matched, proj, dproj)):
        f.update(lay)
    return rows


def verify_slots(img: np.ndarray, spec: DesignSpec, H: np.ndarray, dets: list[Detection], policy: Policy,
                 glare: np.ndarray, stage2=None, preprocess_cfg: dict | None = None,
                 norm_img: np.ndarray | None = None, cache: dict | None = None
                 ) -> tuple[list[SlotVerdict], list[Detection], list[SlotContext]]:
    """Return (slot verdicts, extra detections, per-slot context).

    ``cache`` (optional): a dict kept between calls on the SAME image and registration. Colour conversions and the
    per-slot features do not depend on the policy's uncertainty knobs, so a policy re-run (calibration) reuses them."""
    ver = policy.verification
    unc = policy.uncertainty
    cache = cache if cache is not None else {}
    if "gray" not in cache:
        cache["gray"] = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        cache["lab"] = bgr_to_lab_float(norm_img if norm_img is not None else img)
    gray, lab = cache["gray"], cache["lab"]
    slots_xy = np.array([(s.x, s.y) for s in spec.slots], np.float64)
    slots_d = np.array([s.diameter for s in spec.slots], np.float64)
    proj = apply_h(H, slots_xy)
    dproj = slots_d * local_scale(H, slots_xy)
    stones = [d for d in dets if d.cls in ("stone", "empty_setting")]
    det_xy = np.array([d.centre for d in stones], np.float64).reshape(-1, 2)
    det_d = np.array([d.diameter for d in stones], np.float64)
    # Reference geometry per slot, measured the same way each detector measures:
    # boxes (YOLO) → box of the projected spec outline; circle fits (classical) → circle-fit equivalent.
    box_ref, cf_ref, asp_ref = {}, {}, {}
    for j, s in enumerate(spec.slots):
        poly = apply_h(H, stone_outline(s.shape, s.x, s.y, s.diameter, s.aspect, s.angle))
        x0, y0 = poly.min(axis=0)
        x1, y1 = poly.max(axis=0)
        box_ref[j] = (((x0 + x1) / 2, (y0 + y1) / 2), max(x1 - x0, y1 - y0))
        asp_ref[j] = float(min(x1 - x0, y1 - y0) / max(x1 - x0, y1 - y0, 1e-6))
        cf_ref[j] = (tuple(proj[j]), dproj[j] * circle_fit_factor(s.shape, s.aspect))

    def ref_for(j: int, det: Detection) -> tuple[tuple[float, float], float]:
        return cf_ref[j] if det.source == "classical" else box_ref[j]

    si, di, cost = match_slots(H, slots_xy, slots_d, det_xy, ver.match_gate, det_d)
    match = {int(s): (int(d), float(c)) for s, d, c in zip(si, di, cost)}
    # Size self-calibration: every detector measures diameters with some systematic bias (boxes a bit
    # tight or loose). Stones of one piece share that bias, so we divide each stone's ratio by the median
    # ratio of all matched stones in this photo. A wrong-size stone still stands out from its peers.
    raw_ratio = {j: stones[d_i].diameter / ref_for(j, stones[d_i])[1] for j, (d_i, _) in match.items()
                 if stones[d_i].cls == "stone"}
    size_bias = float(np.median(list(raw_ratio.values()))) if len(raw_ratio) >= 3 else 1.0
    spec_labs = {s.slot_id: hex_to_lab(s.colour) for s in spec.slots}
    distinct_colours = len({s.colour for s in spec.slots}) > 1
    lo, hi = unc.det_conf_band
    # Per-slot features (S2), computed by the same code as stone_features.csv, so stage-2 sees exactly
    # what it was trained on.
    fkey = ("feats", ver.match_gate)  # features depend on the matching, i.e. on the gate only
    if fkey not in cache:
        cache[fkey] = slot_feature_rows(img, lab, gray, glare, spec, proj, dproj, stones, match, ref_for, asp_ref,
                                        size_bias, spec_labs)
    feats = cache[fkey]
    verdicts: list[SlotVerdict] = []
    contexts: list[SlotContext] = []
    for j, s in enumerate(spec.slots):
        px, py = float(proj[j, 0]), float(proj[j, 1])
        dexp = float(dproj[j])
        gfrac = glare_fraction_in_disc(glare, px, py, 0.5 * dexp)
        dark = dark_seat_fraction(gray, px, py, 0.5 * dexp)
        reasons: list[str] = []
        conf: dict[str, float] = {}
        uncertain = False
        alt = None
        obs = None
        offset_norm = diam_ratio = de = None
        lab_mean = None
        s2 = stage2.predict_slot(img, (px, py), dexp, s, features=feats[j]) if stage2 is not None else None
        if s2:
            conf["classifier"] = float(max(s2.values()))
        if j in match:
            d_i, c = match[j]
            det = stones[d_i]
            conf["detector"] = det.conf
            obs = StoneObservation(slot_id=s.slot_id, cls=det.cls, bbox=det.bbox, centre=det.centre,
                                   diameter=det.diameter, confidence=det.conf,
                                   source="classical" if det.source == "classical" else "detector")
            if det.cls == "empty_setting":
                status = "missing"
                reasons.append(f"empty setting detected (conf {det.conf:.2f})")
            else:
                status = "ok"
                (rx, ry), rsize = ref_for(j, det)
                offset_norm = float(math.hypot(det.centre[0] - rx, det.centre[1] - ry) / dexp)
                diam_ratio = float(det.diameter / rsize / size_bias)
                glary = glare_fraction_in_disc(glare, det.centre[0], det.centre[1], 0.5 * det.diameter)                     > unc.glare_in_slot_measure_max
                m = disc_lab_mean(lab, det.centre[0], det.centre[1], 0.3 * det.diameter)
                if m is not None:
                    lab_mean = m
                    de = chroma_de(m, spec_labs[s.slot_id])  # colour identity: chromaticity, not lightness
                band = unc.geometry_band
                # Detector says "stone" but the seat looks empty (dark cup + black culet): an empty seat or a dark
                # reflection that mimics one (hard negative). A confident detector makes it a doubt (→ REVIEW only
                # if it matters); a weak one is overruled.
                if looks_empty(gray, det.centre[0], det.centre[1], 0.5 * det.diameter):
                    reasons.append(f"stone box (conf {det.conf:.2f}) on a seat that looks empty")
                    if det.conf >= hi:
                        uncertain, alt = True, "missing"
                    else:
                        status = "missing"
                if status == "missing":
                    pass  # an empty seat has no offset, size or colour to check
                elif offset_norm > s.tol_offset:
                    status = "misaligned"
                    reasons.append(f"offset {offset_norm:.2f}×d > tol {s.tol_offset:.2f}")
                    if offset_norm < s.tol_offset * (1 + band):
                        uncertain, alt = True, "ok"
                elif offset_norm > s.tol_offset * (1 - band):
                    uncertain, alt = True, "misaligned"
                    reasons.append(f"offset {offset_norm:.2f}×d near tol {s.tol_offset:.2f}")
                if abs(diam_ratio - 1) > s.tol_size and status == "ok":
                    status = "wrong_stone"
                    reasons.append(f"diameter ratio {diam_ratio:.2f} outside 1±{s.tol_size:.2f}")
                    if abs(diam_ratio - 1) < s.tol_size * (1 + band) or glary:
                        uncertain, alt = True, "ok"
                        if glary:
                            reasons.append("size measured under glare")
                if de is not None and status == "ok":
                    tol_c = ver.colour_de_tol_by_colour.get(s.colour_name, ver.colour_de_tol)
                    wrong_colour = de > tol_c
                    # rank check (multi-colour designs): another slot's spec colour is clearly closer — only when the
                    # stone is also well away from its own spec colour (natural variation is not a swap)
                    if ver.colour_rank_check and distinct_colours and de > 0.75 * tol_c:
                        others = [chroma_de(lab_mean, spec_labs[o.slot_id]) for o in spec.slots
                                  if o.colour != s.colour]
                        if others and min(others) + ver.colour_rank_margin < de:
                            wrong_colour = True
                    if wrong_colour:
                        status = "wrong_stone"
                        reasons.append(f"colour ΔE2000 (chromaticity) {de:.1f} vs spec {s.colour_name}")
                        if glary:
                            uncertain, alt = True, "ok"
                            reasons.append("colour measured under glare")
                if lo <= det.conf < hi:
                    uncertain = True
                    alt = alt or ("missing" if status == "ok" else "ok")
                    reasons.append(f"detector confidence {det.conf:.2f} in ambiguous band")
        else:
            # Nothing matched: get a second opinion before calling the stone missing.
            says_empty = False
            if s2:
                says_empty = s2.get("empty", 0.0) >= ver.stage2_min_prob
                reasons.append(f"stage-2 P(empty)={s2.get('empty', 0.0):.2f}")
            else:
                says_empty = looks_empty(gray, px, py, 0.5 * dexp)
                reasons.append(f"dark-seat heuristic: dark fraction {dark:.2f}, empty={says_empty}")
            if says_empty:
                status = "missing"
                reasons.insert(0, "no stone matched; second opinion says empty")
            else:
                status = "unverified"
                uncertain, alt = True, "missing"
                reasons.insert(0, "no stone matched and no confirmation of an empty seat")
        # stage-2 can add tilt / prong findings and disagree with geometry
        if s2 and status in ("ok", "misaligned", "wrong_stone"):
            top = max(s2, key=s2.get)
            p_top = s2[top]
            ordered = sorted(s2.values(), reverse=True)
            margin = ordered[0] - (ordered[1] if len(ordered) > 1 else 0.0)
            if top in ("tilted", "prong_defect") and p_top >= ver.stage2_min_prob and status == "ok":
                status = top
                reasons.append(f"stage-2 says {top} (p={p_top:.2f})")
            elif top == "empty" and p_top >= ver.stage2_min_prob:
                uncertain, alt = True, "missing"
                reasons.append(f"geometry sees a stone but stage-2 says empty (p={p_top:.2f})")
            if margin < unc.stage2_margin_min and top != "ok":
                uncertain = True
                alt = alt or ("missing" if top == "empty" else top)  # stage-2 label "empty" = slot status "missing"
                reasons.append(f"stage-2 margin {margin:.2f} is small")
        if obs is not None and obs.cls == "stone":
            # a stone was found: glare matters if it covers the stone itself (appearance unreliable)
            g_stone = glare_fraction_in_disc(glare, obs.centre[0], obs.centre[1], 0.5 * obs.diameter)
            if g_stone > unc.glare_in_slot_max:
                uncertain = True
                alt = alt or ("missing" if status == "ok" else "ok")
                reasons.append(f"glare covers {g_stone:.0%} of the stone")
        elif gfrac > unc.glare_in_slot_max:
            uncertain = True  # nothing found where glare is strong: a stone could be hidden by it
            alt = alt or ("missing" if status == "ok" else "ok")
            reasons.append(f"glare covers {gfrac:.0%} of the slot")
        verdicts.append(SlotVerdict(slot_id=s.slot_id, role=s.role, status=status, expected_xy=(px, py),
                                    expected_diameter=dexp, observed=obs, offset_norm=offset_norm,
                                    diam_ratio=diam_ratio, delta_e=de, confidences=conf,
                                    stage2_probs=s2 or {}, uncertain=uncertain,
                                    features={k: round(float(v), 4) for k, v in feats[j].items()
                                              if isinstance(v, (int, float)) and math.isfinite(v)},
                                    uncertain_alt_status=alt if uncertain else None, reasons=reasons))
        contexts.append(SlotContext(s.slot_id, (px, py), dexp, match.get(j, (None, 0))[0], gfrac, dark,
                                    tuple(float(v) for v in lab_mean) if lab_mean is not None else None))
    used = {d for d, _ in match.values()}
    # "Extra" = a confident stone where the design has none: inside the stone layout (convex hull of the
    # projected slots, dilated by ~1 stone). Blobs elsewhere on the metal are not stones of this design.
    hull = cv2.convexHull(proj.astype(np.float32))
    margin = float(np.median(dproj))
    groups = np.unique(np.round(dproj, 1))
    extras = []
    for i, d in enumerate(stones):
        if i in used or d.cls != "stone" or d.conf < unc.extra_min_conf:
            continue
        near = np.linalg.norm(proj - np.array(d.centre), axis=1) / np.maximum(dproj, 1e-6)
        if near.min() < 0.75:
            continue  # overlaps an expected slot: a facet, sparkle or prong of that stone, not a new stone
        if not np.any((d.diameter / groups > 0.7) & (d.diameter / groups < 1.4)):
            continue  # not the size of any stone in this design
        inside = cv2.pointPolygonTest(hull, (float(d.centre[0]), float(d.centre[1])), True) if len(proj) >= 3             else -float(near.min() * margin)
        if inside >= -margin:
            extras.append(d)
    return verdicts, extras, contexts
