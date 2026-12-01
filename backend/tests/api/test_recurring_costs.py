"""`/recurring-costs` — subscriptions absorbed into overhead (spec 018).

Read for every role, write for admin. A change of price is a new version from a
date, and the version it replaces stays readable (Constitution VI). The monthly
sum, in the books currency at the costing date's rate, joins the overhead pool
absorbed per machine-hour as its own line.
"""

from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.fx_rate import FxRate
from app.models.model import Model
from app.models.recurring_cost import RecurringCost
from app.models.tenant import Tenant
from app.models.user import UserRole

pytestmark = pytest.mark.asyncio

ENDPOINT = "/api/v1/recurring-costs"
POLICY = "/api/v1/settings/pricing-policy"
PAST = date(2026, 1, 1)


def _body(**overrides):
    body = {
        "name": "Tooling subscription",
        "amount": "120.00",
        "currency_code": "GBP",
        "period": "monthly",
        "provenance": "observed",
        "effective_from": PAST.isoformat(),
    }
    body.update(overrides)
    return body


async def _versions(db_session: AsyncSession, tenant: Tenant) -> int:
    return int(
        (
            await db_session.execute(
                select(func.count())
                .select_from(RecurringCost)
                .where(RecurringCost.tenant_id == tenant.id)
            )
        ).scalar_one()
    )


async def _absorb_per_machine_hour(client: AsyncClient) -> None:
    response = await client.put(
        POLICY,
        json={
            "overhead_method": "per_machine_hour",
            "overhead_monthly_pool": "40",
            "expected_monthly_machine_hours": "80",
            "effective_from": PAST.isoformat(),
        },
    )
    assert response.status_code == 200, response.text


def _line(body, key):
    return next((line for line in body["lines"] if line["key"] == key), None)


# ============================================================================
# Recording
# ============================================================================


class TestRecording:
    async def test_admin_records_a_cost(self, client: AsyncClient) -> None:
        response = await client.post(ENDPOINT, json=_body(period="yearly", amount="240"))

        assert response.status_code == 201, response.text
        body = response.json()
        assert body["series_id"] == body["id"]
        assert body["is_current"] is True
        # Decimal strings on the wire, and the monthly figure derived on read.
        assert isinstance(body["amount"], str)
        assert Decimal(body["monthly_amount"]) == Decimal("20")

    async def test_currency_is_normalised(self, client: AsyncClient) -> None:
        response = await client.post(ENDPOINT, json=_body(currency_code="usd"))
        assert response.json()["currency_code"] == "USD"

    @pytest.mark.parametrize(
        "change",
        [
            {"amount": "0"},
            {"amount": "-5"},
            {"period": "weekly"},
            {"provenance": "measured"},
            {"currency_code": "DOLLARS"},
            {"name": ""},
            {"surprise": "field"},
        ],
    )
    async def test_invalid_body_is_422(self, client: AsyncClient, change) -> None:
        response = await client.post(ENDPOINT, json=_body(**change))
        assert response.status_code == 422

    @pytest.mark.parametrize("role", [UserRole.MEMBER, UserRole.VIEWER])
    async def test_member_and_viewer_are_refused(
        self, as_role, role: UserRole, db_session: AsyncSession, test_tenant: Tenant
    ) -> None:
        async with as_role(role) as ac:
            response = await ac.post(ENDPOINT, json=_body())
        assert response.status_code == 403
        assert await _versions(db_session, test_tenant) == 0

    async def test_unauthenticated_is_refused(self, unauthenticated_client: AsyncClient) -> None:
        response = await unauthenticated_client.post(ENDPOINT, json=_body())
        assert response.status_code == 401


# ============================================================================
# Reading
# ============================================================================


