"""Catalogue prices of filament types: recording them and reading the one in force (spec 017).

Two jobs, one place:

* **Recording** is insert-only (Constitution VI). A newer observation of the
  same variant supersedes the current row: the old row is closed the day before
  the new one opens (the same day for a same-day correction) and nothing else
  on it changes. An observation older than the one in force is refused: history
  is not rewritten backwards.
* **Resolving** returns, for a costing date, the price in force per filament
  type and variant -- the row with the latest ``effective_from`` on or before
  the date, the newest row winning a same-day tie -- with its per-gram figure
  converted into the books currency through :mod:`app.services.currency_edge`.

The cost engine is synchronous and issues no queries, so the resolved figures
reach it on the frozen :class:`~app.services.pricing_policy.CostPolicy`
(``policy.catalogue``), resolved once per cost read beside the policy. That is
the only path a catalogue price takes into a cost (Constitution III).
"""

import logging
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import TYPE_CHECKING, Mapping, Optional, Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.filament_catalogue_price import FilamentCataloguePrice
from app.services import currency_edge

if TYPE_CHECKING:
    from app.models.filament_type import FilamentType
    from app.models.tenant import Tenant
    from app.models.user import User
    from app.schemas.filament_catalogue_price import CataloguePriceCreate

logger = logging.getLogger(__name__)

ONE_DAY = timedelta(days=1)


class CataloguePriceConflict(ValueError):
    """A price that would rewrite history: observed before the one in force."""


@dataclass(frozen=True)
class CataloguePerGram:
    """One catalogue price in force, as the cost engine reads it.

    ``per_gram_books`` is ``None`` when the price cannot be brought into the
    books currency; ``reasons`` then says why, and the line is reported
    incomplete rather than costed at zero (FR-019).
    """

    price_id: uuid.UUID
    filament_type_id: uuid.UUID
    label: str
    variant: str
    amount: Decimal
    currency_code: str
    unit: str
    net_weight_grams: Optional[Decimal]
    per_gram: Optional[Decimal]
    per_gram_books: Optional[Decimal]
    fx_rate: Optional[Decimal]
    source_name: str
    source_url: Optional[str]
    observed_at: date
    provenance: str
    fx_note: Optional[str] = None
    reasons: tuple[str, ...] = field(default_factory=tuple)


#: Filament type id -> the prices in force for it, one per variant.
CatalogueMap = Mapping[uuid.UUID, tuple[CataloguePerGram, ...]]


def filament_type_label(filament_type: "FilamentType") -> str:
    """``Brand MATERIAL Colour``, as a breakdown names a catalogue line."""
    material = getattr(filament_type, "__dict__", {}).get("material_type")
    code = getattr(material, "code", None)
    parts = [filament_type.brand, code, filament_type.color]
    return " ".join(str(part) for part in parts if part)


async def record_price(
    db: AsyncSession,
    tenant: "Tenant",
    filament_type: "FilamentType",
    data: "CataloguePriceCreate",
    *,
    user: Optional["User"] = None,
) -> FilamentCataloguePrice:
    """Record an observed price, superseding the current one for the same variant.

    Raises :class:`CataloguePriceConflict` for an observation older than the
    price in force. Flushes; the caller commits.
    """
    current = (
        await db.execute(
            select(FilamentCataloguePrice)
            .where(
                FilamentCataloguePrice.tenant_id == tenant.id,
                FilamentCataloguePrice.filament_type_id == filament_type.id,
                FilamentCataloguePrice.variant == data.variant,
                FilamentCataloguePrice.superseded_at.is_(None),
            )
            .with_for_update()
        )
    ).scalar_one_or_none()

    if current is not None:
        if data.observed_at < current.effective_from:
            raise CataloguePriceConflict(
                f"the {data.variant} price in force was observed on {current.effective_from}; "
                f"a price observed on {data.observed_at} would rewrite history, so it is refused"
            )
        current.superseded_at = datetime.now(timezone.utc)
        current.effective_to = max(data.observed_at - ONE_DAY, current.effective_from)
        await db.flush()

    price = FilamentCataloguePrice(
        tenant_id=tenant.id,
        filament_type_id=filament_type.id,
        variant=data.variant,
        amount=data.amount,
        currency_code=data.currency_code,
        unit=data.unit,
        # Kept for reference on a per-kg price, never used to cost it.
        net_weight_grams=data.net_weight_grams,
        source_name=data.source_name,
        source_url=data.source_url,
        observed_at=data.observed_at,
        provenance=data.provenance,
        effective_from=data.observed_at,
        created_by_user_id=getattr(user, "id", None),
        notes=data.notes,
    )
    db.add(price)
    await db.flush()
    logger.info(
        f"Recorded catalogue price {price.id} for filament type {filament_type.id} "
        f"({data.variant}, {data.amount} {data.currency_code} {data.unit})"
    )
    return price


async def list_prices(
    db: AsyncSession,
    tenant: "Tenant",
    filament_type_id: uuid.UUID,
    *,
    variant: Optional[str] = None,
    include_history: bool = True,
) -> list[FilamentCataloguePrice]:
    """A filament type's prices, newest first."""
    query = select(FilamentCataloguePrice).where(
        FilamentCataloguePrice.tenant_id == tenant.id,
        FilamentCataloguePrice.filament_type_id == filament_type_id,
    )
    if variant:
        query = query.where(FilamentCataloguePrice.variant == variant.strip().lower())
    if not include_history:
        query = query.where(FilamentCataloguePrice.superseded_at.is_(None))
    query = query.order_by(
        FilamentCataloguePrice.effective_from.desc(),
        FilamentCataloguePrice.created_at.desc(),
        FilamentCataloguePrice.variant,
    )
    return list((await db.execute(query)).scalars().all())


