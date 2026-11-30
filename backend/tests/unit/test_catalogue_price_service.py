"""Recording catalogue prices and reading the one in force (spec 017, FR-001/002/007).

A price is written once. A newer observation of the same variant closes the
current row and inserts a new one; nothing else on the old row changes. The
cost read resolves, for a date, the price in force per type and variant, in
the books currency.
"""

from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.filament_catalogue_price import FilamentCataloguePrice
from app.models.filament_type import FilamentType
from app.models.tenant import Tenant
from app.schemas.filament_catalogue_price import CataloguePriceCreate
from app.services import catalogue_price as catalogue
from app.services.fx_service import set_manual_rate
from app.services.pricing_policy import resolve_cost_policy

NOV = date(2026, 11, 1)
DEC = date(2026, 12, 15)


def _price(amount="17.99", observed=NOV, variant="refill", **extra) -> CataloguePriceCreate:
    data = dict(
        amount=Decimal(amount),
        currency_code="cad",
        unit="per_spool",
        net_weight_grams=Decimal("1000"),
        variant=variant,
        source_name="Bambu Lab CA store",
        source_url="https://ca.store.bambulab.com/",
        observed_at=observed,
    )
    data.update(extra)
    return CataloguePriceCreate(**data)


async def _count(db: AsyncSession, tenant: Tenant) -> int:
    return (
        await db.execute(
            select(func.count())
            .select_from(FilamentCataloguePrice)
            .where(FilamentCataloguePrice.tenant_id == tenant.id)
        )
    ).scalar_one()


@pytest.fixture
async def books_in_cad(db_session: AsyncSession, test_tenant: Tenant) -> Tenant:
    test_tenant.currency_code = "CAD"
    await db_session.commit()
    return test_tenant


# ============================================
# Recording
# ============================================


class TestRecording:
    async def test_first_price_is_current_and_normalised(
        self, db_session: AsyncSession, test_tenant: Tenant, test_filament_type: FilamentType
    ) -> None:
        price = await catalogue.record_price(db_session, test_tenant, test_filament_type, _price())
        await db_session.commit()
        assert price.is_current
        assert price.currency_code == "CAD"
        assert price.effective_from == NOV
        assert price.per_gram == Decimal("17.99") / Decimal("1000")
        assert price.per_kg == Decimal("17.99")

    async def test_a_newer_price_supersedes_and_keeps_history(
        self, db_session: AsyncSession, test_tenant: Tenant, test_filament_type: FilamentType
    ) -> None:
        old = await catalogue.record_price(db_session, test_tenant, test_filament_type, _price())
        await db_session.commit()
        new = await catalogue.record_price(
            db_session, test_tenant, test_filament_type, _price("16.99", DEC)
        )
        await db_session.commit()
        await db_session.refresh(old)
        assert await _count(db_session, test_tenant) == 2
        assert not old.is_current and new.is_current
        assert old.effective_to == date(2026, 12, 14)
        # Nothing but the closing fields moved on the old row.
        assert old.amount == Decimal("17.99")
        assert old.observed_at == NOV

    async def test_a_same_day_correction_closes_on_that_day(
        self, db_session: AsyncSession, test_tenant: Tenant, test_filament_type: FilamentType
    ) -> None:
        old = await catalogue.record_price(db_session, test_tenant, test_filament_type, _price())
        await db_session.commit()
        await catalogue.record_price(
            db_session, test_tenant, test_filament_type, _price("18.49", NOV)
        )
        await db_session.commit()
        await db_session.refresh(old)
        assert old.effective_to == NOV

    async def test_a_backdated_price_is_refused(
        self, db_session: AsyncSession, test_tenant: Tenant, test_filament_type: FilamentType
    ) -> None:
        await catalogue.record_price(db_session, test_tenant, test_filament_type, _price("1", DEC))
        await db_session.commit()
        with pytest.raises(catalogue.CataloguePriceConflict, match="rewrite history"):
            await catalogue.record_price(
                db_session, test_tenant, test_filament_type, _price("2", NOV)
            )

    async def test_variants_are_independent(
        self, db_session: AsyncSession, test_tenant: Tenant, test_filament_type: FilamentType
    ) -> None:
        await catalogue.record_price(db_session, test_tenant, test_filament_type, _price())
        await catalogue.record_price(
            db_session, test_tenant, test_filament_type, _price("21.99", variant="with_spool")
        )
        await db_session.commit()
        current = await catalogue.current_prices_by_type(
            db_session, test_tenant.id, [test_filament_type.id]
        )
        assert [p.variant for p in current[test_filament_type.id]] == ["refill", "with_spool"]

    async def test_list_newest_first_and_current_only(
        self, db_session: AsyncSession, test_tenant: Tenant, test_filament_type: FilamentType
    ) -> None:
        await catalogue.record_price(db_session, test_tenant, test_filament_type, _price())
        await catalogue.record_price(
            db_session, test_tenant, test_filament_type, _price("16.99", DEC)
        )
        await db_session.commit()
        history = await catalogue.list_prices(db_session, test_tenant, test_filament_type.id)
        assert [p.amount for p in history] == [Decimal("16.99"), Decimal("17.99")]
        current = await catalogue.list_prices(
            db_session, test_tenant, test_filament_type.id, include_history=False
        )
        assert [p.amount for p in current] == [Decimal("16.99")]

    async def test_per_kg_price(
        self, db_session: AsyncSession, test_tenant: Tenant, test_filament_type: FilamentType
    ) -> None:
        price = await catalogue.record_price(
            db_session,
            test_tenant,
            test_filament_type,
            _price("26.99", unit="per_kg", net_weight_grams=None),
        )
        assert price.per_gram == Decimal("26.99") / Decimal("1000")


