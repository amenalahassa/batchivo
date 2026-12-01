"""Catalogue price of a filament type: what a store asks for it (spec 017).

A filament type -- brand, colour, material -- has no price of its own: price
lives on the physical spools bought. A shop pricing a product before it owns a
spool of every colour needs the next best figure, the store's list price, with
where and when it was seen. One row is one observation of one variant (a refill,
a spool with its reel) at one store.

Rows are written once (Constitution VI). A newer observation of the same
variant supersedes the current row: the old row is closed (``effective_to``,
``superseded_at``) and nothing else on it ever changes. Nothing derived is
stored here; the per-gram figure is computed on read.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Optional

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base import TimestampMixin, UUIDMixin

if TYPE_CHECKING:
    from app.models.filament_type import FilamentType

CATALOGUE_UNITS = ("per_spool", "per_kg")
CATALOGUE_PROVENANCES = ("observed", "assumed", "policy", "measured")
GRAMS_PER_KG = Decimal("1000")


class FilamentCataloguePrice(Base, UUIDMixin, TimestampMixin):
    """One observed store price of one filament type variant, valid over a period."""

    __tablename__ = "filament_catalogue_prices"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_filament_catalogue_prices_amount_positive"),
        CheckConstraint(
            "unit IN ('per_spool', 'per_kg')", name="ck_filament_catalogue_prices_unit"
        ),
        CheckConstraint(
            "unit <> 'per_spool' OR (net_weight_grams IS NOT NULL AND net_weight_grams > 0)",
            name="ck_filament_catalogue_prices_spool_weight",
        ),
        CheckConstraint(
            "provenance IN ('observed', 'assumed', 'policy', 'measured')",
            name="ck_filament_catalogue_prices_provenance",
        ),
        CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from",
            name="ck_filament_catalogue_prices_period",
        ),
        Index(
            "uq_filament_catalogue_prices_current",
            "tenant_id",
            "filament_type_id",
            "variant",
            unique=True,
            postgresql_where=text("superseded_at IS NULL"),
            sqlite_where=text("superseded_at IS NULL"),
        ),
        Index(
            "ix_filament_catalogue_prices_lookup",
            "tenant_id",
            "filament_type_id",
            "variant",
            "effective_from",
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Tenant ID for multi-tenant isolation",
    )
    filament_type_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("filament_types.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Filament type this price is for",
    )
    variant: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="refill",
        server_default="refill",
        comment="What is sold: refill, with_spool, ...",
    )
    amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 4), nullable=False, comment="Price asked, in currency_code"
    )
    currency_code: Mapped[str] = mapped_column(
        String(3), nullable=False, comment="ISO 4217 currency of the amount"
    )
    unit: Mapped[str] = mapped_column(
        String(10), nullable=False, comment="per_spool (with net_weight_grams) or per_kg"
    )
    net_weight_grams: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(10, 2), nullable=True, comment="Filament on a spool, for a per_spool price"
    )
    source_name: Mapped[str] = mapped_column(
        String(200), nullable=False, comment="Store the price was seen at"
    )
    source_url: Mapped[Optional[str]] = mapped_column(
        String(500), nullable=True, comment="Page the price was seen on"
    )
    observed_at: Mapped[date] = mapped_column(
        Date, nullable=False, comment="Day the price was seen"
    )
    provenance: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="observed",
        server_default="observed",
        comment="observed, assumed, policy or measured",
    )
    effective_from: Mapped[date] = mapped_column(
        Date, nullable=False, comment="First day the price is in force"
    )
    effective_to: Mapped[Optional[date]] = mapped_column(
        Date, nullable=True, comment="Last day in force; NULL while current"
    )
    superseded_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True, comment="When a newer price replaced it"
    )
    created_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    filament_type: Mapped["FilamentType"] = relationship(
        "FilamentType", back_populates="catalogue_prices"
    )

    @property
    def is_current(self) -> bool:
        return self.superseded_at is None

    @property
    def per_gram(self) -> Optional[Decimal]:
        """The amount per gram of filament, in the price's own currency, unrounded."""
        amount = Decimal(str(self.amount))
        if self.unit == "per_kg":
            return amount / GRAMS_PER_KG
        if self.net_weight_grams is None:
            return None
        grams = Decimal(str(self.net_weight_grams))
        return amount / grams if grams > 0 else None

    @property
    def per_kg(self) -> Optional[Decimal]:
        per_gram = self.per_gram
        return per_gram * GRAMS_PER_KG if per_gram is not None else None

    def __repr__(self) -> str:
        return (
            f"<FilamentCataloguePrice(type={self.filament_type_id}, variant={self.variant!r}, "
            f"{self.amount} {self.currency_code} {self.unit})>"
        )
