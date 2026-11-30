"""Preflight review schemas (specs 012 and 013, contracts/api.md)."""

import math
from datetime import datetime
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.model_file_version import PersonRef

PartKind = Literal["unit", "part"]
Placement = Literal["assembly", "standalone"]
ItemKind = Literal["finding", "suggestion", "question", "note"]
# What the agent publishes; a note is written through POST /notes.
PublishedKind = Literal["finding", "suggestion", "question"]
Severity = Literal["blocking", "high", "medium", "low", "info"]
ItemStatus = Literal["open", "accepted", "rejected"]
EventKind = Literal["comment", "decision"]
EventSource = Literal["app", "agent"]

KEY_PATTERN = r"^[a-z0-9][a-z0-9_.-]{0,63}$"
# Preflight nomenclature (spec 014, .claude/skills/preflight/kb/nomenclature.md).
MODEL_CODE_PATTERN = r"^[A-Z0-9]{2,6}$"
SUBMODEL_CODE_PATTERN = r"^[A-Z0-9]{2,6}-S\d{1,3}$"
PIECE_CODE_PATTERN = r"^[A-Z0-9]{2,6}-[PT]\d{2,3}$"
BODY_CODE_PATTERN = r"^[A-Z0-9]{2,6}-[PT]\d{2,3}\.\d{1,3}$"
PLATE_KEY_PATTERN = r"^[a-z0-9][a-z0-9_.-]{0,63}#\d{1,3}$"


def _vector(value: Optional[list[float]], sizes: tuple[int, ...] = (3,)) -> Optional[list[float]]:
    if value is None:
        return None
    if len(value) not in sizes or not all(math.isfinite(v) for v in value):
        raise ValueError("must be three finite numbers [x, y, z] in mm")
    return [float(v) for v in value]


# A Preflight code as an anchor carries it: model, sub-model, piece, test, body, zone (015).
ANCHOR_CODE_PATTERN = r"^[A-Z0-9]{2,6}(-(S\d{1,3}|[PT]\d{2,3})(\.\d{1,3})?(:[a-z0-9-]{1,40})?)?$"


# ----------------------------------------------------------------- input


class BodyIn(BaseModel):
    """A CAD body of a piece (PSV3-P03.2), as codes.yaml lists it."""

    model_config = ConfigDict(extra="ignore")

    code: str = Field(..., pattern=BODY_CODE_PATTERN)
    name: str = Field(..., min_length=1, max_length=300)
    solid_index: Optional[int] = Field(None, ge=0)
    centroid_mm: Optional[list[float]] = None

    @field_validator("centroid_mm")
    @classmethod
    def _centroid(cls, value: Optional[list[float]]) -> Optional[list[float]]:
        return _vector(value)


class SubmodelIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    code: str = Field(..., pattern=SUBMODEL_CODE_PATTERN)
    name: str = Field(..., min_length=1, max_length=200)
    pieces: list[str] = Field(default_factory=list, max_length=500)


class PartIn(BaseModel):
    """A mesh of the review, before its file is uploaded."""

    key: str = Field(..., pattern=KEY_PATTERN, description="Unique in the review, e.g. unit_00")
    label: str = Field(..., min_length=1, max_length=200)
    kind: PartKind = "unit"
    placement: Placement = "assembly"
    members: list[str] = Field(default_factory=list, max_length=500)
    figures: dict = Field(default_factory=dict)
    sort_order: int = 0
    code: Optional[str] = Field(None, pattern=PIECE_CODE_PATTERN)
    name: Optional[str] = Field(None, max_length=300)
    submodel_code: Optional[str] = Field(None, pattern=SUBMODEL_CODE_PATTERN)
    bodies: list[BodyIn] = Field(default_factory=list, max_length=500)


class PartsIn(BaseModel):
    parts: list[PartIn] = Field(..., min_length=1, max_length=500)


class ReviewCreate(BaseModel):
    """A new review, optionally with its part definitions."""

    title: str = Field(..., min_length=1, max_length=200)
    idea_id: Optional[UUID] = None
    model_id: Optional[UUID] = None
    source_label: Optional[str] = Field(None, max_length=300)
    summary: Optional[str] = Field(None, max_length=20_000)
    report_md: Optional[str] = Field(None, max_length=500_000)
    sim_report_md: Optional[str] = Field(None, max_length=500_000)
    model_code: Optional[str] = Field(None, pattern=MODEL_CODE_PATTERN)
    model_name: Optional[str] = Field(None, max_length=200)
    submodels: list[SubmodelIn] = Field(default_factory=list, max_length=100)
    parts: list[PartIn] = Field(default_factory=list, max_length=500)
    # Take over what the previous review had (parts, sliced files, videos, codes,
    # sim report; never items): by default the newest review of the same idea, or of
    # the same model when no idea is given; ``previous_review_id`` names another one.
    carry_over: bool = True
    previous_review_id: Optional[UUID] = None


class ReviewUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=200)
    idea_id: Optional[UUID] = None
    model_id: Optional[UUID] = None
    source_label: Optional[str] = Field(None, max_length=300)
    summary: Optional[str] = Field(None, max_length=20_000)
    report_md: Optional[str] = Field(None, max_length=500_000)
    sim_report_md: Optional[str] = Field(None, max_length=500_000)


class CodedModelIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    code: str = Field(..., pattern=MODEL_CODE_PATTERN)
    name: Optional[str] = Field(None, max_length=200)


class PieceIn(BaseModel):
    """A printed piece or a test coupon of codes.yaml."""

    model_config = ConfigDict(extra="ignore")

    code: str = Field(..., pattern=PIECE_CODE_PATTERN)
    name: str = Field(..., min_length=1, max_length=300)
    submodel: Optional[str] = Field(None, pattern=SUBMODEL_CODE_PATTERN)
    bodies: list[BodyIn] = Field(default_factory=list, max_length=500)


class CodesIn(BaseModel):
    """The content of Preflight's ``codes.yaml`` (spec 014); unknown keys are ignored."""

    model_config = ConfigDict(extra="ignore")

    model: CodedModelIn
    submodels: list[SubmodelIn] = Field(default_factory=list, max_length=100)
    pieces: list[PieceIn] = Field(default_factory=list, max_length=500)
    tests: list[PieceIn] = Field(default_factory=list, max_length=200)
    review_part_keys: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _one_model(self) -> "CodesIn":
        prefix = self.model.code + "-"
        codes = [s.code for s in self.submodels] + [p.code for p in self.pieces + self.tests]
        codes += [b.code for p in self.pieces + self.tests for b in p.bodies]
        stray = [
            c for c in codes + list(self.review_part_keys.values()) if not c.startswith(prefix)
        ]
        if stray:
            raise ValueError(f"codes must start with the model code {prefix}: {stray[:5]}")
        seen: set[str] = set()
        for code in codes:
            if code in seen:
                raise ValueError(f"code {code} is given twice")
            seen.add(code)
        return self


def _time(seconds: Optional[float]) -> Optional[float]:
    if seconds is None:
        return None
    if not math.isfinite(seconds) or seconds < 0:
        raise ValueError("a time is a finite number of seconds, 0 or more")
    return float(seconds)


class AnchorIn(BaseModel):
    """Where an item sits: a part (a point), a plate (an object, a layer, a point on the bed in
    mm), a video (a time) or a sketch of the review's idea (a point in [0, 1] of the image), with
    an optional Preflight code. A code alone is an anchor too: on the piece holding it, or on
    nothing for a sub-model."""

    part_key: Optional[str] = Field(None, pattern=KEY_PATTERN)
    plate_key: Optional[str] = Field(None, pattern=PLATE_KEY_PATTERN)
    video_key: Optional[str] = Field(None, pattern=KEY_PATTERN)
    time_s: Optional[float] = None
    position: Optional[list[float]] = None
    normal: Optional[list[float]] = None
    object_name: Optional[str] = Field(None, min_length=1, max_length=255)
    layer: Optional[int] = Field(None, ge=1)
    label: Optional[str] = Field(None, max_length=200)
    code: Optional[str] = Field(None, pattern=ANCHOR_CODE_PATTERN, max_length=40)
    sketch_entry_id: Optional[UUID] = None

    @field_validator("position")
    @classmethod
    def _positions(cls, value: Optional[list[float]]) -> Optional[list[float]]:
        if value is not None and len(value) == 2:
            if not all(math.isfinite(v) and 0 <= v <= 1 for v in value):
                raise ValueError("a point on a sketch is two numbers [x, y] between 0 and 1")
            return [float(v) for v in value]
        return _vector(value)

    @field_validator("normal")
    @classmethod
    def _vectors(cls, value: Optional[list[float]]) -> Optional[list[float]]:
        return _vector(value)

    @field_validator("time_s")
    @classmethod
    def _times(cls, value: Optional[float]) -> Optional[float]:
        return _time(value)

    @model_validator(mode="after")
    def _one_target(self) -> "AnchorIn":
        targets = [
            k
            for k in (self.part_key, self.plate_key, self.video_key, self.sketch_entry_id)
            if k is not None
        ]
        if len(targets) > 1 or (not targets and not self.code):
            raise ValueError(
                "an anchor names exactly one of part_key, plate_key, video_key or "
                "sketch_entry_id, or only a code"
            )
        if not targets and (self.position or self.normal or self.object_name or self.layer):
            raise ValueError("an anchor holding only a code has no point, object or layer")
        if self.sketch_entry_id and (self.normal or self.object_name or self.layer):
            raise ValueError("a sketch anchor has a point [x, y] and a label only")
        if self.sketch_entry_id and self.position and len(self.position) != 2:
            raise ValueError("a point on a sketch is two numbers [x, y] between 0 and 1")
        if self.part_key and self.position and len(self.position) != 3:
            raise ValueError("a point on a part is three numbers [x, y, z] in mm")
        if self.time_s is not None and not self.video_key:
            raise ValueError("time_s belongs to a video anchor")
        if self.video_key and (self.position or self.normal or self.object_name or self.layer):
            raise ValueError("a video anchor has a time and a label only")
        if self.part_key and (self.object_name or self.layer):
            raise ValueError("object_name and layer belong to a plate anchor")
        if self.plate_key and self.normal:
            raise ValueError("a plate anchor has a point on the bed but no normal")
        if self.plate_key and self.position and len(self.position) != 3:
            raise ValueError("a point on a plate is three numbers [x, y, z] in mm on the bed")
        if self.normal and not self.position:
            raise ValueError("a normal needs a position")
        return self


