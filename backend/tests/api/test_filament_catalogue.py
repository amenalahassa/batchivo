"""Catalogue prices, spool-less bill-of-materials lines and their costs over HTTP (spec 017).

Covers the contract the MCP tools and screens depend on: recording and
listing prices (201, 401, 422, 404, 409), the types batch, a bill-of-materials
line by filament type, and every cost read -- model cost, product cost, margin
and solve -- costing that line from the catalogue through the one engine.
"""

from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.models.fee_rule import FeeRule
from app.models.filament_type import FilamentType
from app.models.material import MaterialType
from app.models.model import Model
from app.models.product import Product
from app.models.product_model import ProductModel
from app.models.product_pricing import ProductPricing
from app.models.sales_channel import SalesChannel
from app.models.spool import Spool
from app.models.tenant import Tenant
from app.services.fx_service import set_manual_rate

pytestmark = pytest.mark.asyncio

API = "/api/v1"
OBSERVED = "2026-11-01"


def _price_body(**extra) -> dict:
    body = {
        "amount": "20.00",
        "currency_code": "CAD",
        "unit": "per_spool",
        "net_weight_grams": "1000",
        "variant": "refill",
        "source_name": "Bambu Lab CA store",
        "source_url": "https://ca.store.bambulab.com/products/petg-basic",
        "observed_at": OBSERVED,
    }
    body.update(extra)
    return body


@pytest_asyncio.fixture
async def books_in_cad(db_session: AsyncSession, test_tenant: Tenant) -> Tenant:
    test_tenant.currency_code = "CAD"
    await db_session.commit()
    return test_tenant


async def _priced_type(client: AsyncClient, filament_type: FilamentType, **extra) -> dict:
    response = await client.post(
        f"{API}/filament-types/{filament_type.id}/catalogue-prices", json=_price_body(**extra)
    )
    assert response.status_code == 201, response.text
    return response.json()


def _reload_lines(model: Model) -> None:
    """The test shares one session with the app: drop the model's cached line list.

    In production every request has a session of its own; here the model's
    ``materials`` were loaded (empty) by the fixture and would be served stale.
    """
    from sqlalchemy.orm import object_session

    session = object_session(model)
    if session is not None:
        session.expire(model, ["materials"])


async def _catalogue_line(client: AsyncClient, model: Model, filament_type, grams="1000"):
    response = await client.post(
        f"{API}/models/{model.id}/materials",
        json={"weight_grams": grams, "filament_type_id": str(filament_type.id)},
    )
    assert response.status_code == 201, response.text
    _reload_lines(model)
    return response.json()


# ============================================
# Catalogue prices
# ============================================