class TestReading:
    async def test_list_reports_the_monthly_overhead(self, client: AsyncClient) -> None:
        await _absorb_per_machine_hour(client)
        await client.post(ENDPOINT, json=_body(amount="100"))
        await client.post(ENDPOINT, json=_body(name="Design suite", amount="240", period="yearly"))

        response = await client.get(ENDPOINT)

        assert response.status_code == 200
        body = response.json()
        assert len(body["costs"]) == 2
        overhead = body["overhead"]
        assert Decimal(overhead["monthly_total"]) == Decimal("120")
        assert Decimal(overhead["rate_per_machine_hour"]) == Decimal("1.5")
        assert overhead["absorbed"] is True
        assert overhead["books_currency"] == "GBP"

    async def test_not_absorbed_under_the_percentage_method(self, client: AsyncClient) -> None:
        await client.post(ENDPOINT, json=_body())
        overhead = (await client.get(ENDPOINT)).json()["overhead"]
        assert overhead["absorbed"] is False
        assert overhead["rate_per_machine_hour"] is None

    @pytest.mark.parametrize("role", [UserRole.MEMBER, UserRole.VIEWER])
    async def test_every_role_may_read(self, as_role, role: UserRole) -> None:
        async with as_role(role) as ac:
            assert (await ac.get(ENDPOINT)).status_code == 200

    async def test_unauthenticated_read_is_refused(
        self, unauthenticated_client: AsyncClient
    ) -> None:
        assert (await unauthenticated_client.get(ENDPOINT)).status_code == 401

    async def test_one_version(self, client: AsyncClient) -> None:
        created = (await client.post(ENDPOINT, json=_body())).json()
        response = await client.get(f"{ENDPOINT}/{created['id']}")
        assert response.status_code == 200
        assert response.json()["name"] == "Tooling subscription"

    async def test_unknown_version_is_404(self, client: AsyncClient) -> None:
        assert (await client.get(f"{ENDPOINT}/{uuid4()}")).status_code == 404

    async def test_another_tenants_cost_is_invisible(
        self, client: AsyncClient, db_session: AsyncSession
    ) -> None:
        other = Tenant(id=uuid4(), name="Other shop", slug=f"other-{uuid4().hex[:8]}")
        db_session.add(other)
        await db_session.flush()
        foreign = RecurringCost(
            tenant_id=other.id,
            series_id=uuid4(),
            name="Theirs",
            amount=Decimal("10"),
            currency_code="GBP",
            period="monthly",
            provenance="observed",
            effective_from=PAST,
        )
        foreign.series_id = foreign.id = uuid4()
        db_session.add(foreign)
        await db_session.commit()

        assert (await client.get(f"{ENDPOINT}/{foreign.id}")).status_code == 404
        assert (await client.get(ENDPOINT)).json()["costs"] == []


# ============================================================================
# Superseding and ending
# ============================================================================


class TestHistory:
    async def test_supersede_closes_the_old_version_and_opens_a_new_one(
        self, client: AsyncClient, db_session: AsyncSession, test_tenant: Tenant
    ) -> None:
        first = (await client.post(ENDPOINT, json=_body(amount="100"))).json()

        response = await client.post(
            f"{ENDPOINT}/{first['id']}/supersede",
            json={"effective_from": "2026-06-01", "amount": "130"},
        )

        assert response.status_code == 201, response.text
        second = response.json()
        assert second["series_id"] == first["id"]
        assert second["name"] == "Tooling subscription"  # carried forward
        assert Decimal(second["amount"]) == Decimal("130")
        old = (await client.get(f"{ENDPOINT}/{first['id']}")).json()
        assert old["effective_to"] == "2026-05-31"
        assert old["is_current"] is False
        assert Decimal(old["amount"]) == Decimal("100")  # never edited
        assert await _versions(db_session, test_tenant) == 2

        history = (await client.get(ENDPOINT, params={"include_history": True})).json()
        assert len(history["costs"]) == 2
        then = (await client.get(ENDPOINT, params={"as_of": "2026-03-01"})).json()
        assert Decimal(then["overhead"]["monthly_total"]) == Decimal("100")
        later = (await client.get(ENDPOINT, params={"as_of": "2026-07-01"})).json()
        assert Decimal(later["overhead"]["monthly_total"]) == Decimal("130")

    async def test_supersede_before_the_version_in_force_is_409(self, client: AsyncClient) -> None:
        first = (await client.post(ENDPOINT, json=_body())).json()
        response = await client.post(
            f"{ENDPOINT}/{first['id']}/supersede", json={"effective_from": "2025-01-01"}
        )
        assert response.status_code == 409

    async def test_superseding_a_closed_version_is_409(self, client: AsyncClient) -> None:
        first = (await client.post(ENDPOINT, json=_body())).json()
        await client.post(
            f"{ENDPOINT}/{first['id']}/supersede", json={"effective_from": "2026-06-01"}
        )
        response = await client.post(
            f"{ENDPOINT}/{first['id']}/supersede", json={"effective_from": "2026-07-01"}
        )
        assert response.status_code == 409

    async def test_supersede_unknown_is_404(self, client: AsyncClient) -> None:
        response = await client.post(
            f"{ENDPOINT}/{uuid4()}/supersede", json={"effective_from": "2026-06-01"}
        )
        assert response.status_code == 404

    async def test_supersede_validation_is_422(self, client: AsyncClient) -> None:
        first = (await client.post(ENDPOINT, json=_body())).json()
        response = await client.post(f"{ENDPOINT}/{first['id']}/supersede", json={"amount": "5"})
        assert response.status_code == 422

    async def test_supersede_needs_an_admin(self, as_role, client: AsyncClient) -> None:
        first = (await client.post(ENDPOINT, json=_body())).json()
        async with as_role(UserRole.MEMBER) as member:
            response = await member.post(
                f"{ENDPOINT}/{first['id']}/supersede", json={"effective_from": "2026-06-01"}
            )
        assert response.status_code == 403

    async def test_supersede_unauthenticated_is_401(
        self, unauthenticated_client: AsyncClient
    ) -> None:
        response = await unauthenticated_client.post(
            f"{ENDPOINT}/{uuid4()}/supersede", json={"effective_from": "2026-06-01"}
        )
        assert response.status_code == 401

    async def test_end_stops_the_cost(self, client: AsyncClient) -> None:
        first = (await client.post(ENDPOINT, json=_body())).json()

        response = await client.post(
            f"{ENDPOINT}/{first['id']}/end", json={"effective_to": "2026-03-31"}
        )

        assert response.status_code == 200, response.text
        assert response.json()["effective_to"] == "2026-03-31"
        assert (await client.get(ENDPOINT)).json()["costs"] == []
        during = (await client.get(ENDPOINT, params={"as_of": "2026-02-01"})).json()
        assert Decimal(during["overhead"]["monthly_total"]) == Decimal("120")

    async def test_end_before_start_is_409(self, client: AsyncClient) -> None:
        first = (await client.post(ENDPOINT, json=_body())).json()
        response = await client.post(
            f"{ENDPOINT}/{first['id']}/end", json={"effective_to": "2025-12-31"}
        )
        assert response.status_code == 409

    async def test_end_unknown_is_404(self, client: AsyncClient) -> None:
        response = await client.post(
            f"{ENDPOINT}/{uuid4()}/end", json={"effective_to": "2026-03-31"}
        )
        assert response.status_code == 404

    async def test_end_validation_is_422(self, client: AsyncClient) -> None:
        response = await client.post(f"{ENDPOINT}/{uuid4()}/end", json={})
        assert response.status_code == 422

    async def test_end_needs_an_admin(self, as_role, client: AsyncClient) -> None:
        first = (await client.post(ENDPOINT, json=_body())).json()
        async with as_role(UserRole.VIEWER) as viewer:
            response = await viewer.post(
                f"{ENDPOINT}/{first['id']}/end", json={"effective_to": "2026-03-31"}
            )
        assert response.status_code == 403

    async def test_end_unauthenticated_is_401(self, unauthenticated_client: AsyncClient) -> None:
        response = await unauthenticated_client.post(
            f"{ENDPOINT}/{uuid4()}/end", json={"effective_to": "2026-03-31"}
        )
        assert response.status_code == 401


