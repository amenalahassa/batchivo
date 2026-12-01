"""Costing and pricing tools against a mocked API (spec 017)."""

import json

import pytest

from tests.mcp_server.conftest import result_error, result_json

pytestmark = pytest.mark.asyncio

MODEL = "55555555-5555-4555-8555-555555555555"
LINE = "66666666-6666-4666-8666-666666666666"
TYPE = "44444444-4444-4444-8444-444444444444"
PRODUCT = "77777777-7777-4777-8777-777777777777"
CHANNEL = "88888888-8888-4888-8888-888888888888"


def _body(route):
    return json.loads(route.calls.last.request.content)


async def test_add_model_material_by_filament_type(mock_api, mcp_client):
    route = mock_api.post(f"/models/{MODEL}/materials").respond(
        201, json={"id": LINE, "basis": "catalogue"}
    )
    async with mcp_client(["write"]) as client:
        result = await client.call_tool(
            "add_model_material",
            {"model_id": MODEL, "weight_grams": "3514.6", "filament_type_id": TYPE},
        )
    assert result_json(result)["basis"] == "catalogue"
    assert _body(route) == {"weight_grams": "3514.6", "filament_type_id": TYPE}


async def test_remove_model_material_deletes(mock_api, mcp_client):
    route = mock_api.delete(f"/models/{MODEL}/materials/{LINE}").respond(204)
    async with mcp_client(["write"]) as client:
        result = await client.call_tool(
            "remove_model_material", {"model_id": MODEL, "material_id": LINE}
        )
    assert not result.is_error
    assert route.called


async def test_cost_profile_read_and_write(mock_api, mcp_client):
    mock_api.get(f"/models/{MODEL}/cost-profile").respond(200, json={"prints_per_plate": 1})
    route = mock_api.put(f"/models/{MODEL}/cost-profile").respond(
        200, json={"print_time_minutes": 5658}
    )
    async with mcp_client(["read", "write"]) as client:
        read = await client.call_tool("get_model_cost_profile", {"model_id": MODEL})
        written = await client.call_tool(
            "set_model_cost_profile",
            {"model_id": MODEL, "fields": {"print_time_minutes": 5658, "prints_per_plate": 1}},
        )
    assert result_json(read)["prints_per_plate"] == 1
    assert result_json(written)["print_time_minutes"] == 5658
    assert _body(route) == {"print_time_minutes": 5658, "prints_per_plate": 1}


async def test_costs_are_read(mock_api, mcp_client):
    mock_api.get(f"/models/{MODEL}/cost").respond(200, json={"total_make_cost": "10.00"})
    mock_api.get(f"/products/{PRODUCT}/cost").respond(200, json={"total_make_cost": "12.00"})
    route = mock_api.get("/products").respond(200, json={"total": 0, "products": []})
    async with mcp_client(["read"]) as client:
        model = await client.call_tool("get_model_cost", {"model_id": MODEL})
        product = await client.call_tool("get_product_cost", {"product_id": PRODUCT})
        listed = await client.call_tool("list_products", {"search": "PROD-002"})
    assert result_json(model)["total_make_cost"] == "10.00"
    assert result_json(product)["total_make_cost"] == "12.00"
    assert result_json(listed)["total"] == 0
    assert route.calls.last.request.url.params["search"] == "PROD-002"


async def test_add_product_pricing(mock_api, mcp_client):
    route = mock_api.post(f"/products/{PRODUCT}/pricing").respond(201, json={"id": "x"})
    async with mcp_client(["write"]) as client:
        result = await client.call_tool(
            "add_product_pricing",
            {
                "product_id": PRODUCT,
                "sales_channel_id": CHANNEL,
                "list_price": "129.00",
                "extra_fields": {"min_quantity": 1},
            },
        )
    assert result_json(result)["id"] == "x"
    assert _body(route) == {"sales_channel_id": CHANNEL, "list_price": "129.00", "min_quantity": 1}


