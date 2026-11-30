"""Preflight visual reviews (spec 012).

A review is one Preflight analysis of a design: its meshes (print units or
parts), its sliced files and their plates, and its items (findings,
suggestions, open questions, operator notes) anchored on parts, plates and
simulation videos (spec 013). Model, sub-models, pieces and bodies carry the
names and stable codes of Preflight's nomenclature (spec 014), e.g. PSV3-P03.2. Every reply and
decision on an item is an immutable event; the item's ``status`` is the latest
decision, written in the same transaction by the service.

Geometry and slicer readings are measurements, not money: floats are the right
type here. A plate's figures are a reading of its uploaded file, which cannot be
replaced, so they cannot go stale.

A new review takes over the previous review of its idea or model
(``previous_review_id``): its parts, sliced files with their plates, videos,
simulation report and codes, never its items. A row taken over is ``carried``
and shares its stored files with the row it came from, until the new review
supplies the same key.
"""

import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base import TimestampMixin, UUIDMixin

PART_KINDS = ("unit", "part")
PART_PLACEMENTS = ("assembly", "standalone")
ITEM_KINDS = ("finding", "suggestion", "question", "note")
SEVERITIES = ("blocking", "high", "medium", "low", "info")
ITEM_STATUSES = ("open", "accepted", "rejected")
EVENT_KINDS = ("comment", "decision")
EVENT_SOURCES = ("app", "agent")

_JSON = JSON().with_variant(JSONB(), "postgresql")


def _in(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in values)


def _tenant_fk() -> Mapped[uuid.UUID]:
    return mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)


def _review_fk() -> Mapped[uuid.UUID]:
    return mapped_column(
        ForeignKey("preflight_reviews.id", ondelete="CASCADE"), nullable=False, index=True
    )


class PreflightReview(Base, UUIDMixin, TimestampMixin):
    """One Preflight analysis of a design, as the operator reviews it."""

    __tablename__ = "preflight_reviews"

    tenant_id: Mapped[uuid.UUID] = _tenant_fk()
    idea_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("ideas.id", ondelete="SET NULL"), nullable=True
    )
    model_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("models.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    source_label: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    report_md: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    sim_report_md: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # Nomenclature (spec 014): the model's code and name, its sub-models [{code, name}].
    model_code: Mapped[Optional[str]] = mapped_column(String(6), nullable=True)
    model_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    submodels: Mapped[list] = mapped_column(_JSON, nullable=False, default=list)
    created_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    # The review this one took over (parts, sliced files, videos, codes, sim report).
    previous_review_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("preflight_reviews.id", ondelete="SET NULL"), nullable=True, index=True
    )

    parts: Mapped[list["PreflightReviewPart"]] = relationship(
        back_populates="review",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="(PreflightReviewPart.sort_order, PreflightReviewPart.key)",
    )
    slice_files: Mapped[list["PreflightReviewSliceFile"]] = relationship(
        back_populates="review",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="(PreflightReviewSliceFile.sort_order, PreflightReviewSliceFile.key)",
    )
    videos: Mapped[list["PreflightReviewVideo"]] = relationship(
        back_populates="review",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="(PreflightReviewVideo.sort_order, PreflightReviewVideo.key)",
    )
    items: Mapped[list["PreflightReviewItem"]] = relationship(
        back_populates="review",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="(PreflightReviewItem.sort_order, PreflightReviewItem.number)",
    )

    __table_args__ = (
        Index("ix_preflight_reviews_tenant_idea", "tenant_id", "idea_id"),
        Index("ix_preflight_reviews_tenant_created", "tenant_id", "created_at"),
    )


class PreflightReviewPart(Base, UUIDMixin, TimestampMixin):
    """A mesh of the review: a print unit or a part."""

    __tablename__ = "preflight_review_parts"

    tenant_id: Mapped[uuid.UUID] = _tenant_fk()
    review_id: Mapped[uuid.UUID] = _review_fk()
    key: Mapped[str] = mapped_column(String(64), nullable=False)
    label: Mapped[str] = mapped_column(String(200), nullable=False)
    kind: Mapped[str] = mapped_column(String(8), nullable=False, default="unit")
    placement: Mapped[str] = mapped_column(String(12), nullable=False, default="assembly")
    members: Mapped[list] = mapped_column(_JSON, nullable=False, default=list)
    figures: Mapped[dict] = mapped_column(_JSON, nullable=False, default=dict)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    file_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    original_filename: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    file_size: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    # Nomenclature (spec 014): PSV3-P03 (piece) or PSV3-T01 (test coupon), its name,
    # its sub-model's code and its CAD bodies [{code, name, solid_index, centroid_mm}].
    code: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    name: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    submodel_code: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    bodies: Mapped[list] = mapped_column(_JSON, nullable=False, default=list)
    # Taken over from the previous review and not supplied again by this one.
    carried: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )

    review: Mapped[PreflightReview] = relationship(back_populates="parts")

    __table_args__ = (
        UniqueConstraint("review_id", "key", name="uq_preflight_review_parts_key"),
        Index(
            "uq_preflight_review_parts_code",
            "review_id",
            "code",
            unique=True,
            postgresql_where=text("code IS NOT NULL"),
        ),
        CheckConstraint(f"kind IN ({_in(PART_KINDS)})", name="ck_preflight_review_parts_kind"),
        CheckConstraint(
            f"placement IN ({_in(PART_PLACEMENTS)})", name="ck_preflight_review_parts_placement"
        ),
    )


