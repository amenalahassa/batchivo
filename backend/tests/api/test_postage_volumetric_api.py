"""The margin and the solver price postage on the billable weight (spec 019).

Recording a product's weight and box through ``PUT /products/{id}`` -- what
the ``set_product_shipping`` MCP tool wraps -- is enough for the margin and the
solver to include the postage, priced at the greater of actual and volumetric
weight, and for the "no recorded weight" reason to go away.
"""

from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.product import Product
from app.models.product_pricing import ProductPricing
from app.models.sales_channel import SalesChannel
from app.models.shipping_profile import ShippingProfile
from app.models.tenant import Tenant
from app.services.postage import NO_PARCEL_DIMENSIONS
from tests.utils.packaging import make_box

pytestmark = pytest.mark.asyncio


@pytest_asyncio.fixture
async def channel(db_session: AsyncSession, test_tenant: Tenant) -> SalesChannel:
    test_tenant.currency_code = "CAD"
    db_session.add(test_tenant)
    row = SalesChannel(
        id=uuid4(),
        tenant_id=test_tenant.id,
        name="Etsy CA",
        platform_type="etsy",
        monthly_cost=Decimal("0"),
        tax_remitter="marketplace",
        expected_discount_pct=Decimal("0"),
        expected_refund_pct=Decimal("0"),
        currency_code="CAD",
        offsite_ads_opt_in=False,
        is_active=True,
    )
    db_session.add(row)
    await db_session.commit()
    return row


@pytest_asyncio.fixture
async def priced(db_session, test_product: Product, channel: SalesChannel) -> ProductPricing:
    pricing = ProductPricing(
        id=uuid4(),
        product_id=test_product.id,
        sales_channel_id=channel.id,
        list_price=Decimal("129.00"),
        is_active=True,
    )
    db_session.add(pricing)
    await db_session.commit()
    return pricing


@pytest_asyncio.fixture
async def parcel_profiles(db_session: AsyncSession, test_tenant: Tenant) -> None:
    """Two brackets of a service billing volume at 5000 cm³/kg."""
    for low, high, cost in (("0", "5000", "30.00"), ("5000", "10000", "50.00")):
        db_session.add(
            ShippingProfile(
                tenant_id=test_tenant.id,
                name="Expedited Parcel",
                destination_zone="domestic",
                weight_bracket_min_grams=Decimal(low),
                weight_bracket_max_grams=Decimal(high),
                postage_cost=Decimal(cost),
                effective_from=date(2020, 1, 1),
                volumetric_divisor=Decimal("5000"),
            )
        )
    await db_session.commit()


def _margin(product: Product, channel: SalesChannel) -> str:
    return f"/api/v1/products/{product.id}/pricing/{channel.id}/margin"


def _solve(product: Product, channel: SalesChannel) -> str:
    return f"/api/v1/products/{product.id}/pricing/{channel.id}/solve"


async def _ship_in_rack_box(client: AsyncClient, db_session, tenant, product) -> None:
    # 374 × 294 × 374 inside, 3 mm wall → 380 × 300 × 380 outside: 8664 g at 5000.
    box = await make_box(db_session, tenant, "Rack box", (374, 294, 374), weight=450, wall=3)
    response = await client.put(
        f"/api/v1/products/{product.id}",
        json={
            "weight_grams": 3500,
            "packaging_consumable_id": str(box.id),
            "packaging_quantity": 1,
        },
    )
    assert response.status_code == 200, response.text


