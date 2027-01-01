"""Data contracts shared by every module (pydantic v2).

Why pydantic: these objects cross module boundaries (generator → dataset → inspection → database
→ GUI → PDF). Validating them in one place means a bad spec or a malformed result fails loudly at
the boundary instead of silently corrupting a metric later. ``model_dump_json`` also gives us the
InspectionResult JSON file for free.

Coordinate convention: image pixels, x to the right, y down. The *design frame* is the design's
canonical reference image of ``canonical_size`` × ``canonical_size`` pixels.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

DataSource = Literal["synthetic", "real", "simulated-demo"]
Role = Literal["centre", "side", "accent"]
Shape = Literal["round", "oval", "marquise", "pear", "princess", "cabochon"]
ZoneKind = Literal["centre_setting", "setting", "metal_front", "metal_edge"]
SpecSource = Literal["synthetic-cad", "golden-image", "cad-import"]
SlotStatus = Literal["ok", "missing", "misaligned", "tilted", "wrong_stone", "prong_defect", "unverified"]
DefectType = Literal[
    "missing_stone",
    "misaligned_stone",
    "wrong_stone",
    "tilted_stone",
    "prong_defect",
    "scratch",
    "surface_anomaly",
]
Level = Literal["minor", "major", "critical"]
Decision = Literal["PASS", "REVIEW", "REWORK", "REJECT"]
DetClass = Literal["stone", "empty_setting", "prong_defect", "scratch"]

DET_CLASSES: tuple[str, ...] = ("stone", "empty_setting", "prong_defect", "scratch")
SLOT_STATUSES: tuple[str, ...] = ("ok", "missing", "misaligned", "tilted", "wrong_stone", "prong_defect",
                                  "unverified")
# Stage-2 classifier labels (the spec's list; "empty" corresponds to slot status "missing").
STAGE2_LABELS: tuple[str, ...] = ("ok", "empty", "misaligned", "tilted", "wrong_stone", "prong_defect")
DECISIONS: tuple[str, ...] = ("PASS", "REVIEW", "REWORK", "REJECT")
# Which defect type each non-ok slot status produces.
STATUS_TO_DEFECT: dict[str, str] = {
    "missing": "missing_stone",
    "misaligned": "misaligned_stone",
    "wrong_stone": "wrong_stone",
    "tilted": "tilted_stone",
    "prong_defect": "prong_defect",
}

BBox = tuple[float, float, float, float]  # x1, y1, x2, y2 in image pixels


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def new_id(prefix: str) -> str:
    """Short unique id such as ``INS-3f9a1c2b``."""
    return f"{prefix}-{uuid.uuid4().hex[:8]}"


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)


# --------------------------------------------------------------------------------------------
# Design specification (S1)
# --------------------------------------------------------------------------------------------
class Slot(_Model):
    """One place in the design where a stone must sit."""

    slot_id: str
    role: Role
    shape: Shape = "round"
    x: float  # centre, design-frame px
    y: float
    diameter: float = Field(gt=0)  # design-frame px; for elongated shapes the major-axis length
    aspect: float = Field(default=1.0, gt=0, le=1.0)  # minor/major axis ratio (1 for round)
    angle: float = 0.0  # orientation of the major axis, degrees
    colour: str = "#F2F4F8"  # spec stone colour as hex
    colour_name: str = "white"
    prong_count: int = Field(default=4, ge=0, le=8)
    tol_offset: float = Field(gt=0)  # allowed centre offset, fraction of diameter
    tol_size: float = Field(gt=0)  # allowed |diameter ratio - 1|
    zone_id: str

    @field_validator("colour")
    @classmethod
    def _hex(cls, v: str) -> str:
        v = v.strip()
        if not (v.startswith("#") and len(v) == 7):
            raise ValueError(f"colour must be '#RRGGBB', got {v!r}")
        int(v[1:], 16)
        return v.upper()


class Zone(_Model):
    """A region of the piece with its own severity weight (setting vs visible metal etc.)."""

    zone_id: str
    kind: ZoneKind
    label_value: int = Field(ge=1, le=255)  # pixel value of this zone in zones.png
    polygon: list[tuple[float, float]] | None = None
    mask_path: str | None = None


class DesignSpec(_Model):
    """The stored design specification: the inspection reference (Gap 3)."""

    design_id: str
    name: str
    family: str
    category: str = "ring"
    version: int = Field(default=1, ge=1)
    source: SpecSource = "synthetic-cad"
    canonical_size: int = Field(default=1024, gt=0)
    mm_per_px: float | None = None
    symmetry_order: int = Field(default=1, ge=1)
    metal: str = "yellow_gold"
    golden_images: list[str] = Field(default_factory=list)
    zone_mask: str | None = None
    slots: list[Slot]
    zones: list[Zone]
    held_out: bool = False
    notes: str = ""

    @property
    def expected_count(self) -> int:
        return len(self.slots)

    def slot(self, slot_id: str) -> Slot:
        for s in self.slots:
            if s.slot_id == slot_id:
                return s
        raise KeyError(slot_id)

    def zone(self, zone_id: str) -> Zone:
        for z in self.zones:
            if z.zone_id == zone_id:
                return z
        raise KeyError(zone_id)


# --------------------------------------------------------------------------------------------
# Observations and verdicts
# --------------------------------------------------------------------------------------------
class Detection(_Model):
    """A raw box from a detector (YOLO, classical finder or SAHI) before slot assignment."""

    cls: DetClass
    bbox: BBox
    conf: float = Field(ge=0.0, le=1.0)
    source: str = "detector"

    @property
    def centre(self) -> tuple[float, float]:
        x1, y1, x2, y2 = self.bbox
        return ((x1 + x2) / 2.0, (y1 + y2) / 2.0)

    @property
    def diameter(self) -> float:
        x1, y1, x2, y2 = self.bbox
        return float(max(x2 - x1, y2 - y1))


class StoneObservation(_Model):
    """A stone or empty seat observed in the image, optionally assigned to a slot."""

    slot_id: str | None = None
    cls: Literal["stone", "empty_setting"] = "stone"
    bbox: BBox
    centre: tuple[float, float]
    diameter: float
    confidence: float = Field(ge=0.0, le=1.0)
    source: Literal["detector", "classical", "projected", "gt"] = "detector"
    features: dict[str, float] = Field(default_factory=dict)


class SlotVerdict(_Model):
    """The system's conclusion about one spec slot."""

    slot_id: str
    role: Role
    status: SlotStatus
    expected_xy: tuple[float, float]  # projected slot centre in image px
    expected_diameter: float  # projected diameter in image px
    observed: StoneObservation | None = None
    offset_norm: float | None = None  # centre offset ÷ expected diameter
    diam_ratio: float | None = None
    delta_e: float | None = None
    confidences: dict[str, float] = Field(default_factory=dict)  # detector / classifier / geometry
    stage2_probs: dict[str, float] = Field(default_factory=dict)
    features: dict[str, float] = Field(default_factory=dict)  # per-stone features (S2), same code as training
    uncertain: bool = False
    uncertain_alt_status: SlotStatus | None = None  # the status we would assign if the doubt resolves
    reasons: list[str] = Field(default_factory=list)