class ItemIn(BaseModel):
    """A finding, a suggestion or an open question, with its anchors."""

    kind: PublishedKind
    number: int = Field(..., ge=1, le=10_000)
    title: str = Field(..., min_length=1, max_length=300)
    body: Optional[str] = Field(None, max_length=20_000)
    severity: Optional[Severity] = None
    rule_ids: list[str] = Field(default_factory=list, max_length=50)
    measured_value: Optional[str] = Field(None, max_length=500)
    answers: list[int] = Field(
        default_factory=list, max_length=50, description="Finding numbers a suggestion answers"
    )
    sort_order: Optional[int] = None
    anchors: list[AnchorIn] = Field(default_factory=list, max_length=50)

    @field_validator("rule_ids")
    @classmethod
    def _rules(cls, value: list[str]) -> list[str]:
        cleaned = [v.strip() for v in value if v and v.strip()]
        if any(len(v) > 120 for v in cleaned):
            raise ValueError("a rule id is at most 120 characters")
        return cleaned

    @model_validator(mode="after")
    def _answers_only_for_suggestions(self) -> "ItemIn":
        if self.answers and self.kind != "suggestion":
            raise ValueError("only a suggestion answers findings")
        return self


class ItemsIn(BaseModel):
    items: list[ItemIn] = Field(..., min_length=1, max_length=500)


class ReplyIn(BaseModel):
    body: str = Field(..., min_length=1, max_length=10_000)
    # Made while watching a video (spec 013): which video, at what time.
    video_key: Optional[str] = Field(None, pattern=KEY_PATTERN)
    time_s: Optional[float] = None

    @field_validator("body")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("a reply cannot be blank")
        return value.strip()

    @field_validator("time_s")
    @classmethod
    def _times(cls, value: Optional[float]) -> Optional[float]:
        return _time(value)

    @model_validator(mode="after")
    def _time_needs_video(self) -> "ReplyIn":
        if self.time_s is not None and not self.video_key:
            raise ValueError("time_s needs a video_key")
        return self


class NoteIn(BaseModel):
    """An operator's note, e.g. at a moment of a video (spec 013)."""

    body: str = Field(..., min_length=1, max_length=10_000)
    severity: Optional[Severity] = None
    anchors: list[AnchorIn] = Field(default_factory=list, max_length=20)

    @field_validator("body")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("a note cannot be blank")
        return value.strip()


class DecisionIn(BaseModel):
    status: ItemStatus
    reason: Optional[str] = Field(None, max_length=10_000)


# ----------------------------------------------------------------- output


class PartResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    key: str
    label: str
    kind: PartKind
    placement: Placement
    members: list[str]
    figures: dict
    sort_order: int
    has_file: bool
    original_filename: Optional[str]
    file_size: Optional[int]
    code: Optional[str] = None
    name: Optional[str] = None
    submodel_code: Optional[str] = None
    bodies: list[dict] = Field(default_factory=list)
    carried: bool = False


class SubmodelResponse(BaseModel):
    code: str
    name: str


class PlateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    key: str
    plate_index: int
    print_time_s: Optional[int]
    weight_g: Optional[float]
    support_used: Optional[bool]
    layer_count: Optional[int]
    max_z_mm: Optional[float]
    warnings: list[dict]
    objects: list[dict]
    has_image: bool


class SliceFileResponse(BaseModel):
    id: UUID
    key: str
    label: str
    variant: Optional[str]
    slicer: Optional[str]
    sort_order: int
    original_filename: Optional[str]
    file_size: int
    plates: list[PlateResponse]
    carried: bool = False


class AnchorResponse(BaseModel):
    id: UUID
    part_key: Optional[str]
    plate_key: Optional[str]
    position: Optional[list[float]]
    normal: Optional[list[float]]
    object_name: Optional[str]
    layer: Optional[int]
    label: Optional[str]
    video_key: Optional[str] = None
    time_s: Optional[float] = None
    code: Optional[str] = None
    sketch_entry_id: Optional[UUID] = None


class SketchResponse(BaseModel):
    """A sketch of the review's idea (an idea entry of kind ``sketch``), to comment on (015)."""

    id: UUID
    idea_id: UUID
    iteration: int
    label: str
    caption: Optional[str]
    created_at: datetime
    image_path: str
    thumbnail_path: Optional[str]


class VideoResponse(BaseModel):
    """A rendered simulation scenario, with what the simulation recorded (spec 013)."""

    id: UUID
    key: str
    label: str
    variant: Optional[str]
    variant_label: Optional[str]
    scenario: Optional[str]
    sort_order: int
    original_filename: Optional[str]
    file_size: int
    has_poster: bool
    duration_s: Optional[float]
    fps: Optional[float]
    camera: Optional[dict]
    results: dict
    events: list[dict]
    fea: list[dict]
    carried: bool = False


class EventResponse(BaseModel):
    id: UUID
    item_id: UUID
    kind: EventKind
    body: Optional[str]
    status_from: Optional[ItemStatus]
    status_to: Optional[ItemStatus]
    author: Optional[PersonRef]
    source: EventSource
    created_at: datetime
    video_key: Optional[str] = None
    time_s: Optional[float] = None


class ItemResponse(BaseModel):
    id: UUID
    kind: ItemKind
    number: int
    title: str
    body: Optional[str]
    severity: Optional[Severity]
    rule_ids: list[str]
    measured_value: Optional[str]
    answers: list[int]
    status: ItemStatus
    status_at: Optional[datetime]
    status_by: Optional[PersonRef]
    sort_order: int
    anchors: list[AnchorResponse]
    events: list[EventResponse]


class StatusCounts(BaseModel):
    open: int = 0
    accepted: int = 0
    rejected: int = 0


class ReviewSummary(BaseModel):
    id: UUID
    title: str
    idea_id: Optional[UUID]
    model_id: Optional[UUID]
    source_label: Optional[str]
    summary: Optional[str]
    created_by: Optional[PersonRef]
    created_at: datetime
    updated_at: datetime
    counts: StatusCounts
    model_code: Optional[str] = None
    model_name: Optional[str] = None
    previous_review_id: Optional[UUID] = None


class ReviewList(BaseModel):
    items: list[ReviewSummary]
    total: int


class ReviewDetail(ReviewSummary):
    report_md: Optional[str]
    # The title of the review this one took over, while it exists.
    previous_review_title: Optional[str] = None
    sim_report_md: Optional[str] = None
    submodels: list[SubmodelResponse] = Field(default_factory=list)
    counts_by_kind: dict[str, StatusCounts]
    parts: list[PartResponse]
    slice_files: list[SliceFileResponse]
    videos: list[VideoResponse] = Field(default_factory=list)
    sketches: list[SketchResponse] = Field(default_factory=list)
    items: list[ItemResponse]


class FeedbackEvent(EventResponse):
    """An event with what it is about, for the agent."""

    item_kind: ItemKind
    item_number: int
    item_title: str
    item_status: ItemStatus
    item_anchors: list[AnchorResponse] = Field(default_factory=list)


class FeedbackList(BaseModel):
    review_id: UUID
    items: list[FeedbackEvent]


class VocabularyPiece(BaseModel):
    """A coded piece or test piece of the model, with its bodies."""

    code: str
    name: Optional[str]
    label: str
    part_key: str
    submodel_code: Optional[str]
    bodies: list[dict]


class ModelVocabulary(BaseModel):
    """How the model's parts are named (015): its codes, from its most recent coded review."""

    model_id: UUID
    review_id: UUID
    review_title: str
    model_code: str
    model_name: Optional[str]
    submodels: list[SubmodelResponse]
    pieces: list[VocabularyPiece]
