"""The shop's object library: named, tagged reference images for generation (feature 016).

An entry names one stored image of the genai layer (``genai_assets``) and may link its
cut-out (the background-removed version). Provenance (AI-made, shows the real item,
source job) is read from the assets and their job, never copied here.
"""

import uuid
from typing import TYPE_CHECKING, Optional

from sqlalchemy import JSON, CheckConstraint, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base import TimestampMixin, UUIDMixin

if TYPE_CHECKING:
    from app.models.generation_job import GenAIAsset

NAME_MAX = 120
DESCRIPTION_MAX = 2000
TAGS_MAX = 20
TAG_MAX = 40

_JSON = JSON().with_variant(JSONB(), "postgresql")


class GenAILibraryItem(Base, UUIDMixin, TimestampMixin):
    """One object of the shop's library: a named photo and its optional cut-out."""

    __tablename__ = "genai_library_items"

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    asset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("genai_assets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    cutout_asset_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("genai_assets.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(NAME_MAX), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    tags: Mapped[list] = mapped_column(_JSON, nullable=False, default=list)
    #: ``"|a|b|"``: the tags in one searchable string, written only by the library service
    #: together with ``tags`` (same query on PostgreSQL and SQLite, research R2).
    tags_index: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    created_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    asset: Mapped["GenAIAsset"] = relationship("GenAIAsset", foreign_keys=[asset_id], lazy="joined")
    cutout: Mapped[Optional["GenAIAsset"]] = relationship(
        "GenAIAsset", foreign_keys=[cutout_asset_id], lazy="joined"
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "asset_id", name="uq_genai_library_items_asset"),
        CheckConstraint(
            "cutout_asset_id IS NULL OR cutout_asset_id <> asset_id",
            name="ck_genai_library_items_cutout",
        ),
        Index("ix_genai_library_items_tenant_created", "tenant_id", "created_at"),
    )

    def __repr__(self) -> str:
        return f"<GenAILibraryItem({self.name})>"


__all__ = ["DESCRIPTION_MAX", "NAME_MAX", "TAGS_MAX", "TAG_MAX", "GenAILibraryItem"]