class PreflightReviewSliceFile(Base, UUIDMixin, TimestampMixin):
    """An uploaded sliced project (Bambu .gcode.3mf) of the review."""

    __tablename__ = "preflight_review_slice_files"

    tenant_id: Mapped[uuid.UUID] = _tenant_fk()
    review_id: Mapped[uuid.UUID] = _review_fk()
    key: Mapped[str] = mapped_column(String(64), nullable=False)
    label: Mapped[str] = mapped_column(String(200), nullable=False)
    variant: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    slicer: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    file_url: Mapped[str] = mapped_column(String(500), nullable=False)
    original_filename: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    # Taken over from the previous review and not supplied again by this one.
    carried: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )

    review: Mapped[PreflightReview] = relationship(back_populates="slice_files")
    plates: Mapped[list["PreflightReviewPlate"]] = relationship(
        back_populates="slice_file",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="PreflightReviewPlate.plate_index",
    )

    __table_args__ = (
        UniqueConstraint("review_id", "key", name="uq_preflight_review_slice_files_key"),
    )


class PreflightReviewPlate(Base, UUIDMixin, TimestampMixin):
    """One plate of a sliced file, as the slicer recorded it."""

    __tablename__ = "preflight_review_plates"

    tenant_id: Mapped[uuid.UUID] = _tenant_fk()
    review_id: Mapped[uuid.UUID] = _review_fk()
    slice_file_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("preflight_review_slice_files.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    plate_index: Mapped[int] = mapped_column(Integer, nullable=False)
    key: Mapped[str] = mapped_column(String(80), nullable=False)
    print_time_s: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    weight_g: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    support_used: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    layer_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    max_z_mm: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    warnings: Mapped[list] = mapped_column(_JSON, nullable=False, default=list)
    objects: Mapped[list] = mapped_column(_JSON, nullable=False, default=list)
    image_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    slice_file: Mapped[PreflightReviewSliceFile] = relationship(back_populates="plates")

    __table_args__ = (
        UniqueConstraint("review_id", "key", name="uq_preflight_review_plates_key"),
        CheckConstraint("plate_index >= 1", name="ck_preflight_review_plates_index"),
    )


class PreflightReviewVideo(Base, UUIDMixin, TimestampMixin):
    """A rendered simulation scenario (spec 013), with what the simulation recorded.

    Results, timed events and the variant's FEA table are stored as uploaded:
    they are readings of the simulation, never recomputed, and a video cannot
    be replaced, so they cannot go stale.
    """

    __tablename__ = "preflight_review_videos"

    tenant_id: Mapped[uuid.UUID] = _tenant_fk()
    review_id: Mapped[uuid.UUID] = _review_fk()
    key: Mapped[str] = mapped_column(String(64), nullable=False)
    label: Mapped[str] = mapped_column(String(200), nullable=False)
    variant: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    variant_label: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    scenario: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    file_url: Mapped[str] = mapped_column(String(500), nullable=False)
    original_filename: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    poster_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    duration_s: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    fps: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    camera: Mapped[Optional[dict]] = mapped_column(_JSON, nullable=True)
    results: Mapped[dict] = mapped_column(_JSON, nullable=False, default=dict)
    events: Mapped[list] = mapped_column(_JSON, nullable=False, default=list)
    fea: Mapped[list] = mapped_column(_JSON, nullable=False, default=list)
    # Taken over from the previous review and not supplied again by this one.
    carried: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )

    review: Mapped[PreflightReview] = relationship(back_populates="videos")

    __table_args__ = (
        UniqueConstraint("review_id", "key", name="uq_preflight_review_videos_key"),
        CheckConstraint(
            "duration_s IS NULL OR duration_s >= 0", name="ck_preflight_review_videos_duration"
        ),
    )


