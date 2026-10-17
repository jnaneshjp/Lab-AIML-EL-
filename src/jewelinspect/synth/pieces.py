"""Piece instances: one design + its own manufacturing variation + injected defects.

A *piece instance* is the synthetic equivalent of one physical piece on the workbench. It is
rendered several times (captures) under different lighting and views, exactly like a real photo
session, and all its captures always stay in the same split (no leakage).

Ground truth comes from here: every slot gets a status, every injected defect is recorded with
its parameters, and acceptable variation (inside tolerance) stays status ``ok``.
"""

from __future__ import annotations

import copy
import math
from dataclasses import asdict, dataclass, field

import numpy as np

from jewelinspect.designs.families import NAVRATNA, RUBY, SWAP_COLOURS, Family
from jewelinspect.designs.zones import ZONE_VALUES
from jewelinspect.schemas import DesignSpec, Slot

STATUS_PRIORITY = ["missing", "wrong_stone", "misaligned", "tilted", "prong_defect", "ok"]
MASK_CODES = {"scratch": 1, "prong_defect": 2, "missing_stone": 3, "stone_defect": 4,
              "dent": 11, "porosity": 12, "stain": 13, "solder_blob": 14}
LABELLED_MASK_MAX = 9  # codes <= 9 are labelled defect types; >= 10 are UNLABELLED anomalies
METALS = ["yellow_gold", "rose_gold", "white_gold", "oxidised_silver"]


@dataclass
class StoneState:
    slot_id: str
    role: str
    present: bool = True
    dx: float = 0.0  # stone-centre offset from the slot centre, design px
    dy: float = 0.0
    size_factor: float = 1.0
    rot_jitter: float = 0.0
    colour: str = "#F2F4F8"
    colour_name: str = "white"
    shape: str = "round"
    aspect: float = 1.0
    squash: float = 1.0  # axis ratio of a tilted stone (1 = not tilted)
    squash_angle: float = 0.0
    prongs: list[str] = field(default_factory=list)  # per prong: ok | missing | bent | short
    status: str = "ok"
    injected: dict = field(default_factory=dict)


@dataclass
class SurfaceDefect:
    kind: str  # scratch | dent | porosity | stain | solder_blob
    labelled: bool
    params: dict
    zone_kind: str = "metal_front"
    extent: float = 1.0


@dataclass
class Piece:
    piece_id: str
    design_id: str
    metal: str
    stones: dict[str, StoneState]
    surface: list[SurfaceDefect] = field(default_factory=list)
    injected: list[dict] = field(default_factory=list)  # one record per injected defect
    state: str = "as-made"  # as-made | reworked

    @property
    def defective(self) -> bool:
        return any(s.status != "ok" for s in self.stones.values()) or bool(self.surface)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["stones"] = {k: asdict(v) for k, v in self.stones.items()}
        return d


def _choose_slot(spec: DesignSpec, rng: np.random.Generator, taken: set[str], balance_roles: bool,
                 predicate=None) -> Slot | None:
    cands = [s for s in spec.slots if s.slot_id not in taken and (predicate is None or predicate(s))]
    if not cands:
        return None
    if balance_roles:
        roles = sorted({s.role for s in cands})
        role = roles[int(rng.integers(len(roles)))]
        cands = [s for s in cands if s.role == role]
    return cands[int(rng.integers(len(cands)))]


def _metal_points(zmask: np.ndarray, kinds: tuple[str, ...]) -> np.ndarray:
    vals = [ZONE_VALUES[k] for k in kinds]
    ys, xs = np.nonzero(np.isin(zmask, vals))
    return np.stack([xs, ys], 1).astype(np.float64)


