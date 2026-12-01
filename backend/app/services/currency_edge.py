"""Costs and prices in one currency before one is subtracted from the other.

Task T231. Every cost input -- a spool's price, a labour rate, a postage
profile -- is entered in the currency the operator keeps their books in
(``Tenant.currency_code``). A channel may sell in another
(``SalesChannel.currency_code``). The engine itself is currency-blind: it
subtracts whatever it is handed. So the conversion happens here, once, at the
engine's edge -- on the way in, before a cost meets a price -- and nowhere
else.

Two directions, one rule each:

* **A quote** (a margin, a solved price, a ladder, a queue ranking, a
  scenario) converts the book-currency costs into the channel's currency at
  the rate resolved for the day asked about.
* **A settled sale** converts with the rate frozen onto its line at the moment
  of sale (FR-028j): order currency to books. The frozen rate is never
  re-resolved.

A pair with no rate is never treated as parity. A quote reports it as
incomplete and its caller refuses to present a figure; a settled line reports
its make-cost as unconvertible.
"""

import logging
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.services import fx_service

if TYPE_CHECKING:
    from app.models.order import OrderItem
    from app.models.sales_channel import SalesChannel
    from app.models.tenant import Tenant

logger = logging.getLogger(__name__)

ONE = Decimal("1")


class NoExchangeRate(LookupError):
    """A cost cannot be put beside a price: no rate between their currencies."""


@dataclass(frozen=True)
class CostConversion:
    """How a book-currency cost becomes a figure in the currency of a sale."""

    books_currency: str
    sale_currency: str
    #: One unit of the books currency, in the sale currency. ``None`` where no
    #: rate exists -- never ``1``.
    rate: Optional[Decimal]
    as_of: Optional[date] = None
    source: Optional[str] = None
    #: Why the figure is less than certain: a stale rate, or none at all.
    reasons: tuple[str, ...] = field(default_factory=tuple)

    @property
    def known(self) -> bool:
        return self.rate is not None

    def apply(self, amount: Decimal) -> Decimal:
        """``amount`` in the sale currency. Raises if no rate is known."""
        if self.rate is None:
            raise NoExchangeRate(self.reasons[0] if self.reasons else "no exchange rate")
        return Decimal(str(amount)) * self.rate


def _code(value: Optional[str]) -> str:
    return (value or "").strip().upper()


def books_currency(tenant: "Tenant") -> str:
    """The currency the tenant's cost inputs are entered in."""
    return _code(getattr(tenant, "currency_code", None)) or "GBP"


def channel_currency(tenant: "Tenant", channel: object) -> str:
    """The currency a channel sells in: its own, else the books' (T261)."""
    return _code(getattr(channel, "currency_code", None)) or books_currency(tenant)


async def books_to_sale(
    db: AsyncSession,
    tenant: "Tenant",
    sale_currency: Optional[str],
    as_of: date,
) -> CostConversion:
    """The conversion a quote in ``sale_currency`` on ``as_of`` applies to costs."""
    books = books_currency(tenant)
    sale = _code(sale_currency) or books
    if sale == books:
        return CostConversion(books, sale, ONE, as_of, "parity")

    resolved = await fx_service.resolve_rate(db, books, sale, as_of=as_of)
    if resolved is None:
        return CostConversion(
            books,
            sale,
            None,
            reasons=(
                f"no exchange rate from {books} to {sale} is recorded, so costs kept "
                f"in {books} cannot be set against a price in {sale}; enter one by "
                f"hand under exchange rates",
            ),
        )
    reasons: tuple[str, ...] = ()
    if resolved.is_stale:
        reasons = (
            f"costs are converted from {books} to {sale} at the last known rate, "
            f"from {resolved.as_of}: {resolved.reason}",
        )
    return CostConversion(books, sale, resolved.rate, resolved.as_of, resolved.source, reasons)


async def books_to_channel(
    db: AsyncSession, tenant: "Tenant", channel: "SalesChannel", as_of: date
) -> CostConversion:
    """The conversion a quote on ``channel`` applies to costs."""
    return await books_to_sale(
        db, tenant, await channel_currency_as_of(db, tenant, channel, as_of), as_of
    )