class TestTheMarginUsesTheBillableWeight:
    async def test_no_weight_is_an_incomplete_reason(
        self, client, test_product, channel, priced, parcel_profiles
    ):
        body = (await client.get(_margin(test_product, channel))).json()
        assert any("no recorded weight" in r for r in body["incomplete_reasons"])
        assert body["postage_weight"] is None

    async def test_weight_and_box_price_the_parcel_on_its_volume(
        self, client, db_session, test_tenant, test_product, channel, priced, parcel_profiles
    ):
        await _ship_in_rack_box(client, db_session, test_tenant, test_product)
        body = (await client.get(_margin(test_product, channel))).json()

        assert not any("weight" in r for r in body["incomplete_reasons"])
        assert Decimal(body["postage_paid"]) == Decimal("50.00")
        weight = body["postage_weight"]
        assert Decimal(weight["actual_grams"]) == Decimal("3950")  # 3500 + 450 box
        assert Decimal(weight["volumetric_grams"]) == Decimal("8664")
        assert Decimal(weight["billable_grams"]) == Decimal("8664")
        (parcel,) = weight["parcels"]
        assert parcel["volumetric_applies"] is True
        assert Decimal(parcel["volumetric_divisor"]) == Decimal("5000")
        assert Decimal(parcel["outer_length_mm"]) == Decimal("380")

    async def test_a_box_without_dimensions_stays_weight_only_with_a_note(
        self, client, db_session, test_tenant, test_product, channel, priced, parcel_profiles
    ):
        box = await make_box(db_session, test_tenant, "Unmeasured box", None, weight=450)
        await client.put(
            f"/api/v1/products/{test_product.id}",
            json={"weight_grams": 3500, "packaging_consumable_id": str(box.id)},
        )
        body = (await client.get(_margin(test_product, channel))).json()
        assert Decimal(body["postage_paid"]) == Decimal("30.00")
        assert NO_PARCEL_DIMENSIONS in body["postage_notes"]
        assert body["postage_weight"]["volumetric_grams"] is None

    async def test_the_solver_carries_the_same_postage_and_weights(
        self, client, db_session, test_tenant, test_product, channel, priced, parcel_profiles
    ):
        await _ship_in_rack_box(client, db_session, test_tenant, test_product)
        margin = (await client.get(_margin(test_product, channel))).json()
        response = await client.post(
            _solve(test_product, channel), json={"target_margin_pct": "20"}
        )
        assert response.status_code == 200, response.text
        solved = response.json()
        assert Decimal(solved["postage_paid"]) == Decimal(margin["postage_paid"])
        assert solved["postage_weight"] == margin["postage_weight"]
        assert not any("weight" in r for r in solved["incomplete_reasons"])


class TestSettingShippingData:
    """``PUT /products/{id}`` for the fields ``set_product_shipping`` sends."""

    async def test_success(self, client, db_session, test_tenant, test_product):
        box = await make_box(db_session, test_tenant, "Box", (100, 100, 100), weight=50)
        response = await client.put(
            f"/api/v1/products/{test_product.id}",
            json={
                "weight_grams": 3500,
                "packaging_consumable_id": str(box.id),
                "packaging_quantity": 1,
                "free_shipping": True,
            },
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["weight_grams"] == 3500
        assert body["packaging_consumable_id"] == str(box.id)
        assert body["free_shipping"] is True

    async def test_a_service_no_profile_prices_is_422(self, client, test_product):
        response = await client.put(
            f"/api/v1/products/{test_product.id}",
            json={"postage_service": "canada_post:expedited_parcel"},
        )
        assert response.status_code == 422

    async def test_unauthenticated_is_401(self, unauthenticated_client, test_product):
        response = await unauthenticated_client.put(
            f"/api/v1/products/{test_product.id}", json={"weight_grams": 3500}
        )
        assert response.status_code == 401

    async def test_negative_weight_is_422(self, client, test_product):
        response = await client.put(
            f"/api/v1/products/{test_product.id}", json={"weight_grams": -1}
        )
        assert response.status_code == 422

    async def test_zero_packaging_quantity_is_422(self, client, test_product):
        response = await client.put(
            f"/api/v1/products/{test_product.id}", json={"packaging_quantity": 0}
        )
        assert response.status_code == 422

    async def test_unknown_product_is_404(self, client):
        response = await client.put(f"/api/v1/products/{uuid4()}", json={"weight_grams": 1})
        assert response.status_code == 404
