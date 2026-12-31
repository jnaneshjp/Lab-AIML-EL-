"""The inspection pipeline (spec §1): image + design spec → InspectionResult.

Stages, each timed (``latency_ms``):
 1 quality gate        → blur / exposure / glare / blank flags
 2 aruco               → optional tray rectification and mm per pixel (if markers are visible)
 3 segment             → piece mask (also: two pieces? piece cut off by the frame?)
 3b preprocess         → colour constancy + CLAHE
 4 detect              → stones, empty settings, prong defects, scratches (YOLO or classical)
 5 register            → design frame → image homography (Strategy B geometry, Strategy A appearance)
 6 verify              → Hungarian slot matching, tolerances, count check (+ stage-2 opinions)
 7 anomaly             → one-class anomaly map masked to metal/setting zones (if a model is loaded)
 8 aggregate+severity  → one defect list with severities and a quality score
 9 decide              → PASS/REVIEW/REWORK/REJECT with decision-relevant uncertainty, actions, reasons

Components are pluggable objects so the walking skeleton (classical detector, no stage-2, no anomaly
model) and the full system share exactly the same code path. A missing model never crashes the
pipeline: it is reported in ``model_versions`` and the stage falls back.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

import cv2
import numpy as np

from jewelinspect.config import config_hash, get_paths, load_config
from jewelinspect.designs.spec_io import load_spec
from jewelinspect.inspect.actions import actions_for
from jewelinspect.inspect.aggregate import anomaly_defects, box_defects, deduplicate, slot_defects
from jewelinspect.inspect.decision import decide
from jewelinspect.inspect.uncertainty import global_triggers
from jewelinspect.inspect.verify import verify_slots
from jewelinspect.models.classical import find_stones
from jewelinspect.policy import load_policy
from jewelinspect.preprocess.color import normalise
from jewelinspect.preprocess.glare import glare_mask
from jewelinspect.preprocess.quality import quality_flags, quality_metrics
from jewelinspect.preprocess.register import RegResult, apply_h, local_scale, register_geometry
from jewelinspect.preprocess.segment import piece_mask
from jewelinspect.schemas import DesignSpec, Detection, InspectionResult, Policy

log = logging.getLogger(__name__)


class DetectorLike(Protocol):
    name: str
    version: str

    def detect(self, img: np.ndarray, spec: DesignSpec, piece: np.ndarray | None) -> list[Detection]: ...


class ClassicalDetector:
    """Wraps the template-matching finder (no learned weights)."""

    name = "classical"
    version = "1"

    def detect(self, img: np.ndarray, spec: DesignSpec, piece: np.ndarray | None) -> list[Detection]:
        return find_stones(img, spec, piece)


@dataclass
class Artefacts:
    """Intermediate images kept for overlays, the GUI and error analysis."""

    image: np.ndarray | None = None
    normalised: np.ndarray | None = None
    glare: np.ndarray | None = None
    piece: np.ndarray | None = None
    anomaly_map: np.ndarray | None = None
    H: np.ndarray | None = None
    detections: list[Detection] = field(default_factory=list)
    reg: RegResult | None = None
    extra: dict[str, Any] = field(default_factory=dict)


# called as each stage finishes: (stage name, milliseconds, artefacts so far)
StageCallback = Callable[[str, float, Artefacts], None]


def load_image(src: np.ndarray | str | Path) -> np.ndarray | None:
    if isinstance(src, np.ndarray):
        return src if src.ndim == 3 else cv2.cvtColor(src, cv2.COLOR_GRAY2BGR)
    try:
        data = np.fromfile(str(src), dtype=np.uint8)  # works with non-ASCII paths on Windows
        img = cv2.imdecode(data, cv2.IMREAD_COLOR) if data.size else None
    except (OSError, ValueError):
        img = None
    return img


class Inspector:
    def __init__(self, spec: DesignSpec, policy: Policy | None = None, cfg: dict | None = None,
                 designs_root: Path | None = None, detector: DetectorLike | None = None, stage2=None,
                 anomaly=None, registration: str = "auto", use_glare: bool = True, use_clahe: bool = True,
                 drop_empty_class: bool = False):
        self.spec = spec
        self.policy = policy or load_policy()
        self.cfg = cfg or load_config("default")
        self.pre = self.cfg["preprocess"]
        root = Path(designs_root) if designs_root else get_paths().designs
        zpath = root / spec.design_id / (spec.zone_mask or "zones.png")
        self.zmask = cv2.imread(str(zpath), cv2.IMREAD_GRAYSCALE) if zpath.exists() else None
        gpath = root / spec.design_id / (spec.golden_images[0] if spec.golden_images else "golden_L1.jpg")
        self.golden = cv2.imread(str(gpath)) if gpath.exists() else None
        self.detector = detector or ClassicalDetector()
        self.stage2 = stage2
        self.anomaly = anomaly
        self.registration = registration
        self.use_glare = use_glare
        self.use_clahe = use_clahe
        self.drop_empty_class = drop_empty_class  # ablation H2: behave as if the detector had no empty_setting class
        self.warnings: list[str] = []
        self._piece = None
        self._rotation_prior = 0.0
        self.registrar_a = None
        if self.golden is not None and registration in ("auto", "A"):
            from jewelinspect.preprocess.register_appearance import AppearanceRegistrar

            self.registrar_a = AppearanceRegistrar(spec, self.golden, self.zmask, use_clahe=use_clahe)

    @classmethod
    def for_design(cls, design_id: str, designs_root: Path | None = None, **kw) -> Inspector:
        return cls(load_spec(design_id, designs_root), designs_root=designs_root, **kw)

    def model_versions(self) -> dict[str, str]:
        mv = {"detector": f"{self.detector.name}:{self.detector.version}"}
        mv["stage2"] = f"{self.stage2.name}:{self.stage2.version}" if self.stage2 else "none (dark-seat heuristic)"
        mv["anomaly"] = f"{self.anomaly.name}:{self.anomaly.version}" if self.anomaly else "none"
        mv["registration"] = self.registration
        return mv

    def config_hash(self) -> str:
        return config_hash(self.policy.model_dump(mode="json"), self.cfg.get("inspect", {}), self.pre,
                           self.model_versions(), {"glare": self.use_glare, "clahe": self.use_clahe,
                                                   "drop_empty_class": self.drop_empty_class})

    # -----------------------------------------------------------------------------------------
    def inspect(self, image: np.ndarray | str | Path, **kw) -> InspectionResult:
        return self.inspect_full(image, **kw)[0]

    def inspect_full(self, image: np.ndarray | str | Path, *, piece_id: str | None = None,
                     batch_id: str | None = None, data_source: str = "synthetic", image_path: str | None = None,
                     parent_inspection_id: str | None = None,
                     on_stage: StageCallback | None = None) -> tuple[InspectionResult, Artefacts]:
        """Inspect one image. ``on_stage(name, ms, artefacts)`` is called as each stage finishes, so the web app
        can show real progress; it only watches (it runs outside the timed sections and returns nothing)."""
        lat: dict[str, float] = {}
        art = Artefacts()
        spec, pol = self.spec, self.policy
        t_all = time.perf_counter()
        base = dict(design_id=spec.design_id, design_version=spec.version, piece_id=piece_id, batch_id=batch_id,
                    data_source=data_source, parent_inspection_id=parent_inspection_id,
                    image_path=image_path or (str(image) if not isinstance(image, np.ndarray) else None),
                    expected_count=spec.expected_count, model_versions=self.model_versions(),
                    config_hash=self.config_hash())

        def tick(name: str, t0: float) -> float:
            lat[name] = round((time.perf_counter() - t0) * 1000, 1)
            if on_stage is not None:
                on_stage(name, lat[name], art)
            return time.perf_counter()

        t = time.perf_counter()
        img = load_image(image)
        if img is None or img.size == 0:
            res = InspectionResult(**base, found_count=0, decision="REVIEW", error="image could not be read",
                                   decision_reasons=["REVIEW: image could not be read (corrupt or unsupported file)"],
                                   quality_flags=["unreadable"], actions=["Send to a human inspector: retake the photo."])
            res.latency_ms = {"total": round((time.perf_counter() - t_all) * 1000, 1)}
            return res, art
        art.image = img
        h, w = img.shape[:2]
        base["image_size"] = (w, h)
        t = tick("load", t)

        # 2 ArUco tray (optional): scale, orientation, and marker regions to exclude from the piece
        from jewelinspect.preprocess.aruco import detect_markers, marker_mask, tray_info

        tray_cfg = self.cfg.get("tray", {})
        frame_mm = tray_cfg.get("frame_mm_synthetic", 40.0) if data_source == "synthetic"             else tray_cfg.get("frame_mm_real", 128.0)
        found = detect_markers(img)
        exclude = marker_mask(img.shape, found) if found else None
        tray = tray_info(img, frame_mm) if found else None
        self._rotation_prior = tray.rotation_deg if tray is not None and tray.rotation_deg is not None else 0.0
        t = tick("aruco", t)
        # 1 quality gate + 3 segmentation (segmentation first so glare is measured on the piece)
        pmask, pinfo = piece_mask(img, exclude=exclude)
        art.piece = pmask
        self._piece = pmask
        qm = quality_metrics(img, self.pre, pmask)
        flags = quality_flags(qm, self.pre)
        if pinfo["n_components"] > 1:
            flags.append("multiple_pieces")
        if pinfo["touches_border"] and pinfo["area_frac"] > 0.02:
            flags.append("touches_border")  # rings' shanks often do; out_of_frame is decided after registration
        if pinfo["area_frac"] < 0.003 and "blank" not in flags:
            flags.append("no_piece_found")
        qm.update({"piece_area_frac": pinfo["area_frac"], "n_components": float(pinfo["n_components"])})
        if tray is not None:
            qm.update({"tray_markers": float(len(tray.found_ids)), "tray_rotation_deg": float(tray.rotation_deg or 0.0)})
            if tray.mm_per_px:
                qm["mm_per_px"] = float(tray.mm_per_px)
        art.glare = glare_mask(img, self.pre) if self.use_glare else np.zeros(img.shape[:2], np.uint8)
        t = tick("quality+segment", t)
        if "blank" in flags:
            res = InspectionResult(**base, found_count=0, decision="REVIEW", quality_flags=flags, quality_metrics=qm,
                                   decision_reasons=["REVIEW: image is blank (no usable content)"],
                                   actions=["Send to a human inspector: retake the photo."])
            res.latency_ms = {**lat, "total": round((time.perf_counter() - t_all) * 1000, 1)}
            return res, art

        # 4 detection on the colour-normalised image
        norm = normalise(img, self.pre, use_clahe=self.use_clahe)
        art.normalised = norm
        t = tick("preprocess", t)
        dets = self.detector.detect(img, spec, pmask)  # detectors do their own normalisation
        if self.drop_empty_class:
            dets = [d for d in dets if d.cls != "empty_setting"]
        art.detections = dets
        stone_like = [d for d in dets if d.cls in ("stone", "empty_setting")]
        defect_boxes = [d for d in dets if d.cls in ("prong_defect", "scratch")]
        t = tick("detect", t)

        # 5 registration
        reg = self._register(img, dets)
        art.reg = reg
        reg_schema = reg.to_schema(pol.uncertainty.reg_max_residual, pol.uncertainty.reg_min_inlier_ratio,
                                   pol.uncertainty.reg_min_silhouette_iou)
        t = tick("register", t)
        if reg.H is None:
            triggers = ["registration failed: the design could not be located in the image"]
            if not stone_like:
                triggers.append("no stones or settings detected")
            decision, reasons, q, info = decide([], pol, triggers)
            res = InspectionResult(**base, found_count=sum(d.cls == "stone" for d in stone_like), decision=decision,
                                   decision_reasons=reasons, quality_flags=flags, quality_metrics=qm,
                                   registration=reg_schema, quality_score=q,
                                   uncertainty={"triggers": triggers, "notes": []},
                                   actions=actions_for([], decision, reasons))
            res.latency_ms = {**lat, "total": round((time.perf_counter() - t_all) * 1000, 1)}
            return res, art
        art.H = reg.H
        # out of frame = part of the STONE LAYOUT (not just the shank) lies outside the photo
        xy = np.array([(s_.x, s_.y) for s_ in spec.slots], np.float64)
        p_img = apply_h(reg.H, xy)
        r_img = 0.6 * np.array([s_.diameter for s_ in spec.slots]) * local_scale(reg.H, xy)
        outside = (p_img[:, 0] - r_img < 0) | (p_img[:, 1] - r_img < 0) | (p_img[:, 0] + r_img > w) | (p_img[:, 1] + r_img > h)
        if outside.any():
            flags.append("out_of_frame")
            qm["slots_outside_frame"] = float(outside.sum())

        # 7 anomaly map (optional). It does not depend on the policy, so it is computed once and cached.
        regions: list[dict] = []
        anomaly_score = None
        if self.anomaly is not None:
            try:
                amap, regions, anomaly_score = self.anomaly.score(img, reg.H, spec, self.zmask, art.glare, pmask)
                art.anomaly_map = amap
            except Exception as exc:  # noqa: BLE001 - a broken optional model must not crash an inspection
                log.warning("anomaly model failed: %s", exc)
                self.warnings.append(f"anomaly model failed ({type(exc).__name__}); inspected without it")
        t = tick("anomaly", t)
        art.extra["front"] = {"base": base, "flags": flags, "qm": qm, "reg": reg, "defect_boxes": defect_boxes,
                              "regions": regions, "anomaly_score": anomaly_score, "lat": dict(lat),
                              "s2cache": {}, "vcache": {}}
        res = self._back_half(art, pol, t_all=t_all, on_stage=on_stage)
        return res, art

    def reinspect(self, art: Artefacts, policy: Policy) -> InspectionResult:
        """Re-run stages 6, 8 and 9 (verification, aggregation, decision) under another policy, reusing the
        cached detections, registration, anomaly map and stage-2 opinions. Used by ``calibrate``."""
        front = art.extra.get("front")
        if front is None or art.H is None:
            raise ValueError("reinspect needs the artefacts of a completed inspection with a registration")
        return self._back_half(art, policy, t_all=time.perf_counter())

    def _back_half(self, art: Artefacts, pol: Policy, t_all: float,
                   on_stage: StageCallback | None = None) -> InspectionResult:
        spec = self.spec
        f = art.extra["front"]
        base, flags, qm, reg = f["base"], f["flags"], f["qm"], f["reg"]
        lat = dict(f["lat"])
        img = art.image
        base = dict(base, config_hash=config_hash(pol.model_dump(mode="json"), self.cfg.get("inspect", {}), self.pre,
                                                  self.model_versions(), {"glare": self.use_glare, "clahe": self.use_clahe,
                                                                          "drop_empty_class": self.drop_empty_class}))
        reg_schema = reg.to_schema(pol.uncertainty.reg_max_residual, pol.uncertainty.reg_min_inlier_ratio,
                                   pol.uncertainty.reg_min_silhouette_iou)
        t = time.perf_counter()
        # 6 slot verification (+ stage-2 second opinions, memoised per slot so a re-run is cheap)
        s2 = _MemoStage2(self.stage2, f["s2cache"]) if self.stage2 is not None else None
        vc = f["vcache"]
        if "norm" not in vc:
            vc["norm"] = normalise(img, self.pre, use_clahe=False)
        verdicts, extras, ctx = verify_slots(img, spec, reg.H, art.detections, pol, art.glare, stage2=s2,
                                             preprocess_cfg=self.pre, norm_img=vc["norm"], cache=vc)
        art.extra["slot_context"] = ctx
        art.extra["verdicts"] = verdicts  # so a progress watcher can draw the slot rings
        lat["verify"] = round((time.perf_counter() - t) * 1000, 1)
        if on_stage is not None:
            on_stage("verify", lat["verify"], art)
        t = time.perf_counter()
        # 8 aggregation + severity
        slot_xy = {v.slot_id: (v.expected_xy[0], v.expected_xy[1], v.expected_diameter) for v in verdicts}
        defects = slot_defects(verdicts, spec, pol)
        defects += box_defects(f["defect_boxes"], reg.H, spec, self.zmask, pol, slot_xy, start=len(defects))
        defects += anomaly_defects(self._anomaly_regions(f["regions"], verdicts, pol), pol, start=len(defects))
        defects = deduplicate(defects)
        lat["aggregate"] = round((time.perf_counter() - t) * 1000, 1)
        t = time.perf_counter()
        # 9 decision
        found = sum(1 for v in verdicts if v.observed is not None and v.observed.cls == "stone")
        triggers, notes = global_triggers(pol, flags, reg_schema, verdicts, len(extras), spec.expected_count)
        decision, reasons, q, info = decide(defects, pol, triggers)
        notes += info["notes"] + [f"warning: {w}" for w in self.warnings]
        acts = actions_for([d for d in defects if not d.uncertain or decision == "REVIEW"], decision, reasons)
        lat["decide"] = round((time.perf_counter() - t) * 1000, 1)
        if on_stage is not None:
            on_stage("decide", lat["decide"], art)
        lat["total"] = round(sum(v for k, v in lat.items() if k != "total"), 1)
        return InspectionResult(
            **base, registration=reg_schema, quality_flags=flags, quality_metrics=qm, found_count=found,
            slots=verdicts, defects=defects, extra_detections=extras, quality_score=q, decision=decision,
            decision_reasons=reasons, actions=acts, anomaly_score=f["anomaly_score"], latency_ms=lat,
            uncertainty={"triggers": triggers, "notes": notes, "decision_if_defect": info["decision_if_defect"],
                         "decision_if_not_defect": info["decision_if_not_defect"]})

    @staticmethod
    def _anomaly_regions(regions: list[dict], verdicts, pol: Policy) -> list[dict]:
        """Drop regions already explained by a logical slot defect (no double counting) and mark regions whose
        score is only just above threshold as uncertain (``anomaly_band``, in multiples of the threshold)."""
        bad_slots = {v.slot_id for v in verdicts if v.status != "ok"}
        lo, hi = pol.uncertainty.anomaly_band
        out = []
        for r in regions:
            if r.get("slot_id") in bad_slots:
                continue
            ratio = r["score"] / max(r["threshold"], 1e-9)
            out.append(dict(r, uncertain=bool(hi > lo and lo <= ratio < hi)))
        return out

    def _register(self, img: np.ndarray, dets: list[Detection]) -> RegResult:
        """Collect registration hypotheses and keep the one the evidence supports best.

        Hypotheses: Strategy B (geometry) and its symmetric alternatives, Strategy A (appearance), and
        "A+B" (A as the coarse start, refined by trimmed ICP on the detected stones). Each is judged by
        ``silhouette IoU + 0.25 x slot support``: the metal outline does not depend on detection quality,
        and the slot support rewards hypotheses that put detected stones on spec slots. Hypotheses rotated
        more than 45 degrees from the expected orientation are dropped. The rule was chosen on the *quick*
        train/val images (DECISIONS D35), never on test data."""
        from jewelinspect.preprocess.register import (
            _refine,
            angle_diff,
            rotation_deg,
            silhouette_iou,
            slot_support,
        )

        h, w = img.shape[:2]
        if self.registration == "none":
            # ablation: assume the image is the design frame scaled to the image size
            s = w / float(self.spec.canonical_size)
            return RegResult(np.diag([s, s, 1.0]), "none", 0.0, 1.0, self.spec.expected_count)
        results: list[RegResult] = []
        rb = ra = None
        if self.registration in ("auto", "B"):
            rb = register_geometry(self.spec, dets, (w, h), appearance_score=self._colour_score(img),
                                   rotation_center_deg=self._rotation_prior)
            if rb.H is not None:
                results.append(rb)
        if self.registration in ("auto", "A") and self.registrar_a is not None:
            ra = self.registrar_a.register(img, self._piece, dets, self._rotation_prior)
            if ra.H is not None:
                results.append(ra)
        if not results:
            return RegResult(None, self.registration, float("inf"), 0.0, 0)
        if self.spec.expected_count == 1:
            # single-stone design: B aligns on the stone itself and can never see it misaligned,
            # so a well-supported appearance registration (A) wins.
            if ra is not None and ra.H is not None and ra.inlier_ratio >= 1.0:
                return ra
            return results[0]
        if self.registration != "auto":
            r = results[0]
            if self._piece is not None:
                r.silhouette_iou = silhouette_iou(r.H, self._design_mask(), self._piece)
            return r
        # --- auto: judge every hypothesis the same way ---
        hyps: list[tuple[str, np.ndarray]] = []
        if rb is not None and rb.H is not None:
            hyps.append(("B-geometry", rb.H))
            hyps += [("B-geometry(sym)", Ha) for Ha in rb.alternatives]
        if ra is not None and ra.H is not None:
            hyps.append((ra.method, ra.H))
            stones = [d for d in dets if d.cls in ("stone", "empty_setting")]
            if len(stones) >= 2:
                xy = np.array([(s_.x, s_.y) for s_ in self.spec.slots], np.float64)
                dd = np.array([s_.diameter for s_ in self.spec.slots], np.float64)
                Hr, *_ = _refine(ra.H.copy(), xy, dd, np.array([d.centre for d in stones], np.float64), 0.45,
                                 det_d=np.array([d.diameter for d in stones], np.float64))
                hyps.append(("A+B-icp", Hr))
        dmask = self._design_mask()
        scored = []
        for name, H in hyps:
            if not np.isfinite(H).all():
                continue
            iou = silhouette_iou(H, dmask, self._piece) if self._piece is not None else 0.0
            sup, res = slot_support(H, self.spec, dets)
            scored.append({"name": name, "H": H, "iou": iou, "support": sup, "residual": res,
                           "score": iou + 0.25 * sup,
                           "rot_dev": angle_diff(rotation_deg(H), self._rotation_prior)})
        plausible = [c for c in scored if c["rot_dev"] <= 45.0] or scored
        if not plausible:
            return RegResult(None, "auto", float("inf"), 0.0, 0)
        plausible.sort(key=lambda c: -c["score"])
        best = plausible[0]
        # ambiguous: a hypothesis that puts the slots somewhere else scores almost as well
        xy = np.array([(s_.x, s_.y) for s_ in self.spec.slots], np.float64)
        dd = np.array([s_.diameter for s_ in self.spec.slots], np.float64) * local_scale(best["H"], xy)
        pb = apply_h(best["H"], xy)
        ambiguous = any(c["score"] >= best["score"] - 0.02 and
                        float(np.mean(np.linalg.norm(apply_h(c["H"], xy) - pb, axis=1) / dd)) > 0.25
                        for c in plausible[1:])
        n = len(self.spec.slots)
        out = RegResult(best["H"], best["name"], best["residual"], best["support"], int(round(best["support"] * n)),
                        ambiguous, [{k: v for k, v in c.items() if k != "H"} for c in scored])
        out.silhouette_iou = best["iou"]
        return out

    def _design_mask(self) -> np.ndarray:
        if self.zmask is not None:
            return (self.zmask > 0).astype(np.uint8)
        if self.registrar_a is not None:
            return self.registrar_a.design_mask
        return np.ones((self.spec.canonical_size, self.spec.canonical_size), np.uint8)

    def _colour_score(self, img: np.ndarray):
        """Tie-breaker for symmetric layouts whose stones differ in colour (e.g. Navratna):
        mean CIEDE2000 between the photo and the spec colour at each projected slot (lower = better)."""
        if len({s.colour for s in self.spec.slots}) < 3:
            return None
        from jewelinspect.inspect.verify import disc_lab_mean
        from jewelinspect.preprocess.color import bgr_to_lab_float, delta_e, gray_world, hex_to_lab
        from jewelinspect.preprocess.register import apply_h, local_scale

        lab = bgr_to_lab_float(gray_world(img))
        xy = np.array([(s.x, s.y) for s in self.spec.slots])
        refs = [hex_to_lab(s.colour) for s in self.spec.slots]

        def score(H: np.ndarray) -> float:
            p = apply_h(H, xy)
            r = 0.25 * np.array([s.diameter for s in self.spec.slots]) * local_scale(H, xy)
            des = []
            for (x, y), rr, ref in zip(p, r, refs):
                m = disc_lab_mean(lab, x, y, rr)
                if m is not None:
                    des.append(delta_e(m, ref))
            return float(np.mean(des)) if des else 1e9

        return score


class _MemoStage2:
    """Caches stage-2 answers per slot for one image, so a policy re-run does not re-run the CNN."""

    def __init__(self, inner, cache: dict):
        self.inner = inner
        self.cache = cache
        self.name = inner.name
        self.version = inner.version

    def predict_slot(self, img, xy, dexp, slot, features=None):
        key = slot.slot_id
        if key not in self.cache:
            self.cache[key] = self.inner.predict_slot(img, xy, dexp, slot, features=features)
        return self.cache[key]