# ============================================
# Resolving for a cost read
# ============================================


class TestResolving:
    async def test_the_price_in_force_on_a_date(
        self, db_session: AsyncSession, books_in_cad: Tenant, test_filament_type: FilamentType
    ) -> None:
        await catalogue.record_price(db_session, books_in_cad, test_filament_type, _price())
        await catalogue.record_price(
            db_session, books_in_cad, test_filament_type, _price("16.00", DEC)
        )
        await db_session.commit()

        before = await catalogue.resolve_in_force(db_session, books_in_cad, date(2026, 10, 1))
        assert before == {}
        november = await catalogue.resolve_in_force(db_session, books_in_cad, date(2026, 12, 1))
        (price,) = november[test_filament_type.id]
        assert price.per_gram_books == Decimal("17.99") / Decimal("1000")
        assert price.observed_at == NOV
        december = await catalogue.resolve_in_force(db_session, books_in_cad, DEC)
        assert december[test_filament_type.id][0].per_gram_books == Decimal("0.016")

    async def test_converted_into_the_books_at_a_recorded_rate(
        self, db_session: AsyncSession, test_tenant: Tenant, test_filament_type: FilamentType
    ) -> None:
        # Books in GBP (the default); the store price is in CAD.
        await catalogue.record_price(db_session, test_tenant, test_filament_type, _price("20"))
        await set_manual_rate(
            db_session, base="CAD", quote="GBP", rate=Decimal("0.55"), rate_date=DEC
        )
        await db_session.commit()
        resolved = await catalogue.resolve_in_force(db_session, test_tenant, DEC)
        (price,) = resolved[test_filament_type.id]
        assert price.fx_rate == Decimal("0.55")
        assert price.per_gram_books == Decimal("20") / Decimal("1000") * Decimal("0.55")

    async def test_no_rate_is_not_parity(
        self, db_session: AsyncSession, test_tenant: Tenant, test_filament_type: FilamentType
    ) -> None:
        await catalogue.record_price(db_session, test_tenant, test_filament_type, _price("20"))
        await db_session.commit()
        resolved = await catalogue.resolve_in_force(db_session, test_tenant, NOV)
        (price,) = resolved[test_filament_type.id]
        assert price.per_gram_books is None
        assert "no exchange rate from CAD to GBP" in price.reasons[0]

    async def test_resolve_cost_policy_carries_the_catalogue(
        self, db_session: AsyncSession, books_in_cad: Tenant, test_filament_type: FilamentType
    ) -> None:
        await catalogue.record_price(db_session, books_in_cad, test_filament_type, _price())
        await db_session.commit()
        policy = await resolve_cost_policy(db_session, books_in_cad, DEC)
        assert test_filament_type.id in policy.catalogue
        assert policy.catalogue[test_filament_type.id][0].label.endswith(test_filament_type.color)

    async def test_another_tenants_prices_are_not_read(
        self, db_session: AsyncSession, books_in_cad: Tenant, test_filament_type: FilamentType
    ) -> None:
        other = Tenant(id=uuid4(), name="Other", slug=f"other-{uuid4().hex[:8]}", settings={})
        db_session.add(other)
        await db_session.commit()
        await catalogue.record_price(db_session, books_in_cad, test_filament_type, _price())
        await db_session.commit()
        assert await catalogue.resolve_in_force(db_session, other, DEC) == {}