class PreflightReviewItem(Base, UUIDMixin, TimestampMixin):
    """A finding, a suggestion or an open question of the review."""

    __tablename__ = "preflight_review_items"

    tenant_id: Mapped[uuid.UUID] = _tenant_fk()
    review_id: Mapped[uuid.UUID] = _review_fk()
    kind: Mapped[str] = mapped_column(String(12), nullable=False)
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    body: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    severity: Mapped[Optional[str]] = mapped_column(String(8), nullable=True)
    rule_ids: Mapped[list] = mapped_column(_JSON, nullable=False, default=list)
    measured_value: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    answers: Mapped[list] = mapped_column(_JSON, nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(8), nullable=False, default="open")
    status_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    status_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    review: Mapped[PreflightReview] = relationship(back_populates="items")
    anchors: Mapped[list["PreflightReviewAnchor"]] = relationship(
        back_populates="item", cascade="all, delete-orphan", passive_deletes=True
    )
    events: Mapped[list["PreflightReviewEvent"]] = relationship(
        back_populates="item",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="PreflightReviewEvent.created_at",
    )

    __table_args__ = (
        UniqueConstraint("review_id", "kind", "number", name="uq_preflight_review_items_number"),
        CheckConstraint(f"kind IN ({_in(ITEM_KINDS)})", name="ck_preflight_review_items_kind"),
        CheckConstraint(
            f"severity IS NULL OR severity IN ({_in(SEVERITIES)})",
            name="ck_preflight_review_items_severity",
        ),
        CheckConstraint(
            f"status IN ({_in(ITEM_STATUSES)})", name="ck_preflight_review_items_status"
        ),
        CheckConstraint("number >= 1", name="ck_preflight_review_items_number"),
    )


class PreflightReviewAnchor(Base, UUIDMixin, TimestampMixin):
    """Where an item sits: a part (at a point), a plate (object, layer), a video (time) or a
    sketch of the review's idea (a point of the image); optionally with a Preflight code (015).
    An anchor may hold only a code (a sub-model, say)."""

    __tablename__ = "preflight_review_anchors"

    tenant_id: Mapped[uuid.UUID] = _tenant_fk()
    review_id: Mapped[uuid.UUID] = _review_fk()
    item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("preflight_review_items.id", ondelete="CASCADE"), nullable=False, index=True
    )
    part_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("preflight_review_parts.id", ondelete="CASCADE"), nullable=True
    )
    plate_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("preflight_review_plates.id", ondelete="CASCADE"), nullable=True
    )
    video_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("preflight_review_videos.id", ondelete="CASCADE"), nullable=True
    )
    time_s: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    position: Mapped[Optional[list]] = mapped_column(_JSON, nullable=True)
    normal: Mapped[Optional[list]] = mapped_column(_JSON, nullable=True)
    object_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    layer: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    label: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    code: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    sketch_entry_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("idea_entries.id", ondelete="CASCADE"), nullable=True, index=True
    )

    item: Mapped[PreflightReviewItem] = relationship(back_populates="anchors")

    __table_args__ = (
        CheckConstraint(
            "num_nonnulls(part_id, plate_id, video_id, sketch_entry_id) = 1 OR "
            "(num_nonnulls(part_id, plate_id, video_id, sketch_entry_id) = 0 "
            "AND code IS NOT NULL)",
            name="ck_preflight_review_anchors_target",
        ),
        CheckConstraint(
            "time_s IS NULL OR (video_id IS NOT NULL AND time_s >= 0)",
            name="ck_preflight_review_anchors_time",
        ),
        CheckConstraint("layer IS NULL OR layer >= 1", name="ck_preflight_review_anchors_layer"),
    )


class PreflightReviewEvent(Base, UUIDMixin, TimestampMixin):
    """A reply or a decision on an item. Never edited (database trigger)."""

    __tablename__ = "preflight_review_events"

    tenant_id: Mapped[uuid.UUID] = _tenant_fk()
    review_id: Mapped[uuid.UUID] = _review_fk()
    item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("preflight_review_items.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    body: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status_from: Mapped[Optional[str]] = mapped_column(String(8), nullable=True)
    status_to: Mapped[Optional[str]] = mapped_column(String(8), nullable=True)
    author_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    source: Mapped[str] = mapped_column(String(8), nullable=False, default="app")
    # A reply made while watching a video (spec 013), set at insert only.
    video_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("preflight_review_videos.id", ondelete="CASCADE"), nullable=True
    )
    time_s: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    item: Mapped[PreflightReviewItem] = relationship(back_populates="events")

    __table_args__ = (
        CheckConstraint(f"kind IN ({_in(EVENT_KINDS)})", name="ck_preflight_review_events_kind"),
        CheckConstraint(
            f"source IN ({_in(EVENT_SOURCES)})", name="ck_preflight_review_events_source"
        ),
        CheckConstraint(
            "(kind = 'decision' AND status_to IS NOT NULL) "
            "OR (kind = 'comment' AND status_to IS NULL AND body IS NOT NULL)",
            name="ck_preflight_review_events_shape",
        ),
        CheckConstraint(
            "time_s IS NULL OR (video_id IS NOT NULL AND time_s >= 0)",
            name="ck_preflight_review_events_time",
        ),
        Index("ix_preflight_review_events_review_created", "tenant_id", "review_id", "created_at"),
    )