class Defect(_Model):
    """One finding with its severity (Gap 5)."""

    defect_id: str
    type: DefectType
    slot_id: str | None = None
    zone_id: str | None = None
    role: Role | None = None
    bbox: BBox | None = None
    mask_path: str | None = None
    extent: float = Field(default=1.0, ge=0.0, le=1.0)
    severity: float = Field(default=0.0, ge=0.0, le=1.0)
    level: Level = "minor"
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    source_module: str = "slot_verification"
    reworkable: bool = True
    uncertain: bool = False
    evidence: str = ""


class Registration(_Model):
    """How the image was aligned to the design frame, and how much we trust it."""

    method: str = "none"
    residual_norm: float = float("inf")  # robust slot residual ÷ expected diameter
    inlier_ratio: float = 0.0
    ok: bool = False
    ambiguous: bool = False
    n_matched: int = 0
    silhouette_iou: float | None = None  # warped design outline vs segmented piece (1 = perfect)
    H: list[list[float]] | None = None  # 3×3 design-frame → image homography

    @field_validator("residual_norm", mode="before")
    @classmethod
    def _null_is_infinite(cls, v: float | None) -> float:
        # JSON has no infinity: pydantic writes "no registration" (inf) as null, so null must read back as inf,
        # otherwise a stored blank or unreadable photo could never be opened again
        return float("inf") if v is None else float(v)


class Uncertainty(_Model):
    triggers: list[str] = Field(default_factory=list)  # global triggers (each forces REVIEW)
    notes: list[str] = Field(default_factory=list)  # uncertainty that did not change the decision
    decision_if_defect: Decision | None = None
    decision_if_not_defect: Decision | None = None


class InspectionResult(_Model):
    """Everything one inspection produced; saved as JSON, in SQLite, and shown in GUI/PDF."""

    inspection_id: str = Field(default_factory=lambda: new_id("INS"))
    timestamp: str = Field(default_factory=_now)
    design_id: str
    design_version: int
    piece_id: str | None = None
    batch_id: str | None = None
    parent_inspection_id: str | None = None
    data_source: DataSource
    image_path: str | None = None
    image_size: tuple[int, int] | None = None  # (width, height)
    overlay_paths: dict[str, str] = Field(default_factory=dict)
    registration: Registration = Field(default_factory=Registration)
    quality_flags: list[str] = Field(default_factory=list)
    quality_metrics: dict[str, float] = Field(default_factory=dict)
    expected_count: int
    found_count: int
    slots: list[SlotVerdict] = Field(default_factory=list)
    defects: list[Defect] = Field(default_factory=list)
    extra_detections: list[Detection] = Field(default_factory=list)
    quality_score: float = Field(default=100.0, ge=0.0, le=100.0)
    decision: Decision
    decision_reasons: list[str] = Field(default_factory=list)
    uncertainty: Uncertainty = Field(default_factory=Uncertainty)
    actions: list[str] = Field(default_factory=list)
    anomaly_score: float | None = None
    latency_ms: dict[str, float] = Field(default_factory=dict)
    model_versions: dict[str, str] = Field(default_factory=dict)
    config_hash: str = ""
    error: str | None = None  # set when the input could not be inspected (e.g. corrupt file)