async def channel_currency_as_of(
    db: AsyncSession, tenant: "Tenant", channel: object, as_of: date
) -> str:
    """The currency ``channel`` sold in on ``as_of``: its economics period in force.

    The currency is an effective-dated channel decision (T216); the legacy
    ``sales_channels.currency_code`` column is only the fallback for a channel
    with no stored period, never the answer when one exists. Reading the column
    first made a channel switched to CAD still quote in its old default GBP.
    """
    channel_id = getattr(channel, "id", None)
    if channel is None or channel_id is None:
        return channel_currency(tenant, channel)
    from app.services.channel_economics import resolve_economics_row

    row = await resolve_economics_row(db, channel_id, as_of)
    stored = _code(getattr(row, "currency_code", None)) if row is not None else ""
    return stored or channel_currency(tenant, channel)


async def _cost_to_books(
    db: AsyncSession,
    tenant: "Tenant",
    cost_currency: Optional[str],
    as_of: date,
    missing_rate: str,
) -> CostConversion:
    """A cost input entered in a foreign currency, brought into the books.

    The other direction from a quote: the figure is entered in the currency it
    is billed in and becomes a cost input in the books currency, at the rate in
    force on the costing date. No rate is never parity: ``missing_rate`` (with
    ``{source}`` and ``{books}`` placeholders) says why, and the caller reports
    the figure incomplete.
    """
    books = books_currency(tenant)
    source = _code(cost_currency) or books
    if source == books:
        return CostConversion(source, books, ONE, as_of, "parity")

    resolved = await fx_service.resolve_rate(db, source, books, as_of=as_of)
    if resolved is None:
        return CostConversion(
            source, books, None, reasons=(missing_rate.format(source=source, books=books),)
        )
    reasons: tuple[str, ...] = ()
    if resolved.is_stale:
        reasons = (
            f"converted from {source} to {books} at the last known rate, from "
            f"{resolved.as_of}: {resolved.reason}",
        )
    return CostConversion(source, books, resolved.rate, resolved.as_of, resolved.source, reasons)


async def catalogue_to_books(
    db: AsyncSession,
    tenant: "Tenant",
    price_currency: Optional[str],
    as_of: date,
) -> CostConversion:
    """The conversion that brings a store price into the books (spec 017)."""
    return await _cost_to_books(
        db,
        tenant,
        price_currency,
        as_of,
        "no exchange rate from {source} to {books} is recorded, so a catalogue "
        "price in {source} cannot be costed in the books; enter one by hand under "
        "exchange rates",
    )


async def recurring_cost_to_books(
    db: AsyncSession,
    tenant: "Tenant",
    cost_currency: Optional[str],
    as_of: date,
) -> CostConversion:
    """The conversion that brings a recurring business cost into the books (spec 018).

    A subscription is billed in its provider's currency and joins the overhead
    pool in the books currency.
    """
    return await _cost_to_books(
        db,
        tenant,
        cost_currency,
        as_of,
        "no exchange rate from {source} to {books} is recorded, so a recurring "
        "cost billed in {source} cannot join the overhead pool; enter one by hand "
        "under exchange rates",
    )


def cost_in_sale_currency(item: "OrderItem", amount_in_books: Decimal) -> Optional[Decimal]:
    """A settled line's book-currency cost, in the currency it was sold in.

    Through the rate frozen onto the line, which runs from the order's currency
    to the books (one unit of the order currency is ``fx_rate`` in the books),
    so a cost is divided by it. ``None`` where the sale froze no rate: the cost
    is then unconvertible, which is not the same as equal.
    """
    rate = getattr(item, "fx_rate", None)
    if rate is None:
        return None
    rate = Decimal(str(rate))
    if rate <= 0:  # pragma: no cover - the column's own CHECK refuses it
        return None
    return Decimal(str(amount_in_books)) / rate


__all__ = [
    "CostConversion",
    "NoExchangeRate",
    "books_currency",
    "books_to_channel",
    "recurring_cost_to_books",
    "books_to_sale",
    "catalogue_to_books",
    "cost_in_sale_currency",
]
