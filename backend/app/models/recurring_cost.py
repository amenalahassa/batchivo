"""A recurring business cost the overhead pool absorbs: a subscription, a licence (spec 018).

The operator's monthly overhead pool is one figure they typed. Some of what is
in it is known exactly -- a software subscription billed every month at a
stated price -- and is better recorded as its own item: with its own currency,
its own provenance (an invoice is ``observed``), and its own history, so that a
price rise changes overhead from the day it took effect and not before.

Rows are written once (Constitution VI). A change of price supersedes the
current row of the series: the old row is closed (``effective_to``,
``superseded_at``) and nothing else on it ever changes. Ending a subscription
closes the current row without a successor. Nothing derived is stored: the
monthly figure in the books currency is computed on read, at the costing
date's exchange rate.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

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
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.base import TimestampMixin, UUIDMixin

RECURRING_PERIODS = ("monthly", "yearly")
RECURRING_PROVENANCES = ("observed", "assumed", "policy")
MONTHS_PER_PERIOD = {"monthly": Decimal("1"), "yearly": Decimal("12")}


class RecurringCost(Base, UUIDMixin, TimestampMixin):
    """One version of one recurring business cost, valid over a period."""

    __tablename__ = "recurring_costs"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_recurring_costs_amount_positive"),
        CheckConstraint("period IN ('monthly', 'yearly')", name="ck_recurring_costs_period"),
        CheckConstraint(
            "provenance IN ('observed', 'assumed', 'policy')",
            name="ck_recurring_costs_provenance",
        ),
        CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from",
            name="ck_recurring_costs_effective_period",
        ),
        Index(
            "uq_recurring_costs_current",
            "tenant_id",
            "series_id",
            unique=True,
            postgresql_where=text("superseded_at IS NULL"),
            sqlite_where=text("superseded_at IS NULL"),
        ),
        Index("ix_recurring_costs_lookup", "tenant_id", "effective_from"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Tenant ID for multi-tenant isolation",
    )
    series_id: Mapped[uuid.UUID] = mapped_column(
        nullable=False,
        index=True,
        comment="Shared by every version of one recurring cost; the first version's id",
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False, comment="What is paid for")
    amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 4), nullable=False, comment="Amount billed each period, in currency_code"
    )
    currency_code: Mapped[str] = mapped_column(
        String(3), nullable=False, comment="ISO 4217 currency of the amount"
    )
    period: Mapped[str] = mapped_column(
        String(10), nullable=False, comment="Billing period: monthly or yearly"
    )
    provenance: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="observed",
        server_default="observed",
        comment="observed (an invoice), policy (a decision) or assumed (an estimate)",
    )
    effective_from: Mapped[date] = mapped_column(
        Date, nullable=False, comment="First day the cost is in force"
    )
    effective_to: Mapped[Optional[date]] = mapped_column(
        Date, nullable=True, comment="Last day in force; NULL while current"
    )
    superseded_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="When this version was closed, by a successor or by ending the cost",
    )
    created_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    @property
    def is_current(self) -> bool:
        return self.superseded_at is None

    @property
    def monthly_amount(self) -> Decimal:
        """The amount per month, in the row's own currency, unrounded."""
        return Decimal(str(self.amount)) / MONTHS_PER_PERIOD[self.period]

    def __repr__(self) -> str:
        return (
            f"<RecurringCost(name={self.name!r}, {self.amount} {self.currency_code} "
            f"{self.period}, from {self.effective_from})>"
        )