# ============================================================================
# Currency and the cost of an item
# ============================================================================


class TestInThePrice:
    async def test_a_foreign_cost_converts_at_the_dated_rate(
        self, client: AsyncClient, db_session: AsyncSession
    ) -> None:
        db_session.add(
            FxRate(
                base_currency="USD",
                quote_currency="GBP",
                rate_date=date(2026, 3, 1),
                rate=Decimal("0.8"),
                source="manual",
                fetched_at=datetime(2026, 3, 1, tzinfo=timezone.utc),
            )
        )
        await db_session.commit()
        await client.post(ENDPOINT, json=_body(currency_code="USD", amount="100"))

        overhead = (await client.get(ENDPOINT, params={"as_of": "2026-03-01"})).json()["overhead"]

        assert Decimal(overhead["monthly_total"]) == Decimal("80")
        assert Decimal(overhead["items"][0]["fx_rate"]) == Decimal("0.8")

    async def test_no_rate_is_incomplete_never_parity(self, client: AsyncClient) -> None:
        await client.post(ENDPOINT, json=_body(currency_code="JPY", amount="3000"))

        overhead = (await client.get(ENDPOINT, params={"as_of": "2026-03-01"})).json()["overhead"]

        assert Decimal(overhead["monthly_total"]) == Decimal("0")
        assert overhead["items"][0]["monthly_books"] is None
        assert any("JPY" in reason for reason in overhead["incomplete_reasons"])

    async def test_the_item_cost_shows_the_subscriptions_line(
        self, client: AsyncClient, test_model: Model
    ) -> None:
        await _absorb_per_machine_hour(client)
        before = (await client.get(f"/api/v1/models/{test_model.id}/cost")).json()
        await client.post(ENDPOINT, json=_body(amount="80"))

        after = (await client.get(f"/api/v1/models/{test_model.id}/cost")).json()

        assert _line(before, "overhead_subscriptions") is None
        line = _line(after, "overhead_subscriptions")
        # 80 a month over 80 expected machine-hours, for a one-hour item.
        assert Decimal(line["amount"]) == Decimal("1.00")
        assert line["label"] == "Overhead: business subscriptions"
        assert _line(after, "overhead")["amount"] == _line(before, "overhead")["amount"]
        assert after["recurring_costs"][0]["name"] == "Tooling subscription"
        assert Decimal(after["recurring_costs"][0]["per_item"]) == Decimal("1.00")
        assert Decimal(after["total_make_cost"]) > Decimal(before["total_make_cost"])