class TestCataloguePrices:
    async def test_record_returns_201_with_per_kg(
        self, client: AsyncClient, test_filament_type: FilamentType
    ) -> None:
        body = await _priced_type(client, test_filament_type, amount="17.99")
        assert body["amount"] == "17.9900"
        assert Decimal(body["per_kg"]) == Decimal("17.99")
        assert body["is_current"] is True
        assert body["provenance"] == "observed"
        assert body["effective_from"] == OBSERVED

    async def test_unauthenticated_is_401(
        self, unauthenticated_client: AsyncClient, test_filament_type: FilamentType
    ) -> None:
        response = await unauthenticated_client.post(
            f"{API}/filament-types/{test_filament_type.id}/catalogue-prices", json=_price_body()
        )
        assert response.status_code == 401

    @pytest.mark.parametrize(
        "change",
        [
            {"amount": "0"},
            {"amount": "-1"},
            {"currency_code": "CA"},
            {"unit": "per_box"},
            {"net_weight_grams": None},
            {"provenance": "rumour"},
            {"source_url": "ftp://store"},
            {"source_name": ""},
        ],
    )
    async def test_invalid_body_is_422(
        self, client: AsyncClient, test_filament_type: FilamentType, change: dict
    ) -> None:
        response = await client.post(
            f"{API}/filament-types/{test_filament_type.id}/catalogue-prices",
            json=_price_body(**change),
        )
        assert response.status_code == 422

    async def test_unknown_type_is_404(self, client: AsyncClient) -> None:
        response = await client.post(
            f"{API}/filament-types/{uuid4()}/catalogue-prices", json=_price_body()
        )
        assert response.status_code == 404
        listed = await client.get(f"{API}/filament-types/{uuid4()}/catalogue-prices")
        assert listed.status_code == 404

    async def test_backdating_is_409_and_history_is_listed(
        self, client: AsyncClient, test_filament_type: FilamentType
    ) -> None:
        await _priced_type(client, test_filament_type)
        await _priced_type(client, test_filament_type, amount="18.50", observed_at="2026-12-01")
        refused = await client.post(
            f"{API}/filament-types/{test_filament_type.id}/catalogue-prices",
            json=_price_body(observed_at="2026-10-01"),
        )
        assert refused.status_code == 409

        history = await client.get(f"{API}/filament-types/{test_filament_type.id}/catalogue-prices")
        items = history.json()["items"]
        assert [item["amount"] for item in items] == ["18.5000", "20.0000"]
        assert items[1]["effective_to"] == "2026-11-30"
        current = await client.get(
            f"{API}/filament-types/{test_filament_type.id}/catalogue-prices",
            params={"include_history": "false"},
        )
        assert current.json()["total"] == 1

    async def test_type_reads_carry_current_prices(
        self, client: AsyncClient, test_filament_type: FilamentType
    ) -> None:
        await _priced_type(client, test_filament_type)
        one = await client.get(f"{API}/filament-types/{test_filament_type.id}")
        assert one.json()["catalogue_prices"][0]["source_name"] == "Bambu Lab CA store"
        listed = await client.get(f"{API}/filament-types")
        assert listed.json()["filament_types"][0]["catalogue_prices"][0]["variant"] == "refill"
        aggregated = await client.get(f"{API}/filament-types/aggregated")
        row = aggregated.json()["filament_types"][0]
        assert row["catalogue_prices"][0]["observed_at"] == OBSERVED


# ============================================
# Types batch
# ============================================


class TestTypesBatch:
    async def test_creates_then_finds(self, client: AsyncClient) -> None:
        items = [
            {"material_type_code": "petg", "brand": "Bambu Lab", "color": "Black",
             "color_hex": "000000", "finish": "basic"},
            {"material_type_code": "PLA", "brand": "Bambu Lab", "color": "White"},
        ]  # fmt: skip
        first = await client.post(f"{API}/filament-types/types-batch", json={"items": items})
        assert first.status_code == 201, first.text
        assert first.json()["created"] == 2
        again = await client.post(f"{API}/filament-types/types-batch", json={"items": items})
        assert again.json()["created"] == 0
        assert again.json()["existing"] == 2
        assert again.json()["items"][0]["material_type_code"] == "PETG"

    async def test_unknown_material_is_422_naming_known_codes(self, client: AsyncClient) -> None:
        response = await client.post(
            f"{API}/filament-types/types-batch",
            json={"items": [{"material_type_code": "WOOD", "brand": "X", "color": "Y"}]},
        )
        assert response.status_code == 422
        assert "PETG" in response.json()["detail"]

    async def test_no_material_is_422(self, client: AsyncClient) -> None:
        response = await client.post(
            f"{API}/filament-types/types-batch", json={"items": [{"brand": "X", "color": "Y"}]}
        )
        assert response.status_code == 422

    async def test_unauthenticated_is_401(self, unauthenticated_client: AsyncClient) -> None:
        response = await unauthenticated_client.post(
            f"{API}/filament-types/types-batch",
            json={"items": [{"material_type_code": "PLA", "brand": "X", "color": "Y"}]},
        )
        assert response.status_code == 401


# ============================================
# Bill of materials by filament type
# ============================================