async def current_prices_by_type(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    filament_type_ids: Sequence[uuid.UUID],
) -> dict[uuid.UUID, list[FilamentCataloguePrice]]:
    """The current price of each variant, for each of these filament types."""
    found: dict[uuid.UUID, list[FilamentCataloguePrice]] = {
        type_id: [] for type_id in filament_type_ids
    }
    if not filament_type_ids:
        return found
    rows = (
        (
            await db.execute(
                select(FilamentCataloguePrice)
                .where(
                    FilamentCataloguePrice.tenant_id == tenant_id,
                    FilamentCataloguePrice.filament_type_id.in_(list(filament_type_ids)),
                    FilamentCataloguePrice.superseded_at.is_(None),
                )
                .order_by(FilamentCataloguePrice.variant)
            )
        )
        .scalars()
        .all()
    )
    for row in rows:
        found.setdefault(row.filament_type_id, []).append(row)
    return found


def _in_force(rows: Sequence[FilamentCataloguePrice], as_of: date) -> list[FilamentCataloguePrice]:
    """Per (type, variant), the row with the latest start on or before ``as_of``."""
    chosen: dict[tuple[uuid.UUID, str], FilamentCataloguePrice] = {}
    for row in rows:
        if row.effective_from > as_of:
            continue
        key = (row.filament_type_id, row.variant)
        best = chosen.get(key)
        if best is None or (row.effective_from, row.created_at) > (
            best.effective_from,
            best.created_at,
        ):
            chosen[key] = row
    return list(chosen.values())


async def resolve_in_force(
    db: AsyncSession,
    tenant: "Tenant",
    as_of: date,
) -> dict[uuid.UUID, tuple[CataloguePerGram, ...]]:
    """Every catalogue price in force on ``as_of``, per gram in the books currency.

    One query for the prices, one exchange-rate resolution per foreign
    currency among them. A tenant with no catalogue issues the one query.
    """
    rows = (
        (
            await db.execute(
                select(FilamentCataloguePrice)
                .where(
                    FilamentCataloguePrice.tenant_id == tenant.id,
                    FilamentCataloguePrice.effective_from <= as_of,
                )
                .options(selectinload(FilamentCataloguePrice.filament_type))
            )
        )
        .scalars()
        .all()
    )
    in_force = _in_force(rows, as_of)
    if not in_force:
        return {}

    conversions: dict[str, currency_edge.CostConversion] = {}
    for currency in sorted({row.currency_code.upper() for row in in_force}):
        conversions[currency] = await currency_edge.catalogue_to_books(db, tenant, currency, as_of)

    resolved: dict[uuid.UUID, list[CataloguePerGram]] = {}
    for row in in_force:
        conversion = conversions[row.currency_code.upper()]
        per_gram = row.per_gram
        reasons: list[str] = []
        fx_note: Optional[str] = None
        label = filament_type_label(row.filament_type)
        if per_gram is None:
            reasons.append(
                f"the {row.variant} catalogue price of {label} has no net weight, so no "
                f"per-gram cost can be derived"
            )
            per_gram_books = None
        elif not conversion.known:
            reasons.extend(conversion.reasons)
            per_gram_books = None
        else:
            per_gram_books = conversion.apply(per_gram)
            if conversion.reasons:
                fx_note = conversion.reasons[0]
        resolved.setdefault(row.filament_type_id, []).append(
            CataloguePerGram(
                price_id=row.id,
                filament_type_id=row.filament_type_id,
                label=label,
                variant=row.variant,
                amount=Decimal(str(row.amount)),
                currency_code=row.currency_code.upper(),
                unit=row.unit,
                net_weight_grams=(
                    Decimal(str(row.net_weight_grams)) if row.net_weight_grams is not None else None
                ),
                per_gram=per_gram,
                per_gram_books=per_gram_books,
                fx_rate=conversion.rate,
                source_name=row.source_name,
                source_url=row.source_url,
                observed_at=row.observed_at,
                provenance=row.provenance,
                fx_note=fx_note,
                reasons=tuple(reasons),
            )
        )
    return {
        type_id: tuple(sorted(prices, key=lambda price: price.variant))
        for type_id, prices in resolved.items()
    }


def choose_price(
    prices: Sequence[CataloguePerGram],
    variant: Optional[str],
) -> Optional[CataloguePerGram]:
    """The price a line costs at: its named variant, else the cheapest per gram.

    The cheapest is chosen among prices that can be costed; a tie goes to the
    alphabetically first variant, so the choice is stable. When none can be
    costed, the first is returned so its reasons can be reported.
    """
    if not prices:
        return None
    if variant:
        wanted = variant.strip().lower()
        return next((price for price in prices if price.variant == wanted), None)
    costable = [price for price in prices if price.per_gram_books is not None]
    if not costable:
        return prices[0]
    return min(costable, key=lambda price: (price.per_gram_books, price.variant))


__all__ = [
    "CatalogueMap",
    "CataloguePerGram",
    "CataloguePriceConflict",
    "choose_price",
    "current_prices_by_type",
    "filament_type_label",
    "list_prices",
    "record_price",
    "resolve_in_force",
]
