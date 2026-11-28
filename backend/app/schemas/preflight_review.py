"""Preflight review schemas (spec 012, contracts/api.md)."""

import math
from datetime import datetime
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.model_file_version import PersonRef

PartKind = Literal["unit", "part"]
Placement = Literal["assembly", "standalone"]
ItemKind = Literal["finding", "suggestion", "question"]
Severity = Literal["blocking", "high", "medium", "low", "info"]
ItemStatus = Literal["open", "accepted", "rejected"]
EventKind = Literal["comment", "decision"]
EventSource = Literal["app", "agent"]

KEY_PATTERN = r"^[a-z0-9][a-z0-9_.-]{0,63}$"
PLATE_KEY_PATTERN = r"^[a-z0-9][a-z0-9_.-]{0,63}#\d{1,3}$"


def _vector(value: Optional[list[float]]) -> Optional[list[float]]:
    if value is None:
        return None
    if len(value) != 3 or not all(math.isfinite(v) for v in value):
        raise ValueError("must be three finite numbers [x, y, z] in mm")
    return [float(v) for v in value]


# ----------------------------------------------------------------- input


class PartIn(BaseModel):
    """A mesh of the review, before its file is uploaded."""

    key: str = Field(..., pattern=KEY_PATTERN, description="Unique in the review, e.g. unit_00")
    label: str = Field(..., min_length=1, max_length=200)
    kind: PartKind = "unit"
    placement: Placement = "assembly"
    members: list[str] = Field(default_factory=list, max_length=500)
    figures: dict = Field(default_factory=dict)
    sort_order: int = 0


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
    parts: list[PartIn] = Field(default_factory=list, max_length=500)


class ReviewUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=200)
    idea_id: Optional[UUID] = None
    model_id: Optional[UUID] = None
    source_label: Optional[str] = Field(None, max_length=300)
    summary: Optional[str] = Field(None, max_length=20_000)
    report_md: Optional[str] = Field(None, max_length=500_000)


class AnchorIn(BaseModel):
    """Where an item sits: a part (and a point on it) or a plate (an object, a layer)."""

    part_key: Optional[str] = Field(None, pattern=KEY_PATTERN)
    plate_key: Optional[str] = Field(None, pattern=PLATE_KEY_PATTERN)
    position: Optional[list[float]] = None
    normal: Optional[list[float]] = None
    object_name: Optional[str] = Field(None, min_length=1, max_length=255)
    layer: Optional[int] = Field(None, ge=1)
    label: Optional[str] = Field(None, max_length=200)

    @field_validator("position", "normal")
    @classmethod
    def _vectors(cls, value: Optional[list[float]]) -> Optional[list[float]]:
        return _vector(value)

    @model_validator(mode="after")
    def _one_target(self) -> "AnchorIn":
        if (self.part_key is None) == (self.plate_key is None):
            raise ValueError("an anchor names exactly one of part_key or plate_key")
        if self.part_key and (self.object_name or self.layer):
            raise ValueError("object_name and layer belong to a plate anchor")
        if self.plate_key and (self.position or self.normal):
            raise ValueError("position and normal belong to a part anchor")
        if self.normal and not self.position:
            raise ValueError("a normal needs a position")
        return self


class ItemIn(BaseModel):
    """A finding, a suggestion or an open question, with its anchors."""

    kind: ItemKind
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

    @field_validator("body")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("a reply cannot be blank")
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


class AnchorResponse(BaseModel):
    id: UUID
    part_key: Optional[str]
    plate_key: Optional[str]
    position: Optional[list[float]]
    normal: Optional[list[float]]
    object_name: Optional[str]
    layer: Optional[int]
    label: Optional[str]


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


class ReviewList(BaseModel):
    items: list[ReviewSummary]
    total: int


class ReviewDetail(ReviewSummary):
    report_md: Optional[str]
    counts_by_kind: dict[str, StatusCounts]
    parts: list[PartResponse]
    slice_files: list[SliceFileResponse]
    items: list[ItemResponse]


class FeedbackEvent(EventResponse):
    """An event with what it is about, for the agent."""

    item_kind: ItemKind
    item_number: int
    item_title: str
    item_status: ItemStatus


class FeedbackList(BaseModel):
    review_id: UUID
    items: list[FeedbackEvent]
