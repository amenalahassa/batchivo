"""Recurring business costs: recording their versions and reading those in force (spec 018).

Two jobs, one place:

* **Recording** is insert-only (Constitution VI). A new cost opens a series. A
  change of price supersedes the series' current version: the old version is
  closed the day before the new one opens (the same day for a same-day
  correction) and nothing else on it changes. Ending a cost closes its current
  version with no successor. A change dated before the version in force is
  refused: history is not rewritten backwards.
* **Resolving** returns, for a costing date, the version in force of each
  series with its monthly figure converted into the books currency through
  :mod:`app.services.currency_edge`. Their sum joins the overhead pool the
  engine absorbs per machine-hour.

The cost engine is synchronous and issues no queries, so the resolved figures
reach it on the frozen :class:`~app.services.pricing_policy.CostPolicy`
(``policy.recurring``), resolved once per cost read beside the policy. That is
the only path a recurring cost takes into a price (Constitution III).
"""

import logging
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import TYPE_CHECKING, Optional, Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.recurring_cost import RecurringCost
from app.services import currency_edge

if TYPE_CHECKING:
    from app.models.tenant import Tenant
    from app.models.user import User
    from app.schemas.recurring_cost import RecurringCostCreate, RecurringCostSupersede

logger = logging.getLogger(__name__)

ONE_DAY = timedelta(days=1)
ZERO = Decimal("0")


class RecurringCostNotFound(LookupError):
    """No recurring cost with this id in this tenant."""


class RecurringCostConflict(ValueError):
    """A change that would rewrite history or touch a closed version."""


@dataclass(frozen=True)
class RecurringCostInForce:
    """One recurring cost in force on a date, as the overhead pool reads it.

    ``monthly_books`` is ``None`` when the cost cannot be brought into the
    books currency; ``reasons`` then says why, and the overhead it would add
    is reported incomplete rather than costed at parity or at zero (FR-019).
    """

    cost_id: uuid.UUID
    series_id: uuid.UUID
    name: str
    amount: Decimal
    currency_code: str
    period: str
    monthly_amount: Decimal
    monthly_books: Optional[Decimal]
    fx_rate: Optional[Decimal]
    provenance: str
    effective_from: date
    fx_note: Optional[str] = None
    reasons: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class RecurringOverhead:
    """Every recurring cost in force on one date, and what they add per month."""

    as_of: date
    items: tuple[RecurringCostInForce, ...] = ()

    @property
    def monthly_books(self) -> Decimal:
        """The monthly sum, in the books currency, of the costs that convert."""
        return sum(
            (item.monthly_books for item in self.items if item.monthly_books is not None), ZERO
        )

    @property
    def reasons(self) -> tuple[str, ...]:
        """Why some of the recurring costs could not join the pool."""
        return tuple(reason for item in self.items for reason in item.reasons)

    @property
    def costed_items(self) -> tuple[RecurringCostInForce, ...]:
        return tuple(item for item in self.items if item.monthly_books is not None)


def _normalise_currency(code: str) -> str:
    return code.strip().upper()


async def record_cost(
    db: AsyncSession,
    tenant: "Tenant",
    data: "RecurringCostCreate",
    *,
    user: Optional["User"] = None,
) -> RecurringCost:
    """Open a new recurring-cost series with its first version. Flushes; the caller commits."""
    cost_id = uuid.uuid4()
    cost = RecurringCost(
        id=cost_id,
        tenant_id=tenant.id,
        series_id=cost_id,
        name=data.name.strip(),
        amount=data.amount,
        currency_code=_normalise_currency(data.currency_code),
        period=data.period,
        provenance=data.provenance,
        effective_from=data.effective_from,
        created_by_user_id=getattr(user, "id", None),
        notes=data.notes,
    )
    db.add(cost)
    await db.flush()
    logger.info(
        f"Recorded recurring cost {cost.id} for tenant {tenant.id} "
        f"({cost.name}, {cost.amount} {cost.currency_code} {cost.period})"
    )
    return cost