class TestBillOfMaterials:
    async def test_line_by_type_is_created(
        self, client: AsyncClient, test_model: Model, test_filament_type: FilamentType
    ) -> None:
        line = await _catalogue_line(client, test_model, test_filament_type, "3514.6")
        assert line["spool_id"] is None
        assert line["basis"] == "catalogue"
        assert line["filament_type"]["color"] == "Red"
        assert line["filament_type"]["material_type_code"] == "PLA"

    async def test_neither_spool_nor_type_is_422(
        self, client: AsyncClient, test_model: Model
    ) -> None:
        response = await client.post(
            f"{API}/models/{test_model.id}/materials", json={"weight_grams": "10"}
        )
        assert response.status_code == 422

    async def test_another_tenants_type_is_404(
        self, client: AsyncClient, db_session: AsyncSession, test_model: Model,
        test_material_type: MaterialType,
    ) -> None:  # fmt: skip
        other = Tenant(id=uuid4(), name="Other", slug=f"other-{uuid4().hex[:8]}", settings={})
        db_session.add(other)
        await db_session.flush()
        foreign = FilamentType(
            id=uuid4(), tenant_id=other.id, material_type_id=test_material_type.id,
            brand="Theirs", color="Blue",
        )  # fmt: skip
        db_session.add(foreign)
        await db_session.commit()
        response = await client.post(
            f"{API}/models/{test_model.id}/materials",
            json={"weight_grams": "10", "filament_type_id": str(foreign.id)},
        )
        assert response.status_code == 404

    async def test_unauthenticated_is_401(
        self, unauthenticated_client: AsyncClient, test_model: Model
    ) -> None:
        response = await unauthenticated_client.post(
            f"{API}/models/{test_model.id}/materials",
            json={"weight_grams": "10", "filament_type_id": str(uuid4())},
        )
        assert response.status_code == 401

    async def test_a_referenced_type_cannot_be_deleted(
        self, client: AsyncClient, test_model: Model, test_filament_type: FilamentType
    ) -> None:
        await _catalogue_line(client, test_model, test_filament_type)
        response = await client.delete(f"{API}/filament-types/{test_filament_type.id}")
        assert response.status_code == 409

    async def test_production_defaults_list_the_line_apart(
        self, client: AsyncClient, test_model: Model, test_filament_type: FilamentType,
        test_spool: Spool,
    ) -> None:  # fmt: skip
        await _catalogue_line(client, test_model, test_filament_type, "500")
        await client.post(
            f"{API}/models/{test_model.id}/materials",
            json={"weight_grams": "100", "spool_id": str(test_spool.id)},
        )
        _reload_lines(test_model)
        defaults = (await client.get(f"{API}/models/{test_model.id}/production-defaults")).json()
        assert len(defaults["bom_materials"]) == 1
        (line,) = defaults["catalogue_lines"]
        assert line["filament_type_id"] == str(test_filament_type.id)
        assert Decimal(line["weight_grams"]) == Decimal("500")


# ============================================
# Every cost read uses the catalogue
# ============================================


@pytest_asyncio.fixture
async def channel(db_session: AsyncSession, books_in_cad: Tenant) -> SalesChannel:
    row = SalesChannel(
        id=uuid4(), tenant_id=books_in_cad.id, name="Catalogue Marketplace",
        platform_type="etsy", monthly_cost=Decimal("0"), tax_remitter="marketplace",
        expected_discount_pct=Decimal("0"), expected_refund_pct=Decimal("0"),
        currency_code="CAD", offsite_ads_opt_in=False, is_active=True,
    )  # fmt: skip
    db_session.add(row)
    await db_session.commit()
    db_session.add(
        FeeRule(
            id=uuid4(),
            tenant_id=books_in_cad.id,
            sales_channel_id=row.id,
            name="transaction",
            basis="item_subtotal",
            rate_pct=Decimal("6.5"),
            fixed_amount=Decimal("0"),
            sort_order=10,
            applies_from=date(2020, 1, 1),
        )  # fmt: skip
    )
    await db_session.commit()
    return row


@pytest_asyncio.fixture
async def listed_product(
    db_session: AsyncSession, test_product: Product, test_model: Model, channel: SalesChannel
) -> Product:
    test_product.product_models.append(ProductModel(id=uuid4(), model_id=test_model.id, quantity=1))
    db_session.add(
        ProductPricing(
            id=uuid4(),
            product_id=test_product.id,
            sales_channel_id=channel.id,
            list_price=Decimal("100.00"),
        )  # fmt: skip
    )
    await db_session.commit()
    return test_product


def _material(breakdown: dict) -> dict:
    found = [line for line in breakdown["lines"] if line["key"] == "material"]
    assert found, breakdown["incomplete_reasons"]
    return found[0]