def sample_piece(fam: Family, spec: DesignSpec, zmask: np.ndarray, piece_id: str, rng: np.random.Generator,
                 cfg: dict) -> Piece:
    """Sample variation and defects for one piece instance (all randomness from ``rng``)."""
    var = cfg["variation"]
    metal = spec.metal if rng.random() < var["metal_default_prob"] else str(rng.choice(
        [m for m in METALS if m != spec.metal]))
    stones: dict[str, StoneState] = {}
    for s in spec.slots:
        r = rng.uniform(0, var["offset_max_frac_of_tol"]) * s.tol_offset * s.diameter
        a = rng.uniform(0, 2 * np.pi)
        stones[s.slot_id] = StoneState(
            slot_id=s.slot_id, role=s.role, dx=float(r * math.cos(a)), dy=float(r * math.sin(a)),
            size_factor=float(1 + rng.uniform(-1, 1) * var["size_jitter"]),
            rot_jitter=float(rng.uniform(-1, 1) * var["rotation_jitter_deg"]),
            colour=s.colour, colour_name=s.colour_name, shape=s.shape, aspect=s.aspect,
            prongs=["ok"] * s.prong_count)
    piece = Piece(piece_id=piece_id, design_id=spec.design_id, metal=metal, stones=stones)

    u = rng.random()
    mix = cfg["mix"]
    if u < mix["clean"]:
        n_def = 0
    elif u < mix["clean"] + mix["one"]:
        n_def = 1
    else:
        n_def = int(rng.integers(cfg["several_count"][0], cfg["several_count"][1] + 1))
    types = list(cfg["defect_weights"].keys())
    weights = np.array([cfg["defect_weights"][t] for t in types], dtype=np.float64)
    weights /= weights.sum()
    taken: set[str] = set()
    if n_def >= 2 and rng.random() < cfg["same_slot_combo_prob"]:
        slot = _choose_slot(spec, rng, taken, False, lambda s: s.prong_count >= 2)
        if slot is not None:
            _inject_missing(piece, slot)
            _inject_prong(piece, slot, rng, cfg)
            taken.add(slot.slot_id)
            n_def -= 2
    attempts = 0
    while n_def > 0 and attempts < 50:
        attempts += 1
        dtype = str(rng.choice(types, p=weights))
        if dtype in ("scratch", "surface_anomaly"):
            ok = _inject_surface(piece, dtype, fam, spec, zmask, rng, cfg)
        else:
            pred = (lambda s: s.prong_count >= 2) if dtype == "prong_defect" else None
            slot = _choose_slot(spec, rng, taken, cfg.get("balance_roles", True), pred)
            if slot is None:
                continue
            if dtype == "missing_stone":
                ok = _inject_missing(piece, slot)
            elif dtype == "misaligned_stone":
                ok = _inject_misaligned(piece, slot, rng, cfg)
            elif dtype == "tilted_stone":
                ok = _inject_tilted(piece, slot, rng, cfg)
            elif dtype == "wrong_stone":
                ok = _inject_wrong(piece, slot, spec, rng, cfg, taken)
            else:
                ok = _inject_prong(piece, slot, rng, cfg)
            if ok:
                taken.add(slot.slot_id)
        if ok:
            n_def -= 1
    return piece


def _set_status(stone: StoneState, status: str) -> None:
    if STATUS_PRIORITY.index(status) < STATUS_PRIORITY.index(stone.status):
        stone.status = status


def _inject_missing(piece: Piece, slot: Slot) -> bool:
    st = piece.stones[slot.slot_id]
    st.present = False
    _set_status(st, "missing")
    piece.injected.append({"type": "missing_stone", "slot_id": slot.slot_id, "role": slot.role})
    return True


def _inject_misaligned(piece: Piece, slot: Slot, rng: np.random.Generator, cfg: dict) -> bool:
    mcfg = cfg["defects"]["misaligned"]
    if rng.random() < mcfg["near_tol_prob"]:
        lo, hi = mcfg["near_tol_band"]
        off = rng.uniform(lo, hi) * slot.tol_offset
    else:
        off = rng.uniform(*mcfg["offset_range"])
    off = float(np.clip(off, mcfg["offset_range"][0], mcfg["offset_range"][1]))
    a = rng.uniform(0, 2 * np.pi)
    st = piece.stones[slot.slot_id]
    st.dx, st.dy = float(off * slot.diameter * math.cos(a)), float(off * slot.diameter * math.sin(a))
    beyond = off > slot.tol_offset
    st.injected["offset_norm"] = off
    if beyond:
        _set_status(st, "misaligned")
    piece.injected.append({"type": "misaligned_stone", "slot_id": slot.slot_id, "role": slot.role,
                           "offset_norm": off, "tol_offset": slot.tol_offset, "beyond_tolerance": bool(beyond)})
    return True


def _inject_tilted(piece: Piece, slot: Slot, rng: np.random.Generator, cfg: dict) -> bool:
    st = piece.stones[slot.slot_id]
    st.squash = float(rng.uniform(*cfg["defects"]["tilted"]["axis_ratio"]))
    st.squash_angle = float(rng.uniform(0, 180))
    _set_status(st, "tilted")
    piece.injected.append({"type": "tilted_stone", "slot_id": slot.slot_id, "role": slot.role,
                           "axis_ratio": st.squash})
    return True