async def test_solve_and_margin(mock_api, mcp_client):
    solve = mock_api.post(f"/products/{PRODUCT}/pricing/{CHANNEL}/solve").respond(
        200, json={"price": "129.00"}
    )
    margin = mock_api.get(f"/products/{PRODUCT}/pricing/{CHANNEL}/margin").respond(
        200, json={"margin_pct": "30.0"}
    )
    async with mcp_client(["read"]) as client:
        solved = await client.call_tool(
            "solve_product_price",
            {"product_id": PRODUCT, "channel_id": CHANNEL, "target_margin_pct": "30"},
        )
        read = await client.call_tool(
            "get_product_margin", {"product_id": PRODUCT, "channel_id": CHANNEL}
        )
    assert result_json(solved)["price"] == "129.00"
    assert _body(solve) == {"target_margin_pct": "30", "quantity": 1}
    assert result_json(read)["margin_pct"] == "30.0"
    assert margin.calls.last.request.url.params["quantity"] == "1"


async def test_solve_unreachable_margin_is_readable(mock_api, mcp_client):
    mock_api.post(f"/products/{PRODUCT}/pricing/{CHANNEL}/solve").respond(
        422, json={"detail": "no price reaches 99% after fees"}
    )
    async with mcp_client(["read"]) as client:
        result = await client.call_tool(
            "solve_product_price",
            {"product_id": PRODUCT, "channel_id": CHANNEL, "target_margin_pct": "99"},
        )
    assert "no price reaches" in result_error(result)


async def test_sales_channels_and_fee_rules(mock_api, mcp_client):
    mock_api.get("/sales-channels").respond(200, json={"total": 0, "channels": []})
    created = mock_api.post("/sales-channels").respond(201, json={"id": CHANNEL})
    mock_api.get(f"/sales-channels/{CHANNEL}/fee-rules").respond(200, json={"rules": []})
    rule = mock_api.post(f"/sales-channels/{CHANNEL}/fee-rules").respond(201, json={"id": "r"})
    async with mcp_client(["read", "write"]) as client:
        listed = await client.call_tool("list_sales_channels", {})
        channel = await client.call_tool(
            "create_sales_channel",
            {
                "name": "Etsy",
                "platform_type": "etsy",
                "currency_code": "CAD",
                "fields": {"monthly_cost": "0"},
            },
        )
        rules = await client.call_tool("list_fee_rules", {"channel_id": CHANNEL})
        fee = await client.call_tool(
            "create_fee_rule",
            {
                "channel_id": CHANNEL,
                "name": "Transaction fee",
                "basis": "item_plus_shipping",
                "applies_from": "2026-01-01",
                "rate_pct": "6.5",
            },
        )
    assert result_json(listed)["total"] == 0
    assert result_json(channel)["id"] == CHANNEL
    assert _body(created) == {
        "name": "Etsy",
        "platform_type": "etsy",
        "currency_code": "CAD",
        "monthly_cost": "0",
    }
    assert result_json(rules)["rules"] == []
    assert result_json(fee)["id"] == "r"
    assert _body(rule) == {
        "name": "Transaction fee",
        "basis": "item_plus_shipping",
        "applies_from": "2026-01-01",
        "rate_pct": "6.5",
    }


async def test_tenant_settings(mock_api, mcp_client):
    mock_api.get("/settings/tenant").respond(200, json={"currency_code": "GBP"})
    route = mock_api.put("/settings/tenant").respond(200, json={"currency_code": "CAD"})
    async with mcp_client(["read", "write"]) as client:
        read = await client.call_tool("get_tenant_settings", {})
        written = await client.call_tool(
            "update_tenant_settings", {"currency_code": "CAD", "currency_symbol": "CA$"}
        )
    assert result_json(read)["currency_code"] == "GBP"
    assert result_json(written)["currency_code"] == "CAD"
    assert _body(route) == {"currency_code": "CAD", "currency_symbol": "CA$"}


