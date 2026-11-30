"""Filament catalogue tools against a mocked API (spec 017)."""

import json

import pytest

from tests.mcp_server.conftest import result_error, result_json

pytestmark = pytest.mark.asyncio

TYPE = "44444444-4444-4444-8444-444444444444"


def _body(route):
    return json.loads(route.calls.last.request.content)


async def test_list_filament_types_passes_filters(mock_api, mcp_client):
    route = mock_api.get("/filament-types").respond(200, json={"total": 0, "filament_types": []})
    async with mcp_client(["read"]) as client:
        result = await client.call_tool("list_filament_types", {"search": "Black"})
    assert result_json(result)["total"] == 0
    params = route.calls.last.request.url.params
    assert params["search"] == "Black"
    assert params["page_size"] == "100"


async def test_create_filament_types_posts_the_items(mock_api, mcp_client):
    route = mock_api.post("/filament-types/types-batch").respond(
        201, json={"items": [], "created": 1, "existing": 0}
    )
    items = [
        {
            "material_type_code": "PETG",
            "brand": "Bambu Lab",
            "color": "Black",
            "color_hex": "000000",
        }
    ]
    async with mcp_client(["write"]) as client:
        result = await client.call_tool("create_filament_types", {"items": items})
    assert result_json(result)["created"] == 1
    assert _body(route) == {"items": items}


async def test_set_catalogue_price_sends_decimal_strings(mock_api, mcp_client):
    route = mock_api.post(f"/filament-types/{TYPE}/catalogue-prices").respond(
        201, json={"id": "p", "amount": "17.99"}
    )
    async with mcp_client(["write"]) as client:
        result = await client.call_tool(
            "set_filament_catalogue_price",
            {
                "filament_type_id": TYPE,
                "amount": "17.99",
                "currency_code": "CAD",
                "net_weight_grams": "1000",
                "source_name": "Bambu Lab CA store",
                "source_url": "https://ca.store.bambulab.com/",
                "observed_at": "2026-11-30",
            },
        )
    assert result_json(result)["amount"] == "17.99"
    assert _body(route) == {
        "amount": "17.99",
        "currency_code": "CAD",
        "unit": "per_spool",
        "net_weight_grams": "1000",
        "variant": "refill",
        "source_name": "Bambu Lab CA store",
        "source_url": "https://ca.store.bambulab.com/",
        "observed_at": "2026-11-30",
        "provenance": "observed",
    }


async def test_set_catalogue_price_conflict_is_readable(mock_api, mcp_client):
    mock_api.post(f"/filament-types/{TYPE}/catalogue-prices").respond(
        409, json={"detail": "a price observed on 2026-01-01 would rewrite history"}
    )
    async with mcp_client(["write"]) as client:
        result = await client.call_tool(
            "set_filament_catalogue_price",
            {
                "filament_type_id": TYPE,
                "amount": "1",
                "currency_code": "CAD",
                "unit": "per_kg",
                "source_name": "x",
                "observed_at": "2026-01-01",
            },
        )
    assert "rewrite history" in result_error(result)


async def test_list_catalogue_prices_history_flag(mock_api, mcp_client):
    route = mock_api.get(f"/filament-types/{TYPE}/catalogue-prices").respond(
        200, json={"items": [], "total": 0}
    )
    async with mcp_client(["read"]) as client:
        result = await client.call_tool(
            "list_filament_catalogue_prices",
            {"filament_type_id": TYPE, "include_history": False, "variant": "refill"},
        )
    assert result_json(result)["total"] == 0
    params = route.calls.last.request.url.params
    assert params["include_history"] == "false"
    assert params["variant"] == "refill"