class TestCostReads:
    async def test_model_cost_is_labelled_catalogue(
        self, client: AsyncClient, books_in_cad: Tenant, test_model: Model,
        test_filament_type: FilamentType,
    ) -> None:  # fmt: skip
        await _priced_type(client, test_filament_type)
        await _catalogue_line(client, test_model, test_filament_type, "1000")
        cost = (await client.get(f"{API}/models/{test_model.id}/cost")).json()
        material = _material(cost)
        assert Decimal(material["amount"]) == Decimal("20.00")
        assert material["basis"] == "catalogue"
        (source,) = cost["catalogue_sources"]
        assert source["source_name"] == "Bambu Lab CA store"
        assert source["observed_at"] == OBSERVED
        assert source["provenance"] == "observed"

    async def test_a_new_price_reaches_the_next_read(
        self, client: AsyncClient, books_in_cad: Tenant, test_model: Model,
        test_filament_type: FilamentType,
    ) -> None:  # fmt: skip
        await _priced_type(client, test_filament_type)
        await _catalogue_line(client, test_model, test_filament_type, "1000")
        await _priced_type(client, test_filament_type, amount="30.00", observed_at="2026-11-15")
        cost = (await client.get(f"{API}/models/{test_model.id}/cost")).json()
        assert Decimal(_material(cost)["amount"]) == Decimal("30.00")

    async def test_converted_from_the_store_currency(
        self, client: AsyncClient, db_session: AsyncSession, test_tenant: Tenant,
        test_model: Model, test_filament_type: FilamentType,
    ) -> None:  # fmt: skip
        # Books in GBP, store price in CAD, a rate recorded for today.
        await set_manual_rate(
            db_session, base="CAD", quote="GBP", rate=Decimal("0.5"), rate_date=clock.today()
        )
        await db_session.commit()
        await _priced_type(client, test_filament_type)
        await _catalogue_line(client, test_model, test_filament_type, "1000")
        cost = (await client.get(f"{API}/models/{test_model.id}/cost")).json()
        assert Decimal(_material(cost)["amount"]) == Decimal("10.00")
        assert Decimal(cost["catalogue_sources"][0]["fx_rate"]) == Decimal("0.5")

    async def test_a_spool_wins_over_the_catalogue(
        self, client: AsyncClient, books_in_cad: Tenant, test_model: Model,
        test_filament_type: FilamentType, test_spool: Spool,
    ) -> None:  # fmt: skip
        await _priced_type(client, test_filament_type, amount="999.00")
        response = await client.post(
            f"{API}/models/{test_model.id}/materials",
            json={
                "weight_grams": "100",
                "spool_id": str(test_spool.id),
                "filament_type_id": str(test_filament_type.id),
            },
        )
        assert response.json()["basis"] == "spool"
        _reload_lines(test_model)
        cost = (await client.get(f"{API}/models/{test_model.id}/cost")).json()
        assert cost["catalogue_sources"] == []

    async def test_product_cost_margin_and_solve_use_it(
        self, client: AsyncClient, test_model: Model, test_filament_type: FilamentType,
        listed_product: Product, channel: SalesChannel,
    ) -> None:  # fmt: skip
        base = f"{API}/products/{listed_product.id}/pricing/{channel.id}"
        before_margin = (await client.get(f"{base}/margin")).json()
        before_solve = await client.post(f"{base}/solve", json={"target_margin_pct": "30"})

        await _priced_type(client, test_filament_type)
        await _catalogue_line(client, test_model, test_filament_type, "1000")

        cost = (await client.get(f"{API}/products/{listed_product.id}/cost")).json()
        assert Decimal(_material(cost)["amount"]) == Decimal("20.00")
        assert cost["catalogue_sources"][0]["label"].endswith("Red")

        after_margin = (await client.get(f"{base}/margin")).json()
        assert Decimal(after_margin["make_cost"]) - Decimal(before_margin["make_cost"]) == (
            Decimal("20.00")
        )
        after_solve = await client.post(f"{base}/solve", json={"target_margin_pct": "30"})
        assert after_solve.status_code == 200, after_solve.text
        assert before_solve.status_code == 200, before_solve.text
        assert Decimal(after_solve.json()["required_price_raw"]) > Decimal(
            before_solve.json()["required_price_raw"]
        )
        assert Decimal(after_solve.json()["make_cost"]) - Decimal(
            before_solve.json()["make_cost"]
        ) == Decimal("20.00")