async def test_admin_refusal_reaches_the_agent(mock_api, mcp_client):
    mock_api.put("/settings/tenant").respond(403, json={"detail": "Admin role required"})
    async with mcp_client(["write"]) as client:
        result = await client.call_tool("update_tenant_settings", {"currency_code": "CAD"})
    assert "Admin role required" in result_error(result)


# ============================================
# Plates per run and recurring costs (spec 018)
# ============================================

COST = "99999999-9999-4999-8999-999999999999"


async def test_set_plates_per_run_passes_through(mock_api, mcp_client):
    route = mock_api.put(f"/models/{MODEL}/cost-profile").respond(200, json={"plates_per_run": 28})
    async with mcp_client(["write"]) as client:
        result = await client.call_tool(
            "set_model_cost_profile",
            {"model_id": MODEL, "fields": {"plates_per_run": 28, "labor_hours_per_plate": "0.05"}},
        )
    assert result_json(result)["plates_per_run"] == 28
    assert _body(route) == {"plates_per_run": 28, "labor_hours_per_plate": "0.05"}


async def test_list_recurring_costs(mock_api, mcp_client):
    route = mock_api.get("/recurring-costs").respond(
        200, json={"costs": [], "overhead": {"monthly_total": "0"}}
    )
    async with mcp_client(["read"]) as client:
        result = await client.call_tool(
            "list_recurring_costs", {"include_history": True, "as_of": "2026-12-01"}
        )
    assert result_json(result)["overhead"]["monthly_total"] == "0"
    params = route.calls.last.request.url.params
    assert params["include_history"] == "true"
    assert params["as_of"] == "2026-12-01"


async def test_add_recurring_cost_sends_decimal_strings(mock_api, mcp_client):
    route = mock_api.post("/recurring-costs").respond(201, json={"id": COST})
    async with mcp_client(["write"]) as client:
        result = await client.call_tool(
            "add_recurring_cost",
            {
                "name": "Tooling subscription",
                "amount": "20.00",
                "currency_code": "USD",
                "period": "monthly",
                "effective_from": "2026-12-01",
            },
        )
    assert result_json(result)["id"] == COST
    assert _body(route) == {
        "name": "Tooling subscription",
        "amount": "20.00",
        "currency_code": "USD",
        "period": "monthly",
        "effective_from": "2026-12-01",
        "provenance": "observed",
    }


async def test_supersede_and_end_recurring_cost(mock_api, mcp_client):
    superseded = mock_api.post(f"/recurring-costs/{COST}/supersede").respond(
        201, json={"id": "new"}
    )
    ended = mock_api.post(f"/recurring-costs/{COST}/end").respond(200, json={"id": COST})
    async with mcp_client(["write"]) as client:
        await client.call_tool(
            "supersede_recurring_cost",
            {"cost_id": COST, "effective_from": "2027-01-01", "amount": "25.00"},
        )
        await client.call_tool(
            "end_recurring_cost", {"cost_id": COST, "effective_to": "2027-06-30"}
        )
    assert _body(superseded) == {"effective_from": "2027-01-01", "amount": "25.00"}
    assert _body(ended) == {"effective_to": "2027-06-30"}


async def test_recurring_cost_admin_refusal_reaches_the_agent(mock_api, mcp_client):
    mock_api.post("/recurring-costs").respond(403, json={"detail": "Admin role required"})
    async with mcp_client(["write"]) as client:
        result = await client.call_tool(
            "add_recurring_cost",
            {
                "name": "x",
                "amount": "1",
                "currency_code": "CAD",
                "period": "yearly",
                "effective_from": "2026-12-01",
            },
        )
    assert "Admin role required" in result_error(result)


async def test_set_cost_profile_passes_sources_through(mock_api, mcp_client):
    route = mock_api.put(f"/models/{MODEL}/cost-profile").respond(200, json={})
    fields = {"labor_hours_per_plate": "0.083", "sources": {"labor_hours_per_plate": "assumed"}}
    async with mcp_client(["write"]) as client:
        await client.call_tool("set_model_cost_profile", {"model_id": MODEL, "fields": fields})
    assert _body(route) == fields