class ReviewRecord(_Model):
    """A human reviewer's final call on an inspection (human-in-the-loop, O5/S4)."""

    review_id: str = Field(default_factory=lambda: new_id("REV"))
    inspection_id: str
    reviewer: str
    original_decision: Decision
    final_decision: Literal["PASS", "REWORK", "REJECT"]
    note: str = ""
    timestamp: str = Field(default_factory=_now)
    data_source: DataSource = "real"

    @property
    def is_override(self) -> bool:
        return self.original_decision != "REVIEW" and self.original_decision != self.final_decision


# --------------------------------------------------------------------------------------------
# Policy (configs/policy.yaml). Every value is an assumption documented in docs/POLICY.md.
# --------------------------------------------------------------------------------------------
class DefectPolicy(_Model):
    base: float = Field(ge=0.0, le=1.0)
    reworkable: bool = True


class NonReworkableRule(_Model):
    all_of: list[DefectType]
    same_slot: bool = True
    role: Role | None = None


class LevelPolicy(_Model):
    major: float = Field(gt=0.0, lt=1.0)
    critical: float = Field(gt=0.0, le=1.0)

    @model_validator(mode="after")
    def _order(self) -> LevelPolicy:
        if not self.major < self.critical:
            raise ValueError("levels.major must be < levels.critical")
        return self


class DecisionPolicy(_Model):
    max_critical_before_reject: int = Field(ge=1)
    pass_min_quality: float = Field(ge=0.0, le=100.0)


class ExtentPolicy(_Model):
    scratch_ref_length: float = Field(gt=0)  # scratch length (fraction of canonical size) with extent 1
    anomaly_ref_area: float = Field(gt=0)  # anomaly area (fraction of piece area) with extent 1
    min_extent: float = Field(default=0.1, ge=0.0, le=1.0)


class CostPolicy(_Model):
    escape: float
    false_reject: float
    false_rework: float
    under_reject: float
    review: float


class VerificationPolicy(_Model):
    match_gate: float = Field(gt=0)  # max centre distance ÷ expected diameter to accept a match
    colour_de_tol: float = Field(gt=0)  # ΔE2000 above which a stone is the wrong colour
    colour_de_tol_by_colour: dict[str, float] = Field(default_factory=dict)  # per spec colour name (overrides the global)
    colour_rank_check: bool = True  # wrong if another slot's spec colour is clearly closer
    colour_rank_margin: float = Field(default=5.0, ge=0)
    use_stage2: bool = True
    stage2_min_prob: float = Field(default=0.6, ge=0.0, le=1.0)


class UncertaintyPolicy(_Model):
    det_conf_band: tuple[float, float]
    stage2_margin_min: float = Field(ge=0.0, le=1.0)
    geometry_band: float = Field(ge=0.0, le=1.0)  # ± fraction of a tolerance treated as borderline
    reg_max_residual: float = Field(gt=0)
    reg_min_inlier_ratio: float = Field(ge=0.0, le=1.0)
    reg_min_silhouette_iou: float = Field(default=0.6, ge=0.0, le=1.0)  # outline overlap below this -> REVIEW
    glare_in_slot_max: float = Field(ge=0.0, le=1.0)
    glare_in_slot_measure_max: float = Field(default=0.15, ge=0.0, le=1.0)  # size/colour unreliable above this
    anomaly_band: tuple[float, float]
    max_extra_detections: int = Field(ge=0)
    extra_min_conf: float = Field(default=0.75, ge=0.0, le=1.0)  # only confident unmatched stones count as extra
    count_mismatch_frac: float = Field(ge=0.0, le=1.0)
    quality_flag_triggers: list[str] = Field(default_factory=list)
    tta_instability: bool = False


class Policy(_Model):
    """Validated view of configs/policy.yaml."""

    version: int = 1
    note: str = ""
    role_weight: dict[Role, float]
    zone_weight: dict[ZoneKind, float]
    defects: dict[DefectType, DefectPolicy]
    non_reworkable_if: list[NonReworkableRule] = Field(default_factory=list)
    levels: LevelPolicy
    decision: DecisionPolicy
    extent: ExtentPolicy
    costs: CostPolicy
    verification: VerificationPolicy
    uncertainty: UncertaintyPolicy
    escape_target: float = Field(default=0.01, ge=0.0, le=1.0)
    calibrated: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _complete(self) -> Policy:
        for role in ("centre", "side", "accent"):
            if role not in self.role_weight:
                raise ValueError(f"role_weight missing {role}")
        for kind in ("centre_setting", "setting", "metal_front", "metal_edge"):
            if kind not in self.zone_weight:
                raise ValueError(f"zone_weight missing {kind}")
        for dtype in DefectType.__args__:  # type: ignore[attr-defined]
            if dtype not in self.defects:
                raise ValueError(f"defects missing {dtype}")
        return self