async def _current_version(db: AsyncSession, tenant: "Tenant", cost_id: uuid.UUID) -> RecurringCost:
    """The version named, locked; it must exist in this tenant and still be current."""
    cost = (
        await db.execute(
            select(RecurringCost)
            .where(RecurringCost.id == cost_id, RecurringCost.tenant_id == tenant.id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if cost is None:
        raise RecurringCostNotFound(f"recurring cost {cost_id} not found")
    if cost.superseded_at is not None:
        raise RecurringCostConflict(
            f"this version of {cost.name!r} was already closed on {cost.effective_to}; "
            f"change the version in force instead"
        )
    return cost


async def supersede_cost(
    db: AsyncSession,
    tenant: "Tenant",
    cost_id: uuid.UUID,
    data: "RecurringCostSupersede",
    *,
    user: Optional["User"] = None,
) -> RecurringCost:
    """Replace the version in force with a new one from ``data.effective_from``.

    Fields the change does not name are carried forward. The old version is
    closed, never edited otherwise. Raises :class:`RecurringCostNotFound` or
    :class:`RecurringCostConflict`. Flushes; the caller commits.
    """
    current = await _current_version(db, tenant, cost_id)
    if data.effective_from < current.effective_from:
        raise RecurringCostConflict(
            f"the version of {current.name!r} in force starts on {current.effective_from}; "
            f"a change from {data.effective_from} would rewrite history, so it is refused"
        )
    current.superseded_at = datetime.now(timezone.utc)
    current.effective_to = max(data.effective_from - ONE_DAY, current.effective_from)
    await db.flush()

    successor = RecurringCost(
        tenant_id=tenant.id,
        series_id=current.series_id,
        name=(data.name or current.name).strip(),
        amount=data.amount if data.amount is not None else current.amount,
        currency_code=_normalise_currency(data.currency_code or current.currency_code),
        period=data.period or current.period,
        provenance=data.provenance or current.provenance,
        effective_from=data.effective_from,
        created_by_user_id=getattr(user, "id", None),
        notes=data.notes if data.notes is not None else current.notes,
    )
    db.add(successor)
    await db.flush()
    logger.info(
        f"Superseded recurring cost {current.id} with {successor.id} from "
        f"{successor.effective_from} ({successor.amount} {successor.currency_code} "
        f"{successor.period})"
    )
    return successor


async def end_cost(
    db: AsyncSession,
    tenant: "Tenant",
    cost_id: uuid.UUID,
    effective_to: date,
) -> RecurringCost:
    """Stop a recurring cost: its version in force closes on ``effective_to``.

    Raises :class:`RecurringCostNotFound` or :class:`RecurringCostConflict`.
    Flushes; the caller commits.
    """
    current = await _current_version(db, tenant, cost_id)
    if effective_to < current.effective_from:
        raise RecurringCostConflict(
            f"the version of {current.name!r} in force starts on {current.effective_from}; "
            f"it cannot end on {effective_to}, before it began"
        )
    current.effective_to = effective_to
    current.superseded_at = datetime.now(timezone.utc)
    await db.flush()
    logger.info(f"Ended recurring cost {current.id} on {effective_to}")
    return current


async def list_costs(
    db: AsyncSession,
    tenant: "Tenant",
    *,
    include_history: bool = False,
) -> list[RecurringCost]:
    """The tenant's recurring costs, current versions only unless history is asked for."""
    query = select(RecurringCost).where(RecurringCost.tenant_id == tenant.id)
    if not include_history:
        query = query.where(RecurringCost.superseded_at.is_(None))
    query = query.order_by(
        RecurringCost.name, RecurringCost.effective_from.desc(), RecurringCost.created_at.desc()
    )
    return list((await db.execute(query)).scalars().all())


def _version_rank(row: RecurringCost) -> tuple:
    """Later versions rank higher: by start, then the open one, then the later close."""
    closed_at = row.superseded_at or datetime.max.replace(tzinfo=timezone.utc)
    created = row.created_at or datetime.min.replace(tzinfo=timezone.utc)
    return (row.effective_from, row.superseded_at is None, closed_at, created)


def in_force(rows: Sequence[RecurringCost], as_of: date) -> list[RecurringCost]:
    """Per series, the version in force on ``as_of``: started, not yet ended, the latest."""
    chosen: dict[uuid.UUID, RecurringCost] = {}
    for row in rows:
        if row.effective_from > as_of:
            continue
        if row.effective_to is not None and row.effective_to < as_of:
            continue
        best = chosen.get(row.series_id)
        if best is None or _version_rank(row) > _version_rank(best):
            chosen[row.series_id] = row
    return sorted(chosen.values(), key=lambda row: (row.name, str(row.series_id)))


async def resolve_in_force(
    db: AsyncSession,
    tenant: "Tenant",
    as_of: date,
) -> RecurringOverhead:
    """Every recurring cost in force on ``as_of``, per month in the books currency.

    One query for the costs, one exchange-rate resolution per foreign currency
    among them. A tenant with no recurring costs issues the one query.
    """
    rows = (
        (
            await db.execute(
                select(RecurringCost).where(
                    RecurringCost.tenant_id == tenant.id,
                    RecurringCost.effective_from <= as_of,
                )
            )
        )
        .scalars()
        .all()
    )
    current = in_force(rows, as_of)
    if not current:
        return RecurringOverhead(as_of=as_of)

    conversions: dict[str, currency_edge.CostConversion] = {}
    for currency in sorted({row.currency_code.upper() for row in current}):
        conversions[currency] = await currency_edge.recurring_cost_to_books(
            db, tenant, currency, as_of
        )

    items: list[RecurringCostInForce] = []
    for row in current:
        conversion = conversions[row.currency_code.upper()]
        monthly = row.monthly_amount
        reasons: tuple[str, ...] = ()
        fx_note: Optional[str] = None
        if conversion.known:
            monthly_books: Optional[Decimal] = conversion.apply(monthly)
            if conversion.reasons:
                fx_note = conversion.reasons[0]
        else:
            monthly_books = None
            reasons = tuple(f"{row.name}: {reason}" for reason in conversion.reasons)
        items.append(
            RecurringCostInForce(
                cost_id=row.id,
                series_id=row.series_id,
                name=row.name,
                amount=Decimal(str(row.amount)),
                currency_code=row.currency_code.upper(),
                period=row.period,
                monthly_amount=monthly,
                monthly_books=monthly_books,
                fx_rate=conversion.rate,
                provenance=row.provenance,
                effective_from=row.effective_from,
                fx_note=fx_note,
                reasons=reasons,
            )
        )
    return RecurringOverhead(as_of=as_of, items=tuple(items))


__all__ = [
    "RecurringCostConflict",
    "RecurringCostInForce",
    "RecurringCostNotFound",
    "RecurringOverhead",
    "end_cost",
    "in_force",
    "list_costs",
    "record_cost",
    "resolve_in_force",
    "supersede_cost",
]
