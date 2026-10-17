"""Render one capture of a piece instance, with exact labels and masks.

Pipeline for one image (all at 2× the output size, then downsampled):
1. Draw the piece in a crop of the *design plane*: shaded metal → surface defects → empty seats →
   stones → prongs (on top, they grip the stone) → glare blobs (L3).
2. Warp the piece (premultiplied colour + alpha) and the background with the same camera
   homography, add a soft cast shadow, composite.
3. Camera effects (blur, exposure, white balance, noise), downsample with INTER_AREA, encode JPEG.
4. Labels come from transforming the *same* polygons with the *same* homography, so boxes and
   pixels always agree.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from functools import lru_cache

import cv2
import numpy as np

from jewelinspect.designs.families import Family, get_family
from jewelinspect.designs.zones import draw_prim, metal_mask, zone_mask
from jewelinspect.schemas import DesignSpec
from jewelinspect.synth import render_stone as rs
from jewelinspect.synth.backgrounds import background_render
from jewelinspect.synth.camera import (
    CameraParams,
    apply_optics,
    apply_sensor,
    design_to_render,
    render_to_output,
)
from jewelinspect.synth.geometry import apply_h, bbox_of, bezier, local_scale, stone_outline
from jewelinspect.synth.pieces import MASK_CODES, Piece
from jewelinspect.synth.render_metal import (
    brushed_texture,
    height_from_mask,
    hex_to_bgr,
    light_vectors,
    shade,
)


@dataclass
class Capture:
    image_id: str
    lighting_id: str
    background: str
    bg_variant: int
    camera: CameraParams
    hard_negatives: dict[str, str] = field(default_factory=dict)  # slot_id -> glare_washout | dark_reflection


@dataclass
class RenderOutput:
    image: np.ndarray  # uint8 BGR, output size (before JPEG)
    mask: np.ndarray  # uint8 defect codes, output size
    H: np.ndarray  # design frame → output image
    labels: list[dict]
    slots: list[dict]
    surface: list[dict]
    light_az_deg: float


@lru_cache(maxsize=32)
def design_assets(design_id: str) -> tuple[np.ndarray, np.ndarray, tuple[float, float, float, float]]:
    """Canonical metal mask, zone mask and content bbox for a design (cached)."""
    fam = get_family(design_id)
    m = metal_mask(fam.metal_prims)
    z = zone_mask(fam.slots, m)
    ys, xs = np.nonzero(m)
    pts = np.array([(s.x, s.y) for s in fam.slots])
    r = max(s.diameter for s in fam.slots)
    x0 = min(xs.min(), pts[:, 0].min() - r)
    y0 = min(ys.min(), pts[:, 1].min() - r)
    x1 = max(xs.max(), pts[:, 0].max() + r)
    y1 = max(ys.max(), pts[:, 1].max() + r)
    return m, z, (float(x0), float(y0), float(x1), float(y1))


def _blob_poly(cx: float, cy: float, r: float, seed: int, n: int = 24) -> np.ndarray:
    rng = np.random.default_rng(seed)
    ang = np.linspace(0, 2 * np.pi, n, endpoint=False)
    rad = r * (1 + 0.35 * np.convolve(np.r_[rng.uniform(-1, 1, n), rng.uniform(-1, 1, 3)], np.ones(3) / 3, "valid")[:n])
    return np.stack([cx + rad * np.cos(ang), cy + rad * np.sin(ang)], 1)


def _lighting_stone_params(light: dict) -> tuple[float, float]:
    contrast = 0.55 + 0.5 * min(float(light["specular"]), 1.3)
    brightness = float(light["ambient"]) + 0.75 * float(light["diffuse"])
    return contrast, brightness


def render_capture(fam: Family, spec: DesignSpec, piece: Piece, cap: Capture, light: dict, image_size: int,
                   supersample: int, rng: np.random.Generator, metals_cfg: dict) -> RenderOutput:
    S_out = int(image_size)
    s = int(supersample)
    S_r = S_out * s
    k = S_r / float(spec.canonical_size)
    H_d2r = design_to_render(cap.camera, S_r)
    D = render_to_output(s)
    H_d2o = D @ H_d2r

    canon_metal, zmask, (bx0, by0, bx1, by1) = design_assets(spec.design_id)
    margin = 30.0
    x0, y0 = math.floor(bx0 - margin), math.floor(by0 - margin)
    w_c = int(math.ceil((bx1 - bx0 + 2 * margin) * k))
    h_c = int(math.ceil((by1 - by0 + 2 * margin) * k))
    off = (-x0 * k, -y0 * k)

    def to_c(pts) -> np.ndarray:  # design → crop px
        return (np.asarray(pts, dtype=np.float64) - np.array([x0, y0])) * k

    T_dc = np.array([[k, 0, -x0 * k], [0, k, -y0 * k], [0, 0, 1]], dtype=np.float64)
    H_c2r = H_d2r @ np.linalg.inv(T_dc)

    lights = light_vectors(light["lights"], rng)
    light_az = math.atan2(float(lights[0][0][1]), float(lights[0][0][0]))
    metal_info = metals_cfg[piece.metal]
    albedo = hex_to_bgr(metal_info["albedo"])
    spec_tint = hex_to_bgr(metal_info["spec_tint"])

    # ---------------- metal body ----------------
    m8 = np.zeros((h_c, w_c), np.uint8)
    for prim in fam.metal_prims:
        draw_prim(m8, prim, scale=k, offset=off)
    malpha = m8.astype(np.float32) / 255.0
    edge_px = 14.0 * k
    dome, dist = height_from_mask(malpha, edge_px)
    h_px = dome * edge_px * 0.8
    rim = np.zeros_like(malpha)
    for sl in spec.slots:
        c = to_c([(sl.x, sl.y)])[0]
        d = sl.diameter * k
        outer = 0.68 if sl.prong_count == 0 else 0.60
        rs.circle(rim, c, d * (0.5 + outer) / 2, 1.0, thickness=max(1, int(round(d * (outer - 0.5)))))
    sig = max(0.6, 0.02 * min(sl.diameter for sl in spec.slots) * k)
    rim = cv2.GaussianBlur(rim, (0, 0), sig)
    h_px = h_px + rim * (0.05 * float(np.mean([sl.diameter for sl in spec.slots])) * k)

    mask_codes = np.zeros((h_c, w_c), np.uint8)
    surface_gt: list[dict] = []
    solder_alpha = np.zeros_like(malpha)
    for sd in piece.surface:
        p = sd.params
        if sd.kind in ("dent", "solder_blob"):
            poly = to_c(_blob_poly(p["cx"], p["cy"], p["r"], p["seed"]))
            bump = np.zeros_like(malpha)
            rs.fill_poly_mask(bump, poly, 1.0)
            bump = cv2.GaussianBlur(bump, (0, 0), max(1.0, p["r"] * k * 0.35))
            if sd.kind == "dent":
                h_px = h_px - bump * p["r"] * k * 0.9
            else:
                h_px = h_px + bump * p["r"] * k * 0.8
                solder_alpha = np.maximum(solder_alpha, np.clip(bump * 1.6, 0, 1))
            code_mask = np.zeros((h_c, w_c), np.uint8)
            cv2.fillPoly(code_mask, [np.round(poly).astype(np.int32)], 1)
            mask_codes[(code_mask > 0) & (m8 > 127)] = MASK_CODES[sd.kind]

    tex = brushed_texture((h_c, w_c), rng, length=max(5, int(9 * k)))
    canvas = shade(h_px, malpha, albedo, spec_tint, lights, light["ambient"], light["diffuse"], light["specular"],
                   light["shininess"], relief=1.0, texture=tex, tex_amp=0.05, edge_dist=dist, edge_px=6.0 * k)
    if solder_alpha.max() > 0:  # solder is greyer than gold
        grey = canvas.mean(axis=2, keepdims=True)
        canvas = canvas * (1 - 0.6 * solder_alpha[..., None]) + grey * 1.15 * 0.6 * solder_alpha[..., None]
    alpha = malpha.copy()

    # ---------------- colour-only surface defects ----------------
    for sd in piece.surface:
        p = sd.params
        if sd.kind == "scratch":
            curve_d = bezier(*p["points"], n=96)
            ci = np.clip(np.round(curve_d).astype(int), 0, canon_metal.shape[0] - 1)
            on_metal = canon_metal[ci[:, 1], ci[:, 0]] > 127
            smask = np.zeros_like(malpha)
            th = max(1, int(round(p["width_out"] * s)))
            pts_c = to_c(curve_d)
            cv2.polylines(smask, [np.round(pts_c * 16).astype(np.int32)], False, 1.0, th, cv2.LINE_AA, 4)
            smask *= malpha
            canvas *= (1 + (p["tone"] - 1) * smask)[..., None]
            mask_codes[(smask > 0.3) & (mask_codes == 0)] = MASK_CODES["scratch"]
            seg = curve_d[on_metal]
            length = float(np.linalg.norm(np.diff(seg, axis=0), axis=1).sum()) if len(seg) > 1 else 0.0
            zvals = zmask[ci[on_metal, 1], ci[on_metal, 0]] if on_metal.any() else np.array([3])
            surface_gt.append({"kind": "scratch", "labelled": True, "points_design": seg.tolist(),
                               "width_out": p["width_out"], "length_design": length,
                               "zone_value": int(zvals[zvals > 0].min()) if (zvals > 0).any() else 3})
        elif sd.kind == "porosity":
            prng = np.random.default_rng(p["seed"])
            n = int(prng.integers(6, 20))
            pm = np.zeros((h_c, w_c), np.uint8)
            for _ in range(n):
                rr = p["r"] * math.sqrt(prng.random())
                aa = prng.uniform(0, 2 * np.pi)
                cc = to_c([(p["cx"] + rr * math.cos(aa), p["cy"] + rr * math.sin(aa))])[0]
                rad = prng.uniform(0.6, 1.6) * s
                rs.circle(canvas, cc, rad, (0.05, 0.05, 0.05))
                cv2.circle(pm, (int(cc[0]), int(cc[1])), int(rad + 2 * s), 1, -1)
            mask_codes[(pm > 0) & (m8 > 127) & (mask_codes == 0)] = MASK_CODES["porosity"]
        elif sd.kind == "stain":
            poly = to_c(_blob_poly(p["cx"], p["cy"], p["r"], p["seed"]))
            st = np.zeros_like(malpha)
            rs.fill_poly_mask(st, poly, 1.0)
            st = cv2.GaussianBlur(st, (0, 0), max(1.0, p["r"] * k * 0.15)) * malpha
            a = 0.45 + 0.15 * math.sin(p["seed"])
            col = np.array([0.10, 0.22, 0.32], np.float32)  # brownish tarnish (BGR)
            canvas = canvas * (1 - a * st[..., None]) + col * a * st[..., None]
            mask_codes[(st > 0.3) & (mask_codes == 0)] = MASK_CODES["stain"]
    for sd in piece.surface:
        if sd.kind != "scratch":
            p = sd.params
            area_mask = mask_codes == MASK_CODES[sd.kind]
            area_design = float(area_mask.sum()) / (k * k)
            zv = zmask[int(np.clip(p["cy"], 0, 1023)), int(np.clip(p["cx"], 0, 1023))]
            surface_gt.append({"kind": sd.kind, "labelled": False, "cx": p["cx"], "cy": p["cy"], "r": p["r"],
                               "area_design": area_design, "zone_value": int(zv) if zv > 0 else 3})

    contrast, brightness = _lighting_stone_params(light)
    slots_gt: list[dict] = []
    labels: list[dict] = []

    # ---------------- seats, shadows and stones ----------------
    for sl in spec.slots:
        st = piece.stones[sl.slot_id]
        c_slot = to_c([(sl.x, sl.y)])[0]
        d_slot = sl.diameter * k
        if not st.present:
            seat = stone_outline(sl.shape, sl.x, sl.y, sl.diameter, sl.aspect, sl.angle)
            rs.draw_empty_seat(canvas, alpha, c_slot, d_slot, albedo, brightness, outline=to_c(seat))
            sm = np.zeros((h_c, w_c), np.uint8)
            cv2.fillPoly(sm, [np.round(to_c(seat)).astype(np.int32)], 1)
            mask_codes[sm > 0] = MASK_CODES["missing_stone"]
            labels.append({"cls": "empty_setting", "pts": seat, "slot_id": sl.slot_id})
            continue
        cx, cy = sl.x + st.dx, sl.y + st.dy
        d = sl.diameter * st.size_factor
        out_d = stone_outline(st.shape, cx, cy, d, st.aspect, sl.angle + st.rot_jitter, st.squash, st.squash_angle)
        out_c = to_c(out_d)
        cc = to_c([(cx, cy)])[0]
        table_off = (0.0, 0.0)
        if st.squash < 1.0:
            ang = math.radians(st.squash_angle)
            dvec = np.array([math.cos(ang), math.sin(ang)])
            table_off = tuple((1 - st.squash) * 0.3 * d * k * dvec)
            # asymmetric shadow where the stone lifts out of its seat
            rs.circle(canvas, cc - dvec * 0.14 * d * k, 0.5 * d * k, albedo * 0.12)
        mode = cap.hard_negatives.get(sl.slot_id, "normal")
        body = hex_to_bgr(st.colour)
        if st.shape == "cabochon":
            rs.draw_cabochon(canvas, alpha, out_c, cc, body, d * k, light_az=light_az, brightness=brightness)
        else:
            rs.draw_faceted(canvas, alpha, out_c, cc, body, d * k, rng, light_az=light_az, contrast=contrast,
                            brightness=brightness, sparkle_rate=float(light["sparkle"]), ring_light=bool(light["ring"]),
                            table_offset=table_off, mode=mode)
        if st.status in ("misaligned", "tilted", "wrong_stone"):
            sm = np.zeros((h_c, w_c), np.uint8)
            cv2.fillPoly(sm, [np.round(out_c).astype(np.int32)], 1)
            mask_codes[(sm > 0) & (mask_codes == 0)] = MASK_CODES["stone_defect"]
        labels.append({"cls": "stone", "pts": out_d, "slot_id": sl.slot_id, "hard_negative": mode != "normal"})

    # ---------------- prongs (drawn last: they hold the stone) ----------------
    pmask = np.zeros_like(malpha)
    pbump = np.zeros_like(malpha)
    for sl in spec.slots:
        st = piece.stones[sl.slot_id]
        if not st.prongs:
            continue
        c_slot = np.array([sl.x + (st.dx if st.present else 0.0), sl.y + (st.dy if st.present else 0.0)])
        d = sl.diameter * (st.size_factor if st.present else 1.0)
        outline = stone_outline(st.shape if st.present else "round", c_slot[0], c_slot[1], d,
                                st.aspect if st.present else 1.0, sl.angle + st.rot_jitter, st.squash,
                                st.squash_angle)
        base_ang = sl.angle + st.rot_jitter
        rb = max(0.55, (0.14 if len(st.prongs) <= 3 else 0.12) * sl.diameter)
        for i, ang in enumerate(rs.prong_angles(len(st.prongs), base_ang)):
            state = st.prongs[i]
            r_edge = rs.radius_along(outline, c_slot, ang) * 0.97
            u = np.array([math.cos(math.radians(ang)), math.sin(math.radians(ang))])
            nominal = c_slot + u * r_edge
            if state == "ok":
                beads = [(nominal, rb)]
            elif state == "missing":
                beads = []
                rs.circle(canvas, to_c([nominal + u * rb * 0.9])[0], rb * k * 0.45, albedo * 0.25)
            elif state == "bent":
                beads = [(c_slot + u * (r_edge + 1.7 * rb), rb * 0.95)]
                p1, p2 = to_c([nominal + u * rb * 0.5])[0], to_c([beads[0][0]])[0]
                cv2.line(pmask, tuple(int(v) for v in np.round(p1 * 16)), tuple(int(v) for v in np.round(p2 * 16)), 1.0,
                         max(1, int(rb * k * 1.1)), cv2.LINE_AA, 4)
            else:  # short
                beads = [(c_slot + u * (r_edge + 0.9 * rb), rb * 0.55)]
            for pos, rad in beads:
                pc = to_c([pos])[0]
                rs.circle(pmask, pc, rad * k, 1.0)
                rs.circle(pbump, pc, rad * k, 1.0)
            if state != "ok":
                region_r = 2.3 * rb
                centre = nominal + u * rb * (0.9 if state != "bent" else 1.2)
                reg = stone_outline("round", centre[0], centre[1], 2 * region_r)
                rm = np.zeros((h_c, w_c), np.uint8)
                cv2.fillPoly(rm, [np.round(to_c(reg)).astype(np.int32)], 1)
                mask_codes[(rm > 0) & (mask_codes != MASK_CODES["missing_stone"])] = MASK_CODES["prong_defect"]
                labels.append({"cls": "prong_defect", "pts": reg, "slot_id": sl.slot_id, "prong": i, "kind": state})
    if pmask.max() > 0:
        bump_h = cv2.GaussianBlur(pbump, (0, 0), max(0.7, 0.04 * min(sl.diameter for sl in spec.slots) * k))
        pdist = cv2.distanceTransform((pmask > 0.5).astype(np.uint8), cv2.DIST_L2, 3)
        ph = np.sqrt(np.clip(pdist / max(1.0, 0.1 * np.mean([sl.diameter for sl in spec.slots]) * k), 0, 1))
        ph = ph * 0.08 * np.mean([sl.diameter for sl in spec.slots]) * k + bump_h
        pcol = shade(ph, pmask, albedo, spec_tint, lights, light["ambient"], light["diffuse"], light["specular"] * 1.2,
                     light["shininess"], relief=1.0)
        canvas = canvas * (1 - pmask[..., None]) + pcol
        alpha = np.maximum(alpha, pmask)

    # ---------------- glare blobs (L3) ----------------
    nb = int(light.get("glare_blobs", 0))
    if nb > 0:
        ys, xs = np.nonzero(m8 > 127)
        g = np.zeros_like(malpha)
        for _ in range(nb):
            j = int(rng.integers(len(xs)))
            sigma = float(rng.uniform(0.015, 0.04) * spec.canonical_size * k)
            amp = float(rng.uniform(1.2, 2.4))
            cv2.circle(g, (int(xs[j]), int(ys[j])), int(sigma), amp, -1, cv2.LINE_AA)
        g = cv2.GaussianBlur(g, (0, 0), max(1.0, float(0.012 * spec.canonical_size * k)))
        canvas = canvas + g[..., None] * alpha[..., None]

    # ---------------- composite ----------------
    # Only the piece needs 2x supersampling (anti-aliased edges, tiny stones). We warp it at render
    # resolution, downsample the premultiplied colour and alpha with INTER_AREA, and composite with
    # the smooth background at output resolution (premultiplied compositing commutes with averaging).
    piece_r = cv2.warpPerspective(canvas, H_c2r, (S_r, S_r), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
    alpha_r = cv2.warpPerspective(alpha, H_c2r, (S_r, S_r), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
    piece_o = cv2.resize(piece_r, (S_out, S_out), interpolation=cv2.INTER_AREA)
    alpha_o = cv2.resize(alpha_r, (S_out, S_out), interpolation=cv2.INTER_AREA)
    bg = background_render(cap.background, cap.bg_variant, H_d2o, S_out, k / s, rng)
    shadow_strength = float(light.get("shadow", 0.1))
    if shadow_strength > 0:
        small = cv2.resize(alpha_o, (S_out // 4, S_out // 4), interpolation=cv2.INTER_AREA)
        lx, ly = float(lights[0][0][0]), float(lights[0][0][1])
        shift = np.float32([[1, 0, -lx * 0.02 * S_out / 4], [0, 1, -ly * 0.02 * S_out / 4]])
        small = cv2.warpAffine(cv2.GaussianBlur(small, (0, 0), 0.012 * S_out / 4), shift, (S_out // 4, S_out // 4))
        sh = cv2.resize(small, (S_out, S_out), interpolation=cv2.INTER_LINEAR)
        bg *= (1 - shadow_strength * sh)[..., None]
    img = piece_o + bg * (1 - alpha_o[..., None])
    img = apply_optics(img, cap.camera, 1)
    img = apply_sensor(img, cap.camera, light, rng)
    img8 = np.clip(np.round(img * 255), 0, 255).astype(np.uint8)
    H_c2o = D @ H_c2r
    mask = cv2.warpPerspective(mask_codes, H_c2o, (S_out, S_out), flags=cv2.INTER_NEAREST,
                               borderMode=cv2.BORDER_CONSTANT)

    # ---------------- ground truth in output coordinates ----------------
    out_labels = []
    for lab in labels:
        pts_o = apply_h(H_d2o, lab["pts"])
        x1, y1, x2, y2 = bbox_of(pts_o)
        if lab["cls"] == "scratch":
            continue
        cx1, cy1, cx2, cy2 = max(0.0, x1), max(0.0, y1), min(float(S_out), x2), min(float(S_out), y2)
        full = max(1e-6, (x2 - x1) * (y2 - y1))
        vis = max(0.0, cx2 - cx1) * max(0.0, cy2 - cy1) / full
        rec = {k_: v for k_, v in lab.items() if k_ != "pts"}
        rec.update({"bbox": [cx1, cy1, cx2, cy2], "visible_frac": round(vis, 3)})
        if vis >= 0.4:
            out_labels.append(rec)
    for sg in surface_gt:
        if sg["kind"] == "scratch" and len(sg["points_design"]) > 1:
            pts_o = apply_h(H_d2o, np.array(sg["points_design"]))
            w = sg["width_out"]
            x1, y1, x2, y2 = bbox_of(pts_o)
            x1, y1, x2, y2 = max(0.0, x1 - w), max(0.0, y1 - w), min(float(S_out), x2 + w), min(float(S_out), y2 + w)
            if x2 > x1 and y2 > y1:
                out_labels.append({"cls": "scratch", "bbox": [x1, y1, x2, y2], "visible_frac": 1.0})
    for sl in spec.slots:
        st = piece.stones[sl.slot_id]
        exp_xy = apply_h(H_d2o, np.array([[sl.x, sl.y]]))[0]
        true_xy = apply_h(H_d2o, np.array([[sl.x + st.dx, sl.y + st.dy]]))[0]
        sc = local_scale(H_d2o, sl.x, sl.y)
        slots_gt.append({
            "slot_id": sl.slot_id, "role": sl.role, "status": st.status, "present": st.present,
            "expected_xy": [float(exp_xy[0]), float(exp_xy[1])], "true_xy": [float(true_xy[0]), float(true_xy[1])],
            "expected_diameter_px": float(sl.diameter * sc),
            "true_diameter_px": float(sl.diameter * (st.size_factor if st.present else 1.0) * sc),
            "offset_design": [st.dx, st.dy], "offset_norm": float(math.hypot(st.dx, st.dy) / sl.diameter),
            "diam_ratio": float(st.size_factor), "colour": st.colour, "colour_name": st.colour_name,
            "expected_colour": sl.colour, "expected_colour_name": sl.colour_name, "shape": st.shape,
            "axis_ratio": st.squash, "prongs": list(st.prongs),
            "hard_negative": cap.hard_negatives.get(sl.slot_id) if st.present else None,
            "injected": dict(st.injected)})
    return RenderOutput(image=img8, mask=mask, H=H_d2o, labels=out_labels, slots=slots_gt, surface=surface_gt,
                        light_az_deg=math.degrees(light_az))