def _inject_wrong(piece: Piece, slot: Slot, spec: DesignSpec, rng: np.random.Generator, cfg: dict,
                  taken: set[str]) -> bool:
    wcfg = cfg["defects"]["wrong_stone"]
    kinds = list(wcfg["kinds"].keys())
    p = np.array([wcfg["kinds"][k] for k in kinds], dtype=np.float64)
    kind = str(rng.choice(kinds, p=p / p.sum()))
    st = piece.stones[slot.slot_id]
    rec = {"type": "wrong_stone", "slot_id": slot.slot_id, "role": slot.role, "kind": kind}
    if kind == "small":
        st.size_factor = float(rng.uniform(*wcfg["small"]))
        rec["size_factor"] = st.size_factor
    elif kind == "large":
        st.size_factor = float(rng.uniform(*wcfg["large"]))
        rec["size_factor"] = st.size_factor
    elif spec.design_id.startswith("NAVR") and slot.role == "side":
        # Navratna position swap: exchange two side stones (both slots become wrong)
        others = [s for s in spec.slots if s.role == "side" and s.slot_id != slot.slot_id and s.slot_id not in taken]
        if not others:
            return False
        other = others[int(rng.integers(len(others)))]
        a, b = piece.stones[slot.slot_id], piece.stones[other.slot_id]
        for attr in ("colour", "colour_name", "shape", "aspect"):
            va, vb = getattr(a, attr), getattr(b, attr)
            setattr(a, attr, vb)
            setattr(b, attr, va)
        _set_status(b, "wrong_stone")
        taken.add(other.slot_id)
        rec.update({"kind": "position_swap", "swapped_with": other.slot_id})
    else:
        pool = SWAP_COLOURS if slot.colour_name == "white" else \
            [(c, n) for c, n, _ in NAVRATNA if n != slot.colour_name] + [RUBY]
        pool = [c for c in pool if c[1] != slot.colour_name]
        hexc, name = pool[int(rng.integers(len(pool)))]
        st.colour, st.colour_name = hexc, name
        rec.update({"kind": "colour", "colour": name})
    _set_status(st, "wrong_stone")
    piece.injected.append(rec)
    return True


def _inject_prong(piece: Piece, slot: Slot, rng: np.random.Generator, cfg: dict) -> bool:
    st = piece.stones[slot.slot_id]
    if len(st.prongs) < 2:
        return False
    i = int(rng.integers(len(st.prongs)))
    kind = str(rng.choice(cfg["defects"]["prong"]["kinds"]))
    st.prongs[i] = kind
    _set_status(st, "prong_defect")
    piece.injected.append({"type": "prong_defect", "slot_id": slot.slot_id, "role": slot.role, "prong": i,
                           "kind": kind})
    return True


def _inject_surface(piece: Piece, dtype: str, fam: Family, spec: DesignSpec, zmask: np.ndarray,
                    rng: np.random.Generator, cfg: dict) -> bool:
    pts = _metal_points(zmask, ("metal_front", "metal_edge"))
    if len(pts) == 0:
        return False
    p0 = pts[int(rng.integers(len(pts)))]
    if dtype == "scratch":
        scfg = cfg["defects"]["scratch"]
        length = float(rng.uniform(*scfg["length_frac"]) * spec.canonical_size)
        ang = rng.uniform(0, 2 * np.pi)
        d = np.array([math.cos(ang), math.sin(ang)])
        nrm = np.array([-d[1], d[0]])
        p3 = p0 + d * length
        p1 = p0 + d * length / 3 + nrm * rng.uniform(-0.25, 0.25) * length
        p2 = p0 + d * 2 * length / 3 + nrm * rng.uniform(-0.25, 0.25) * length
        params = {"points": [p0.tolist(), p1.tolist(), p2.tolist(), p3.tolist()],
                  "width_out": float(rng.uniform(*scfg["width_px_out"])),
                  "tone": float(rng.choice([0.55, 1.45])), "length": length}
        piece.surface.append(SurfaceDefect("scratch", True, params))
        piece.injected.append({"type": "scratch", "length": length})
        return True
    kind = str(rng.choice(cfg["defects"]["surface"]["kinds"]))
    r = float(rng.uniform(8, 22) if kind in ("dent", "solder_blob") else rng.uniform(14, 40))
    params = {"cx": float(p0[0]), "cy": float(p0[1]), "r": r, "seed": int(rng.integers(1 << 30))}
    piece.surface.append(SurfaceDefect(kind, False, params))
    piece.injected.append({"type": "surface_anomaly", "kind": kind, "r": r})
    return True


def reworked(piece: Piece, spec: DesignSpec) -> Piece:
    """The piece after rework: stones re-set and re-seated, prongs re-tipped, metal re-polished."""
    out = copy.deepcopy(piece)
    out.state = "reworked"
    out.surface = []
    out.injected = []
    for s in spec.slots:
        st = out.stones[s.slot_id]
        st.present = True
        if st.status in ("misaligned",) or "offset_norm" in st.injected:
            # re-seated back inside tolerance
            st.dx, st.dy = st.dx * 0.1, st.dy * 0.1
        st.squash, st.size_factor = 1.0, 1.0 + (st.size_factor - 1.0) * (0.0 if abs(st.size_factor - 1) > 0.1 else 1.0)
        st.colour, st.colour_name, st.shape, st.aspect = s.colour, s.colour_name, s.shape, s.aspect
        st.prongs = ["ok"] * s.prong_count
        st.status = "ok"
        st.injected = {}
    return out
