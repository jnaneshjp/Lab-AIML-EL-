"""Shapes of the API's JSON answers.

Why here and not in ``schemas.py``: these only exist for the web app. The inspection contracts themselves
(InspectionResult, DesignSpec, ReviewRecord ...) are reused from ``schemas.py`` unchanged. FastAPI writes both
into the OpenAPI schema, from which the frontend's TypeScript types are generated.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from jewelinspect.schemas import DataSource, Decision, DesignSpec, InspectionResult, Policy, Role, Shape

StageName = Literal["quality", "preprocess", "detect", "register", "anomaly", "verify", "decide"]


class ModelStatus(BaseModel):
    detector: bool
    stage2: bool
    anomaly: bool
    anomaly_backbone: bool  # bundled ResNet-18 layers; without them the anomaly stage would need the network


class Health(BaseModel):
    status: Literal["ok", "degraded"]
    version: str
    models: ModelStatus
    warnings: list[str]
    designs: int
    sample_cases: int
    data_sources: list[str]  # sources present in the inspection database


class DesignSummary(BaseModel):
    design_id: str
    name: str
    category: str
    stones: int
    held_out: bool
    source: str
    golden_url: str


class DesignDetail(BaseModel):
    spec: DesignSpec
    golden_url: str


class DesignMatch(BaseModel):
    design_id: str
    distance: float  # silhouette distance, lower is closer


class SlotDraft(BaseModel):
    """One proposed stone position. A person checks it before it becomes part of a design."""

    slot_id: str = Field(min_length=1, max_length=12)
    role: Role
    shape: Shape = "round"
    x: float
    y: float
    diameter: float = Field(gt=0)
    colour: str = Field(pattern="^#[0-9A-Fa-f]{6}$")
    colour_name: str = "white"
    tol_offset: float = Field(gt=0, le=1)
    tol_size: float = Field(gt=0, le=1)


class DesignProposal(BaseModel):
    image_url: str  # the photo in the design frame; the slots refer to its pixels
    canonical_size: int
    slots: list[SlotDraft]


class NewDesign(BaseModel):
    # the id becomes a folder name, so nothing that could be part of a path is allowed
    design_id: str = Field(pattern="^[A-Za-z0-9][A-Za-z0-9_-]{1,23}$")
    name: str = Field(min_length=1, max_length=60)
    category: str = Field(default="ring", max_length=30)
    symmetry_order: int = Field(default=1, ge=1, le=24)
    data_source: DataSource = "real"
    slots: list[SlotDraft] = Field(min_length=1, max_length=100)


class SampleCase(BaseModel):
    id: str
    title: str
    design_id: str
    image_url: str
    data_source: DataSource
    built_in_defects: list[str]
    policy_decision: Decision  # what the policy says about the built-in defects, NOT what the pipeline answers


class Stage(BaseModel):
    name: StageName
    ms: float | None  # None = the pipeline stopped before this stage
    image_url: str | None = None


class Images(BaseModel):
    """URLs of the pictures that exist for this inspection. None = not available."""

    photo: str | None = None
    overlay: str | None = None
    heatmap: str | None = None
    anomaly_layer: str | None = None  # transparent PNG, same size as the photo
    glare_layer: str | None = None
    aligned: str | None = None  # photo warped into the design frame, comparable with the golden image


class Inspection(BaseModel):
    result: InspectionResult
    images: Images
    stages: list[Stage] = Field(default_factory=list)
    saved: bool
    anomaly_threshold: float | None = None  # alarm level of the model that gave anomaly_score; only for recent runs
    cached: bool = False  # the live run failed; this is an earlier real run of the same sample


class StageEvent(BaseModel):
    stage: Stage


class InspectionRow(BaseModel):
    inspection_id: str
    timestamp: str
    design_id: str
    design_version: int
    piece_id: str | None
    batch_id: str | None
    parent_inspection_id: str | None
    data_source: DataSource
    decision: Decision
    quality_score: float
    expected_count: int
    found_count: int


class InspectionPage(BaseModel):
    total: int
    items: list[InspectionRow]


class Comparison(BaseModel):
    resolved: list[str]
    remaining: list[str]
    new: list[str]
    before: dict[str, str]
    after: dict[str, str]


class Reinspection(BaseModel):
    before: InspectionResult
    after: Inspection
    comparison: Comparison


class ReviewItem(BaseModel):
    inspection_id: str
    timestamp: str
    design_id: str
    piece_id: str | None
    batch_id: str | None
    data_source: DataSource
    decision: Decision
    quality_score: float
    why: str


class ReviewStats(BaseModel):
    n_reviews: int = 0
    n_from_review_queue: int = 0
    n_overrides_of_auto_decisions: int = 0
    override_rate: float | None = None  # None = no automatic decision has been reviewed yet
    final_mix_of_reviewed: dict[str, int] = Field(default_factory=dict)
    data_sources: list[str] = Field(default_factory=list)


class ReviewQueue(BaseModel):
    pending: list[ReviewItem]
    stats: ReviewStats


class ReviewIn(BaseModel):
    reviewer: str = Field(min_length=1, max_length=80)
    final_decision: Literal["PASS", "REWORK", "REJECT"]
    note: str = Field(default="", max_length=2000)


class SendToReviewIn(BaseModel):
    reason: str = Field(default="sent by the operator", min_length=1, max_length=500)


class BatchRow(BaseModel):
    batch_id: str
    name: str
    design_id: str | None
    created_at: str
    data_source: DataSource
    inspections: int


class BatchEvent(BaseModel):
    index: int
    total: int
    file: str
    row: InspectionRow
    thumbnail: str | None  # data: URL
    problem: str | None = None


class BatchDone(BaseModel):
    batch_id: str
    total: int


class Kpis(BaseModel):
    inspections: int
    first_pass_yield: float | None
    review_rate: float | None
    top_defect: str | None


class ParetoBar(BaseModel):
    type: str
    n: int
    cumulative_share: float


class DesignDefects(BaseModel):
    design_id: str
    type: str
    n: int


class SlotRate(BaseModel):
    design_id: str
    slot_id: str
    role: str
    not_ok_rate: float  # share of inspections in which this slot was not "ok" (includes "unverified")
    n: int


class TrendDay(BaseModel):
    day: str
    n: int
    pass_rate: float
    decisions: dict[str, int]


class Analytics(BaseModel):
    data_sources: list[str]
    kpis: Kpis
    decision_mix: dict[str, int]
    pareto: list[ParetoBar]
    by_design: list[DesignDefects]
    slot_rates: list[SlotRate]
    trend: list[TrendDay]
    reviews: ReviewStats


class ResultFile(BaseModel):
    file: str  # the source file shown next to every number
    data_source: str
    data: dict[str, Any]


class MissingResult(BaseModel):
    file: str
    title: str
    status: str = "not yet measured"


class ResultTable(BaseModel):
    header: list[str]
    rows: list[list[str]]


class Experiment(BaseModel):
    """One of the final experiments. Tables come from the generated report, so they appear once it has been run."""

    key: str
    title: str
    file: str
    measured: bool
    status: str | None = None
    data_source: str | None = None
    tables: list[ResultTable] = []
    figure_url: str | None = None


class SelfTest(BaseModel):
    """Faults put into the dataset on purpose, to see whether the cleaning checks catch them."""

    file: str
    injected: int
    caught: int
    false_drops: int


class Limitation(BaseModel):
    title: str
    text: str
    next_step: str


class Results(BaseModel):
    files: dict[str, ResultFile]
    missing: list[MissingResult]
    experiments: list[Experiment]
    cleaning_test: SelfTest | None
    limitations: list[Limitation]


class EdaFigure(BaseModel):
    key: str
    section: str
    insight: str
    image_url: str


class EdaTest(BaseModel):
    test: str
    question: str
    statistic: float
    p_value: float
    conclusion: str


class EdaDecision(BaseModel):
    insight: str
    decision: str


class Eda(BaseModel):
    file: str
    data_source: str
    dataset: str
    n_images: int
    figures: list[EdaFigure]
    tests: list[EdaTest]
    decisions: list[EdaDecision]


class SlotAlert(BaseModel):
    slot_id: str
    recent_defects: int
    window: int
    baseline_rate: float
    p_value: float


class ChartPoint(BaseModel):
    subgroup: int
    end_piece: int
    p: float
    out_of_control: bool


class ChartLimits(BaseModel):
    centre: float
    lower: float
    upper: float


class SimEvent(BaseModel):
    label: Literal["SIMULATION"] = "SIMULATION"
    data_source: DataSource = "simulated-demo"
    piece: int
    total: int
    decision: Decision
    built_in_decision: Decision
    drift_injected: bool
    quality_score: float
    thumbnail: str
    points: list[ChartPoint]
    limits: ChartLimits | None
    alerts: list[SlotAlert]


class SimSetup(BaseModel):
    design: str = "HALO-01"
    pieces: int = Field(40, ge=5, le=200)
    drift_slot: str = "H01"
    drift_after: int = Field(15, ge=5, le=100)
    drift_rate: float = Field(0.8, ge=0, le=1)
    kind: Literal["missing", "misaligned"] = "missing"
    defect_prob: float = Field(0.15, ge=0, le=1)
    subgroup: int = Field(5, ge=2, le=10)
    seed: int = 7


class SimRecording(BaseModel):
    """A complete earlier run of the line, for a presenter who cannot wait for the live alert."""
    label: Literal["SIMULATION"] = "SIMULATION"
    data_source: DataSource = "simulated-demo"
    recorded_at: str
    seconds: float
    setup: SimSetup
    pieces: list[SimEvent]
    fingerprint: str


class SimDone(BaseModel):
    label: Literal["SIMULATION"] = "SIMULATION"
    data_source: DataSource = "simulated-demo"
    pieces: int
    drift_slot: str
    drift_after: int
    first_alert_piece: int | None
    first_alert_slot: str | None


class PolicyView(BaseModel):
    text: str  # the file as written, with its comments
    policy: Policy  # the values in force, with the calibrated ones applied
    can_undo: bool


class PolicyIn(BaseModel):
    text: str = Field(max_length=50_000)


class DemoProgress(BaseModel):
    share: float
    text: str


class DemoDone(BaseModel):
    inspections: int
    pending_reviews: int
    data_source: DataSource = "simulated-demo"


class StreamError(BaseModel):
    detail: str
