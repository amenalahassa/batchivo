"""Shipping tools against a mocked API (spec 019)."""

import json

import pytest

from tests.mcp_server.conftest import result_error, result_json

pytestmark = pytest.mark.asyncio

PRODUCT = "77777777-7777-4777-8777-777777777777"
BOX = "99999999-9999-4999-8999-999999999999"


def _body(route):
    return json.loads(route.calls.last.request.content)


async def test_set_product_shipping_sends_only_the_fields_given(mock_api, mcp_client):
    route = mock_api.put(f"/products/{PRODUCT}").respond(200, json={"weight_grams": 3500})
    async with mcp_client(["write"]) as client:
        result = await client.call_tool(
            "set_product_shipping",
            {
                "product_id": PRODUCT,
                "weight_grams": 3500,
                "packaging_consumable_id": BOX,
                "packaging_quantity": 1,
                "postage_service": "canada_post:expedited_parcel",
                "free_shipping": True,
            },
        )
    assert result_json(result)["weight_grams"] == 3500
    assert _body(route) == {
        "weight_grams": 3500,
        "packaging_consumable_id": BOX,
        "packaging_quantity": 1,
        "postage_service": "canada_post:expedited_parcel",
        "free_shipping": True,
    }


async def test_set_product_shipping_weight_alone(mock_api, mcp_client):
    route = mock_api.put(f"/products/{PRODUCT}").respond(200, json={})
    async with mcp_client(["write"]) as client:
        await client.call_tool("set_product_shipping", {"product_id": PRODUCT, "weight_grams": 0})
    assert _body(route) == {"weight_grams": 0}


async def test_set_product_shipping_can_clear_the_service(mock_api, mcp_client):
    route = mock_api.put(f"/products/{PRODUCT}").respond(200, json={})
    async with mcp_client(["write"]) as client:
        await client.call_tool(
            "set_product_shipping", {"product_id": PRODUCT, "clear_postage_service": True}
        )
    assert _body(route) == {"postage_service": None}


async def test_set_product_shipping_surfaces_api_errors(mock_api, mcp_client):
    mock_api.put(f"/products/{PRODUCT}").respond(404, json={"detail": "Product not found"})
    async with mcp_client(["write"]) as client:
        result = await client.call_tool(
            "set_product_shipping", {"product_id": PRODUCT, "weight_grams": 10}
        )
    assert "404" in result_error(result)


async def test_list_packaging_defaults_to_packaging_kinds(mock_api, mcp_client):
    route = mock_api.get("/consumables/types").respond(200, json={"total": 0, "consumables": []})
    async with mcp_client(["read"]) as client:
        result = await client.call_tool("list_packaging", {"search": "Box"})
    assert result_json(result)["total"] == 0
    params = route.calls.last.request.url.params
    assert params["packaging_kind"] == "box,mailer,void_fill,wrap"
    assert params["search"] == "Box"


async def test_create_packaging_posts_a_box(mock_api, mcp_client):
    route = mock_api.post("/consumables/types").respond(201, json={"id": BOX})
    async with mcp_client(["write"]) as client:
        result = await client.call_tool(
            "create_packaging",
            {
                "sku": "BOX-38",
                "name": "Box 38 x 30 x 38",
                "packaging_kind": "box",
                "inner_length_mm": "374",
                "inner_width_mm": "294",
                "inner_height_mm": "374",
                "empty_weight_grams": "450",
                "wall_mm": "3",
                "provenance": "measured",
            },
        )
    assert result_json(result)["id"] == BOX
    assert _body(route) == {
        "sku": "BOX-38",
        "name": "Box 38 x 30 x 38",
        "category": "packaging",
        "packaging_kind": "box",
        "inner_length_mm": "374",
        "inner_width_mm": "294",
        "inner_height_mm": "374",
        "empty_weight_grams": "450",
        "wall_mm": "3",
        "packaging_provenance": {"source": "measured"},
    }


async def test_create_packaging_validation_error_is_readable(mock_api, mcp_client):
    mock_api.post("/consumables/types").respond(422, json={"detail": "inner_length_mm"})
    async with mcp_client(["write"]) as client:
        result = await client.call_tool(
            "create_packaging",
            {
                "sku": "X",
                "name": "X",
                "packaging_kind": "crate",
                "inner_length_mm": "1",
                "inner_width_mm": "1",
                "inner_height_mm": "1",
                "empty_weight_grams": "1",
            },
        )
    assert "422" in result_error(result)


async def test_postage_carriers_and_updates_are_read(mock_api, mcp_client):
    mock_api.get("/postage/carriers").respond(200, json={"carriers": []})
    mock_api.get("/postage/tariff-updates").respond(200, json={"updates": []})
    async with mcp_client(["read"]) as client:
        carriers = await client.call_tool("list_postage_carriers", {})
        updates = await client.call_tool("list_postage_tariff_updates", {})
    assert result_json(carriers) == {"carriers": []}
    assert result_json(updates) == {"updates": []}


async def test_apply_postage_carrier(mock_api, mcp_client):
    route = mock_api.post("/postage/carriers/apply").respond(
        200, json={"added": 3, "superseded": 3, "skipped": []}
    )
    async with mcp_client(["write"]) as client:
        result = await client.call_tool(
            "apply_postage_carrier",
            {"carrier": "canada_post", "services": ["expedited_parcel"]},
        )
    assert result_json(result)["superseded"] == 3
    assert _body(route) == {"carrier": "canada_post", "services": ["expedited_parcel"]}


async def test_write_tools_are_hidden_from_a_read_token(mcp_client):
    async with mcp_client(["read"]) as client:
        names = {tool.name for tool in (await client.list_tools()).tools}
    assert {"list_packaging", "list_postage_carriers"} <= names
    assert (
        not {
            "set_product_shipping",
            "create_packaging",
            "apply_postage_carrier",
            "set_postage_settings",
        }
        & names
    )


async def test_set_postage_settings_sends_only_the_fields_given(mock_api, mcp_client):
    route = mock_api.put("/settings/postage").respond(200, json={"quote_zone": "A3"})
    async with mcp_client(["write"]) as client:
        result = await client.call_tool("set_postage_settings", {"quote_zone": "A3"})
    assert result_json(result)["quote_zone"] == "A3"
    assert _body(route) == {"quote_zone": "A3"}


async def test_set_postage_settings_can_clear(mock_api, mcp_client):
    route = mock_api.put("/settings/postage").respond(200, json={})
    async with mcp_client(["write"]) as client:
        await client.call_tool(
            "set_postage_settings", {"clear_quote_zone": True, "clear_default_service": True}
        )
    assert _body(route) == {"quote_zone": None, "default_service": None}


async def test_set_postage_settings_surfaces_api_errors(mock_api, mcp_client):
    mock_api.put("/settings/postage").respond(422, json={"detail": "No postage profile"})
    async with mcp_client(["write"]) as client:
        result = await client.call_tool("set_postage_settings", {"quote_zone": "Z9"})
    assert "422" in result_error(result)
