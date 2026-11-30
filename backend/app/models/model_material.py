"""ModelMaterial model for Bill of Materials (BOM) tracking."""

import uuid
from decimal import Decimal
from typing import TYPE_CHECKING, Optional

from sqlalchemy import CheckConstraint, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base import TimestampMixin, UUIDMixin

if TYPE_CHECKING:
    from app.models.filament_type import FilamentType
    from app.models.model import Model
    from app.models.spool import Spool


class ModelMaterial(Base, UUIDMixin, TimestampMixin):
    """
    Bill of Materials (BOM) entry linking models to filament spools.

    Tracks which materials (spools) are used in a model and how much.

    ``cost_per_gram`` is an operator override and is normally empty: the line
    then costs at its spool's landed per-gram figure, derived on read
    (task T254, FR-008, FR-049). It used to hold a figure the browser computed
    from nominal weight when the line was added, which left out the remainder,
    the purchase's shipping and its tax, and never followed a later price
    change. Consumed material is frozen on ``ProductionRunMaterial`` and a sale
    on its snapshot, so nothing historical depends on this column.

    A line may name a filament type instead of a spool (spec 017): a product
    designed before a spool of every colour is in stock. Such a line costs at
    the type's catalogue price in force; a spool, when present, still wins.
    """

    __tablename__ = "model_materials"
    __table_args__ = (
        CheckConstraint(
            "spool_id IS NOT NULL OR filament_type_id IS NOT NULL",
            name="ck_model_materials_spool_or_filament_type",
        ),
    )

    # References
    model_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("models.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Model this material belongs to",
    )

    spool_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("spools.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
        comment="Spool used; NULL for a line costed from a filament type's catalogue price",
    )

    filament_type_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("filament_types.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
        comment="Filament type, for a line costed from its catalogue price (spec 017)",
    )

    catalogue_variant: Mapped[Optional[str]] = mapped_column(
        String(30),
        nullable=True,
        comment="Catalogue variant to cost at (refill, with_spool); NULL = cheapest",
    )

    # Usage & Cost
    weight_grams: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
        comment="Weight of this material used in model (grams)",
    )

    cost_per_gram: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(10, 4),
        nullable=True,
        comment="Operator override of the per-gram cost; NULL derives it from the spool",
    )

    # Relationships
    model: Mapped["Model"] = relationship(
        "Model",
        back_populates="materials",
    )

    spool: Mapped[Optional["Spool"]] = relationship(
        "Spool",
        lazy="joined",
    )

    filament_type: Mapped[Optional["FilamentType"]] = relationship(
        "FilamentType",
        lazy="joined",
    )

    @property
    def basis(self) -> Optional[str]:
        """What the line is costed from: ``override``, ``spool`` or ``catalogue``."""
        if self.cost_per_gram is not None:
            return "override"
        if self.spool_id is not None:
            return "spool"
        if self.filament_type_id is not None:
            return "catalogue"
        return None

    def __repr__(self) -> str:
        return f"<ModelMaterial(model_id={self.model_id}, spool_id={self.spool_id}, weight={self.weight_grams}g)>"

    @property
    def resolved_cost_per_gram(self) -> Optional[Decimal]:
        """The per-gram figure this line costs at: the override, else the spool's."""
        from app.services.landed_cost import material_cost_per_gram

        return material_cost_per_gram(self).cost_per_gram

    @property
    def line_cost(self) -> Optional[Decimal]:
        """Weight times the resolved per-gram figure, unrounded, for display."""
        per_gram = self.resolved_cost_per_gram
        if per_gram is None:
            return None
        return Decimal(str(self.weight_grams)) * per_gram
