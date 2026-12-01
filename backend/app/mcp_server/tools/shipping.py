"""Shipping tools: a product's parcel data, packaging boxes and carrier tariffs (spec 019).

Postage is priced from the packed parcel -- the product's weight, the box it
ships in (outer size and empty weight) and the carrier service -- so an agent
pricing a product for a marketplace needs to record all three. Each tool wraps
one API route; the postage itself is computed by the API's one engine
(``app.services.postage``) and read back through ``get_product_margin`` or
``solve_product_price``.

Weights and sizes travel as decimal strings, never floats (Constitution IV).
"""

from typing import Any, Optional

from app.mcp_server.client import BatchivoClient
from app.mcp_server.tools.base import ToolSpec, call_api, read_tool, with_extra, write_tool


def build_tools(client: BatchivoClient) -> list[ToolSpec]:
    """The shipping tool group."""

    async def set_product_shipping(
        product_id: str,
        weight_grams: Optional[int] = None,
        packaging_consumable_id: Optional[str] = None,
        packaging_quantity: Optional[int] = None,
        postage_service: Optional[str] = None,
        free_shipping: Optional[bool] = None,
        clear_postage_service: bool = False,
    ) -> Any:
        body = with_extra(
            {
                "weight_grams": weight_grams,
                "packaging_consumable_id": packaging_consumable_id,
                "packaging_quantity": packaging_quantity,
                "postage_service": postage_service,
                "free_shipping": free_shipping,
            },
            None,
        )
        if clear_postage_service:
            # Null returns the product to the shop's default service.
            body["postage_service"] = None
        return await call_api(client.put(f"/products/{product_id}", json=body))

    async def list_packaging(
        search: Optional[str] = None,
        packaging_kind: Optional[str] = None,
        page: int = 1,
        page_size: int = 50,
    ) -> Any:
        params = {
            "search": search,
            "packaging_kind": packaging_kind or "box,mailer,void_fill,wrap",
            "page": page,
            "page_size": page_size,
        }
        return await call_api(client.get("/consumables/types", params=params))

    async def create_packaging(
        sku: str,
        name: str,
        packaging_kind: str,
        inner_length_mm: str,
        inner_width_mm: str,
        inner_height_mm: str,
        empty_weight_grams: str,
        wall_mm: Optional[str] = None,
        current_cost_per_unit: Optional[str] = None,
        quantity_on_hand: Optional[int] = None,
        provenance: Optional[str] = None,
        fields: Optional[dict[str, Any]] = None,
    ) -> Any:
        body = with_extra(
            {
                "sku": sku,
                "name": name,
                "category": "packaging",
                "packaging_kind": packaging_kind,
                "inner_length_mm": inner_length_mm,
                "inner_width_mm": inner_width_mm,
                "inner_height_mm": inner_height_mm,
                "empty_weight_grams": empty_weight_grams,
                "wall_mm": wall_mm,
                "current_cost_per_unit": current_cost_per_unit,
                "quantity_on_hand": quantity_on_hand,
                "packaging_provenance": {"source": provenance} if provenance else None,
            },
            fields,
        )
        return await call_api(client.post("/consumables/types", json=body))

    async def list_postage_carriers() -> Any:
        return await call_api(client.get("/postage/carriers"))

    async def list_postage_tariff_updates() -> Any:
        return await call_api(client.get("/postage/tariff-updates"))

    async def apply_postage_carrier(
        carrier: str,
        services: Optional[list[str]] = None,
        tariff_version: Optional[str] = None,
    ) -> Any:
        body = with_extra(
            {"carrier": carrier, "services": services, "tariff_version": tariff_version}, None
        )
        return await call_api(client.post("/postage/carriers/apply", json=body))

    async def set_postage_settings(
        default_service: Optional[str] = None,
        quote_zone: Optional[str] = None,
        clear_default_service: bool = False,
        clear_quote_zone: bool = False,
    ) -> Any:
        body: dict[str, Any] = with_extra(
            {"default_service": default_service, "quote_zone": quote_zone}, None
        )
        if clear_default_service:
            body["default_service"] = None
        if clear_quote_zone:
            body["quote_zone"] = None
        return await call_api(client.put("/settings/postage", json=body))

    return [
        write_tool(
            "set_postage_settings",
            "Set the shop's default postage service ('<carrier>:<service>', e.g. "
            "'canada_post:regular_parcel') and quote_zone: the destination zone a margin or "
            "solved price assumes when it has no destination (e.g. a Canada Post rate code "
            "from list_postage_carriers' tariff). Only the fields given change; "
            "clear_default_service / clear_quote_zone set them back to none (cheapest "
            "fitting service, any zone). Needs an admin.",
            set_postage_settings,
        ),
        write_tool(
            "set_product_shipping",
            "Record what postage is priced from for a product: weight_grams (one unit, "
            "integer grams, without packaging), packaging_consumable_id (the box it ships in, "
            "from list_packaging), packaging_quantity, postage_service (e.g. "
            "'canada_post:expedited_parcel'; clear_postage_service=true returns it to the shop "
            "default) and free_shipping. Only the fields given change. Postage then bills the greater of "
            "actual and volumetric weight (outer box volume over the service's divisor); read "
            "it back with get_product_margin.",
            set_product_shipping,
        ),
        read_tool(
            "list_packaging",
            "Packaging consumables (box, mailer, void_fill, wrap) with inner size, wall, "
            "empty weight and cost. packaging_kind filters, comma-separated.",
            list_packaging,
        ),
        write_tool(
            "create_packaging",
            "Create a packaging consumable: sku, name, packaging_kind (box, mailer, void_fill, "
            "wrap), inner_length/width/height_mm and empty_weight_grams as decimal strings; "
            "wall_mm (outer = inner + 2 x wall), current_cost_per_unit, quantity_on_hand. "
            "provenance (measured or assumed) says where the sizes came from; "
            "fields for anything else.",
            create_packaging,
        ),
        read_tool(
            "list_postage_carriers",
            "The carriers Batchivo ships tariffs for, their services and latest tariff, and "
            "the shop's current carrier and default service.",
            list_postage_carriers,
        ),
        read_tool(
            "list_postage_tariff_updates",
            "Carrier tariffs newer than the one the shop's postage profiles were seeded from.",
            list_postage_tariff_updates,
        ),
        write_tool(
            "apply_postage_carrier",
            "Seed the shop's postage from a carrier's shipped tariff (e.g. canada_post); "
            "services limits it, tariff_version YYYY-MM-DD picks an edition (default latest). "
            "Older rows are superseded from the new edition's date, never edited. Needs an "
            "admin.",
            apply_postage_carrier,
        ),
    ]
