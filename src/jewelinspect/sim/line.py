"""Production-line simulator: a JewelSynth stream inspected piece by piece (always labelled SIMULATION).

Scenario: "drift at slot k after N pieces" — from piece N on, the stone in slot k goes missing (or is set
off-centre) with probability ``drift_rate``, as if one setting step on the line had started to fail.
Every piece is really rendered and really inspected; the p-chart and the per-slot drift monitor then
watch the *inspection results*, exactly as they would on a real line.
"""

from __future__ import annotations

import copy
import math
from dataclasses import dataclass, field

import cv2
import numpy as np

from jewelinspect.sim.spc import PChart, SlotDriftMonitor


def render_piece(design_id: str, rng: np.random.Generator, piece_id: str, size: int = 640,
                 defect_prob: float | None = None, drift: dict | None = None, lighting: str | None = None,
                 reworked_from=None):
    """Render one synthetic piece (random acceptable variation + random defects). Returns (image, gt, piece).

    ``drift = {"slot_id": .., "kind": "missing" | "misaligned"}`` forces that defect on that slot.
    ``reworked_from`` = a Piece to re-render with every defect repaired (before/after pairs)."""
    from jewelinspect.config import get_paths, load_config
    from jewelinspect.designs.families import get_family
    from jewelinspect.inspect.decision import decide_confident
    from jewelinspect.policy import load_policy
    from jewelinspect.synth.camera import sample_camera
    from jewelinspect.synth.generator import gt_defects, spec_from_family
    from jewelinspect.synth.pieces import sample_piece
    from jewelinspect.synth.render import Capture, render_capture

    cfg = load_config("synth", "quick")
    if defect_prob is not None:
        cfg = copy.deepcopy(cfg)
        cfg["mix"] = {"clean": 1 - defect_prob, "one": defect_prob * 0.75, "several": defect_prob * 0.25}
    fam = get_family(design_id)
    spec = spec_from_family(fam)
    zmask = cv2.imread(str(get_paths().designs / design_id / "zones.png"), cv2.IMREAD_GRAYSCALE)
    if reworked_from is not None:
        piece = copy.deepcopy(reworked_from)
        piece.state = "reworked"
        for s in spec.slots:
            st = piece.stones[s.slot_id]
            st.present, st.status, st.squash = True, "ok", 1.0
            st.dx, st.dy = 0.2 * st.dx if abs(st.dx) > 0 else st.dx, 0.2 * st.dy if abs(st.dy) > 0 else st.dy
            st.size_factor, st.colour, st.colour_name = 1.0, s.colour, s.colour_name
            st.prongs = ["ok"] * len(st.prongs)
            st.injected = {}
        piece.surface = []
        piece.injected = []
    else:
        piece = sample_piece(fam, spec, zmask, piece_id, rng, cfg)
    if drift:
        st = piece.stones[drift["slot_id"]]
        sl = spec.slot(drift["slot_id"])
        if drift.get("kind", "missing") == "missing":
            st.present, st.status = False, "missing"
        else:
            a = rng.uniform(0, 2 * math.pi)
            st.dx, st.dy = 2.0 * sl.tol_offset * sl.diameter * math.cos(a), 2.0 * sl.tol_offset * sl.diameter * math.sin(a)
            st.status = "misaligned"
    light_id = lighting or str(rng.choice(["L1", "L2", "L4"]))
    cam = sample_camera(rng, cfg)
    cap = Capture(piece_id, light_id, str(rng.choice(["white", "grey_gradient", "black_velvet"])), int(rng.integers(3)),
                  cam, {})
    out = render_capture(fam, spec, piece, cap, cfg["lighting"][light_id], size, cfg["supersample"], rng, cfg["metals"])
    policy = load_policy()
    defects = gt_defects(spec, piece, out.surface, policy)
    decision, reasons, q = decide_confident(defects, policy)
    gt = {"design_id": design_id, "piece_id": piece_id, "lighting": light_id, "gt_decision": decision,
          "slots": out.slots, "defects": [d.model_dump(mode="json") for d in defects], "data_source": "synthetic"}
    return out.image, gt, piece


@dataclass
class LineSimulator:
    design_id: str
    n_pieces: int = 40
    drift_slot: str | None = None
    drift_after: int = 15
    drift_rate: float = 0.8
    drift_kind: str = "missing"
    defect_prob: float = 0.15
    subgroup: int = 5
    seed: int = 7
    size: int = 640
    inspector: object | None = None
    log: list[dict] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.rng = np.random.default_rng(self.seed)
        self.pchart = PChart(self.subgroup, self.drift_after)
        self.monitor = SlotDriftMonitor(window=max(10, self.subgroup * 2), baseline_pieces=self.drift_after)
        if self.inspector is None:
            from jewelinspect.inspect.factory import build_inspector

            self.inspector = build_inspector(self.design_id)

    def step(self, i: int) -> dict:
        drift = None
        if self.drift_slot and i >= self.drift_after and self.rng.random() < self.drift_rate:
            drift = {"slot_id": self.drift_slot, "kind": self.drift_kind}
        img, gt, _ = render_piece(self.design_id, self.rng, f"SIM-{self.design_id}-{i:04d}", self.size,
                                  defect_prob=self.defect_prob, drift=drift)
        res = self.inspector.inspect(img, data_source="simulated-demo", piece_id=f"SIM-{i:04d}")
        defective = res.decision != "PASS"
        self.pchart.add(defective)
        self.monitor.add({v.slot_id: v.status not in ("ok",) for v in res.slots})
        alerts = self.monitor.check()
        rec = {"piece": i + 1, "decision": res.decision, "gt_decision": gt["gt_decision"], "drift_injected": drift is not None,
               "quality_score": res.quality_score, "alerts": alerts, "image": img, "result": res}
        self.log.append({k: v for k, v in rec.items() if k not in ("image", "result")})
        return rec

    def run(self, callback=None) -> dict:
        first_alert = None
        for i in range(self.n_pieces):
            rec = self.step(i)
            if rec["alerts"] and first_alert is None:
                first_alert = {"piece": i + 1, **rec["alerts"][0]}
            if callback:
                callback(i, rec, self)
        return self.summary(first_alert)

    def summary(self, first_alert: dict | None = None) -> dict:
        decisions = [r["decision"] for r in self.log]
        return {"data_source": "simulated-demo", "label": "SIMULATION", "design_id": self.design_id,
                "n_pieces": len(self.log), "drift_slot": self.drift_slot, "drift_after": self.drift_after,
                "drift_rate": self.drift_rate, "first_alert": first_alert, "pchart": self.pchart.points(),
                "pchart_limits": self.pchart.limits(), "decision_mix": {d: decisions.count(d) for d in set(decisions)},
                "first_pass_yield": decisions.count("PASS") / max(len(decisions), 1)}
