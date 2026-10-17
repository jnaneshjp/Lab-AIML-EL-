"""Hand-specified synthetic cases (tests, demo script, GUI samples).

Unlike the random generator, each case fixes exactly one condition so its expected outcome is
known: a clean piece, one missing accent, a misaligned centre, a missing centre, harsh glare, etc.
"""

from __future__ import annotations

import copy
import math

import numpy as np

from jewelinspect.config import load_config
from jewelinspect.designs.families import get_family
from jewelinspect.inspect.decision import decide_confident
from jewelinspect.policy import load_policy
from jewelinspect.synth.camera import CameraParams
from jewelinspect.synth.generator import gt_defects, nominal_piece, spec_from_family
from jewelinspect.synth.pieces import SurfaceDefect
from jewelinspect.synth.render import Capture, render_capture

CASES = ("pass", "missing_accent", "misaligned", "missing_centre", "glare", "missing_centre_prong", "scratch",
         "dent", "wrong_colour", "all_missing")


def make_case(kind: str, design_id: str = "HALO-01", size: int = 640, seed: int = 7, lighting: str | None = None,
              background: str = "grey_gradient", camera: CameraParams | None = None) -> tuple[np.ndarray, dict]:
    """Render one controlled case. Returns (BGR uint8 image, ground-truth dict)."""
    cfg = load_config("synth", "quick")
    fam = get_family(design_id)
    spec = spec_from_family(fam)
    piece = copy.deepcopy(nominal_piece(spec))
    piece.piece_id = f"{design_id}-CASE-{kind}"
    rng = np.random.default_rng([seed, len(kind)])
    # small acceptable variation so "pass" is realistic, not perfect
    for s in spec.slots:
        st = piece.stones[s.slot_id]
        a = rng.uniform(0, 2 * np.pi)
        r = rng.uniform(0, 0.3) * s.tol_offset * s.diameter
        st.dx, st.dy = r * math.cos(a), r * math.sin(a)
    centre = next((s for s in spec.slots if s.role == "centre"), spec.slots[0])
    accents = [s for s in spec.slots if s.role != "centre"] or spec.slots
    accent = accents[len(accents) // 3]
    hard = {}
    light_id = lighting or "L1"
    if kind == "missing_accent":
        piece.stones[accent.slot_id].present = False
        piece.stones[accent.slot_id].status = "missing"
    elif kind == "misaligned":
        st = piece.stones[centre.slot_id]
        st.dx, st.dy = 0.30 * centre.diameter, 0.0  # 2 × the centre tolerance, still physically plausible
        st.status = "misaligned"
    elif kind == "missing_centre":
        piece.stones[centre.slot_id].present = False
        piece.stones[centre.slot_id].status = "missing"
    elif kind == "missing_centre_prong":
        st = piece.stones[centre.slot_id]
        st.present, st.status = False, "missing"
        st.prongs[0] = "bent"
    elif kind == "glare":
        light_id = lighting or "L3"
        hard[accent.slot_id] = "glare_washout"
    elif kind == "scratch":
        y = centre.y + 0.75 * centre.diameter
        piece.surface.append(SurfaceDefect("scratch", True, {"points": [[centre.x - 260, y + 120], [centre.x - 200, y + 135],
                                                                        [centre.x - 140, y + 110], [centre.x - 90, y + 125]],
                                                             "width_out": 2.0, "tone": 1.45, "length": 175.0}))
    elif kind == "dent":
        piece.surface.append(SurfaceDefect("dent", False, {"cx": centre.x - 230, "cy": centre.y + 10, "r": 18.0,
                                                           "seed": 3}))
    elif kind == "wrong_colour":
        st = piece.stones[accent.slot_id]
        st.colour, st.colour_name, st.status = "#1F4FBF", "blue_sapphire", "wrong_stone"
    elif kind == "all_missing":
        for s in spec.slots:
            piece.stones[s.slot_id].present = False
            piece.stones[s.slot_id].status = "missing"
    elif kind != "pass":
        raise ValueError(f"unknown case {kind}; choose from {CASES}")
    cam = camera or CameraParams(rotation_deg=6.0, scale=1.0, tilt_deg=8.0, tilt_axis_deg=30.0, jpeg_quality=92)
    light = cfg["lighting"][light_id]
    cap = Capture(f"case_{kind}", light_id, background, 0, cam, hard)
    out = render_capture(fam, spec, piece, cap, light, size, cfg["supersample"], rng, cfg["metals"])
    policy = load_policy()
    defects = gt_defects(spec, piece, out.surface, policy)
    decision, reasons, q = decide_confident(defects, policy)
    gt = {"case": kind, "design_id": design_id, "lighting": light_id, "slots": out.slots, "labels": out.labels,
          "defects": [d.model_dump(mode="json") for d in defects], "gt_decision": decision, "gt_reasons": reasons,
          "H_design_to_image": out.H.tolist(), "mask": out.mask, "data_source": "synthetic"}
    return out.image, gt
