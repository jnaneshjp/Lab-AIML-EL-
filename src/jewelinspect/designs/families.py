"""The 10 JewelSynth design families: our stand-in for CAD exports (spec §4a, ref [9]).

Each family gives (1) the *slots* that go into the design specification and (2) *metal
primitives* that only the renderer needs (a real CAD file would hold the same information).
All coordinates are in the canonical design frame: 1024 × 1024 px, centre (512, 512), x right,
y down. Stone sizes follow the spec table as fractions of the frame width.

Why procedural families instead of free-form drawings: every slot position, role and tolerance
is then exact ground truth, and the same function also produces the spec, so the spec and the
rendered image can never disagree.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from jewelinspect.schemas import Slot

W = 1024  # canonical frame size
C = W / 2

WHITE = ("#F2F4F8", "white")
# Navratna stones (traditional order around a central ruby)
NAVRATNA = [
    ("#F2F4F8", "diamond", "round"),
    ("#F3EBDD", "pearl", "cabochon"),
    ("#E8573C", "red_coral", "cabochon"),
    ("#B5651D", "hessonite", "round"),
    ("#1F4FBF", "blue_sapphire", "round"),
    ("#C9B26B", "cats_eye", "cabochon"),
    ("#F2C200", "yellow_sapphire", "round"),
    ("#1F8A4C", "emerald", "round"),
]
RUBY = ("#C8102E", "ruby")
EMERALD = ("#1F8A4C", "emerald")
# Colours used for "wrong colour" defects on white slots.
SWAP_COLOURS = [("#1F4FBF", "blue_sapphire"), ("#C8102E", "ruby"), ("#1F8A4C", "emerald"),
                ("#F2C200", "yellow_sapphire")]

TOL_OFFSET = {"centre": 0.15, "side": 0.20, "accent": 0.25}  # fraction of diameter (assumption)
TOL_SIZE = {"centre": 0.15, "side": 0.15, "accent": 0.15}
ZONE_FOR_ROLE = {"centre": "Z_CS", "side": "Z_SET", "accent": "Z_SET"}


@dataclass
class MetalPrim:
    """One drawing primitive of the metal body (renderer-only geometry)."""

    kind: str  # circle | ellipse | rect | poly | annulus_sector | ring
    params: dict


@dataclass
class Family:
    design_id: str
    name: str
    family: str
    category: str
    metal: str
    symmetry_order: int
    held_out: bool
    slots: list[Slot]
    metal_prims: list[MetalPrim]
    notes: str = ""
    extra: dict = field(default_factory=dict)


def _slot(slot_id: str, role: str, x: float, y: float, d: float, *, shape: str = "round",
          aspect: float = 1.0, angle: float = 0.0, colour: tuple[str, str] = WHITE,
          prongs: int = 4) -> Slot:
    return Slot(slot_id=slot_id, role=role, shape=shape, x=round(float(x), 2), y=round(float(y), 2),
                diameter=round(float(d), 2), aspect=aspect, angle=angle, colour=colour[0],
                colour_name=colour[1], prong_count=prongs, tol_offset=TOL_OFFSET[role],
                tol_size=TOL_SIZE[role], zone_id=ZONE_FOR_ROLE[role])


def _shank(half_height: float = 34.0, x0: float = 70.0, x1: float = 954.0) -> MetalPrim:
    """Top view of a ring shank: a band that crosses the frame and tapers toward the ends."""
    taper = half_height * 0.7
    pts = [(x0, C - taper), (C, C - half_height), (x1, C - taper), (x1, C + taper), (C, C + half_height),
           (x0, C + taper)]
    return MetalPrim("poly", {"points": pts})


def _bail(cx: float, cy: float, r_out: float = 30.0, r_in: float = 15.0) -> MetalPrim:
    """Pendant loop: a ring that breaks rotational symmetry (useful for registration)."""
    return MetalPrim("ring", {"cx": cx, "cy": cy, "r_out": r_out, "r_in": r_in})


def _ring_of(n: int, radius: float, start_deg: float = -90.0) -> list[tuple[float, float, float]]:
    out = []
    for i in range(n):
        a = math.radians(start_deg + 360.0 * i / n)
        out.append((C + radius * math.cos(a), C + radius * math.sin(a), math.degrees(a)))
    return out


# ---------------------------------------------------------------------------------------------
def sol_01() -> Family:
    d = 0.15 * W
    slots = [_slot("C01", "centre", C, C, d, prongs=4)]
    prims = [_shank(36), MetalPrim("circle", {"cx": C, "cy": C, "r": 0.66 * d})]
    return Family("SOL-01", "Solitaire ring, 4 prongs", "solitaire", "ring", "yellow_gold", 1, False, slots,
                  prims, "Single centre stone; Strategy B cannot fix rotation from one point.")


def trio_01() -> Family:
    dc, ds = 0.12 * W, 0.065 * W
    off = dc / 2 + ds / 2 + 14
    slots = [
        _slot("C01", "centre", C, C, dc, shape="princess", prongs=4),
        _slot("S01", "side", C - off, C, ds, prongs=4),
        _slot("S02", "side", C + off, C, ds, prongs=4),
    ]
    prims = [_shank(34), MetalPrim("rect", {"x0": C - off - ds * 0.75, "y0": C - dc * 0.72,
                                            "x1": C + off + ds * 0.75, "y1": C + dc * 0.72, "r": 30})]
    return Family("TRIO-01", "Three-stone ring (princess centre)", "three-stone", "ring", "white_gold", 2, False,
                  slots, prims)


def halo_01() -> Family:
    dc, da = 0.11 * W, 0.026 * W
    r = dc / 2 + da / 2 + 9
    slots = [_slot("C01", "centre", C, C, dc, prongs=4)]
    for i, (x, y, _) in enumerate(_ring_of(12, r), start=1):
        slots.append(_slot(f"H{i:02d}", "accent", x, y, da, prongs=2))
    prims = [_shank(32), MetalPrim("circle", {"cx": C, "cy": C, "r": r + da / 2 + 12})]
    return Family("HALO-01", "Halo ring", "halo", "ring", "white_gold", 12, False, slots, prims,
                  "12 accent stones on a ring around the centre; 12-fold slot symmetry.")


def eter_01() -> Family:
    da = 0.038 * W
    arc_cx, arc_cy, arc_r = C, 930.0, 430.0
    slots = []
    for i in range(15):
        a = math.radians(-90 - 50 + 100 * i / 14)
        slots.append(_slot(f"A{i + 1:02d}", "accent", arc_cx + arc_r * math.cos(a), arc_cy + arc_r * math.sin(a), da,
                           prongs=2))
    prims = [MetalPrim("annulus_sector", {"cx": arc_cx, "cy": arc_cy, "r_in": arc_r - 38, "r_out": arc_r + 38,
                                          "a0": -90 - 58, "a1": -90 + 58})]
    return Family("ETER-01", "Half-eternity band segment", "eternity", "ring", "rose_gold", 1, False, slots, prims,
                  "Repetitive arc of identical stones.")


def clus_01() -> Family:
    dc, dp = 0.09 * W, 0.075 * W
    aspect = 0.7
    r = dc / 2 + dp / 2 + 8
    slots = [_slot("C01", "centre", C, C, dc, prongs=4)]
    prims = [MetalPrim("circle", {"cx": C, "cy": C, "r": dc / 2 + 14})]
    for i, (x, y, ang) in enumerate(_ring_of(6, r), start=1):
        slots.append(_slot(f"P{i:02d}", "side", x, y, dp, shape="oval", aspect=aspect, angle=ang, prongs=2))
        prims.append(MetalPrim("ellipse", {"cx": x, "cy": y, "a": dp / 2 + 13, "b": aspect * dp / 2 + 13,
                                           "angle": ang}))
    return Family("CLUS-01", "Flower cluster stud", "cluster", "earring", "yellow_gold", 6, False, slots, prims,
                  "Six oval petals; 6-fold symmetry and no shank.")


def navr_01() -> Family:
    dc, ds = 0.10 * W, 0.07 * W
    r = 128.0
    slots = [_slot("C01", "centre", C, C, dc, colour=RUBY, prongs=6)]
    for i, ((x, y, _), (hexc, name, shape)) in enumerate(zip(_ring_of(8, r), NAVRATNA), start=1):
        slots.append(_slot(f"N{i:02d}", "side", x, y, ds, shape=shape, colour=(hexc, name),
                           prongs=0 if shape == "cabochon" else 4))
    head_r = r + ds / 2 + 16
    prims = [MetalPrim("circle", {"cx": C, "cy": C, "r": head_r}), _bail(C, C - head_r - 22)]
    return Family("NAVR-01", "Navratna-style pendant", "navratna", "pendant", "yellow_gold", 8, False, slots, prims,
                  "Every slot has its own colour: wrong-colour and swapped-position checks need the spec. "
                  "Geometric symmetry 8, broken by colours and the bail.")


def _paisley_outline(n: int = 400) -> np.ndarray:
    """Mango (paisley) outline: a teardrop whose tip curls to the right."""
    t = np.linspace(0, 2 * np.pi, n, endpoint=False)
    a, b = 230.0, 300.0
    x = a * np.sin(t) * np.abs(np.sin(t / 2)) ** 1.1
    y = -b * np.cos(t)
    # Curl the upper (tip) part to the right, proportional to height above the centre.
    up = np.clip(-y / b, 0, 1)
    x = x + 150.0 * up ** 2.2
    y = y + 40.0 * up ** 3
    return np.stack([x + C - 30, y + C + 40], axis=1)


def _resample_closed(poly: np.ndarray, k: int) -> np.ndarray:
    seg = np.diff(np.vstack([poly, poly[:1]]), axis=0)
    lens = np.hypot(seg[:, 0], seg[:, 1])
    cum = np.concatenate([[0], np.cumsum(lens)])
    targets = np.linspace(0, cum[-1], k, endpoint=False) + cum[-1] / (2 * k)
    out = []
    for tt in targets:
        i = int(np.searchsorted(cum, tt, side="right") - 1)
        f = (tt - cum[i]) / max(lens[i], 1e-9)
        out.append(poly[i] + f * seg[i])
    return np.array(out)


def _offset_inward(pts: np.ndarray, centre: np.ndarray, dist: float) -> np.ndarray:
    v = centre - pts
    n = np.linalg.norm(v, axis=1, keepdims=True)
    return pts + v / np.maximum(n, 1e-9) * dist


def mango_01() -> Family:
    outline = _paisley_outline()
    da, ds = 0.022 * W, 0.085 * W
    body_c = np.array([C - 40, C + 120])
    pts = _resample_closed(outline, 16)
    pts = _offset_inward(pts, outline.mean(axis=0), 26.0)
    slots = [_slot("S01", "side", body_c[0], body_c[1], ds, shape="pear", aspect=0.65, angle=-60.0, colour=EMERALD,
                   prongs=3)]
    for i, (x, y) in enumerate(pts, start=1):
        slots.append(_slot(f"M{i:02d}", "accent", x, y, da, prongs=2))
    tip = outline[np.argmin(outline[:, 1])]
    prims = [MetalPrim("poly", {"points": [tuple(p) for p in outline]}), _bail(tip[0] + 6, tip[1] - 20, 24, 11)]
    return Family("MANGO-01", "Mango (paisley) motif pendant", "mango", "pendant", "yellow_gold", 1, False, slots,
                  prims, "Indian manga-mala motif: one pear side stone plus 16 tiny accents on the outline.")


def tenn_01() -> Family:
    d, s = 0.05 * W, 74.0
    slots = [_slot(f"T{i + 1:02d}", "side", C + (i - 4.5) * s, C, d, prongs=4) for i in range(10)]
    prims = [MetalPrim("rect", {"x0": C - 5 * s - 8, "y0": C - 42, "x1": C + 5 * s + 8, "y1": C + 42, "r": 14})]
    return Family("TENN-01", "Tennis-bracelet segment", "tennis", "bracelet", "white_gold", 2, False, slots, prims,
                  "Ten identical stones in a line with link gaps.", {"links": [C + (i - 4) * s for i in range(9)]})


def pave_01() -> Family:
    d, s = 0.016 * W, 25.0
    rows, cols = 5, 6
    slots = []
    k = 1
    for r in range(rows):
        for c in range(cols):
            slots.append(_slot(f"V{k:02d}", "accent", C + (c - (cols - 1) / 2) * s, C + (r - (rows - 1) / 2) * s, d,
                               prongs=2))
            k += 1
    prims = [MetalPrim("rect", {"x0": C - 130, "y0": C - 115, "x1": C + 130, "y1": C + 115, "r": 26}),
             _bail(C, C - 140, 26, 12)]
    return Family("PAVE-01", "Pavé panel pendant (held out)", "pave", "pendant", "white_gold", 2, True, slots, prims,
                  "Held-out design: 5 × 6 tiny stones (1.6% of frame width).")


def marq_01() -> Family:
    lc, aspect, da = 0.17 * W, 0.5, 0.025 * W
    a = lc * aspect / 2 + da / 2 + 9  # horizontal semi-axis of the halo ellipse
    b = lc / 2 + da / 2 + 9
    slots = [_slot("C01", "centre", C, C, lc, shape="marquise", aspect=aspect, angle=90.0, prongs=6)]
    # equal arc-length spacing on the ellipse
    t = np.linspace(0, 2 * np.pi, 2000, endpoint=False)
    ell = np.stack([C + a * np.cos(t), C + b * np.sin(t)], axis=1)
    for i, (x, y) in enumerate(_resample_closed(ell, 14), start=1):
        slots.append(_slot(f"H{i:02d}", "accent", x, y, da, prongs=2))
    prims = [_shank(32), MetalPrim("ellipse", {"cx": C, "cy": C, "a": a + da / 2 + 12, "b": b + da / 2 + 12,
                                               "angle": 0.0})]
    return Family("MARQ-01", "Marquise halo ring (held out)", "marquise-halo", "ring", "yellow_gold", 2, True, slots,
                  prims, "Held-out design and held-out centre shape (marquise).")


FAMILY_BUILDERS = [sol_01, trio_01, halo_01, eter_01, clus_01, navr_01, mango_01, tenn_01, pave_01, marq_01]


def all_families() -> list[Family]:
    return [f() for f in FAMILY_BUILDERS]


def get_family(design_id: str) -> Family:
    for f in FAMILY_BUILDERS:
        fam = f()
        if fam.design_id == design_id:
            return fam
    raise KeyError(f"unknown design family {design_id!r}")


SEEN_DESIGNS = [f().design_id for f in FAMILY_BUILDERS if not f().held_out]
HELD_OUT_DESIGNS = [f().design_id for f in FAMILY_BUILDERS if f().held_out]
