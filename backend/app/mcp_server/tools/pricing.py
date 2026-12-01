"""Costing and pricing tools: bills of materials, costs, channel prices and books (spec 017).

The chain an operator walks to price a product -- a model's bill of
materials and cost profile, the product's cost, a price on a sales channel,
the price that reaches a target margin, the margin at a price -- plus the
channels, their fee rules and the books currency it all rests on. Every figure
comes from the API's one cost engine; nothing is computed here.

Money travels as decimal strings, never floats (Constitution IV).
"""

from typing import Any, Optional

from app.mcp_server.client import BatchivoClient
from app.mcp_server.tools.base import ToolSpec, call_api, read_tool, with_extra, write_tool


def build_tools(client: BatchivoClient) -> list[ToolSpec]:
    """The costing and pricing tool group."""

    # ------------------------------------------------------------ models

    async def add_model_material(
        model_id: str,
        weight_grams: str,
        spool_id: Optional[str] = None,
        filament_type_id: Optional[str] = None,
        catalogue_variant: Optional[str] = None,
        cost_per_gram: Optional[str] = None,
    ) -> Any:
        body = with_extra(
            {
                "weight_grams": weight_grams,
                "spool_id": spool_id,
                "filament_type_id": filament_type_id,
                "catalogue_variant": catalogue_variant,
                "cost_per_gram": cost_per_gram,
            },
            None,
        )
        return await call_api(client.post(f"/models/{model_id}/materials", json=body))

    async def remove_model_material(model_id: str, material_id: str) -> Any:
        return await call_api(client.delete(f"/models/{model_id}/materials/{material_id}"))

    async def get_model_cost_profile(model_id: str) -> Any:
        return await call_api(client.get(f"/models/{model_id}/cost-profile"))

    async def set_model_cost_profile(model_id: str, fields: dict[str, Any]) -> Any:
        return await call_api(client.put(f"/models/{model_id}/cost-profile", json=fields))

    async def get_model_cost(model_id: str, printer_id: Optional[str] = None) -> Any:
        return await call_api(
            client.get(f"/models/{model_id}/cost", params={"printer_id": printer_id})
        )

    # ---------------------------------------------------------- products

    async def list_products(
        search: Optional[str] = None,
        is_active: Optional[bool] = None,
        skip: int = 0,
        limit: int = 50,
    ) -> Any:
        params = {"search": search, "is_active": is_active, "skip": skip, "limit": limit}
        return await call_api(client.get("/products", params=params))

    async def get_product_cost(product_id: str) -> Any:
        return await call_api(client.get(f"/products/{product_id}/cost"))

    async def add_product_pricing(
        product_id: str,
        sales_channel_id: str,
        list_price: str,
        valid_from: Optional[str] = None,
        extra_fields: Optional[dict[str, Any]] = None,
    ) -> Any:
        body = with_extra(
            {
                "sales_channel_id": sales_channel_id,
                "list_price": list_price,
                "valid_from": valid_from,
            },
            extra_fields,
        )
        return await call_api(client.post(f"/products/{product_id}/pricing", json=body))

    async def solve_product_price(
        product_id: str,
        channel_id: str,
        target_margin_pct: str,
        quantity: int = 1,
        shipping_revenue: Optional[str] = None,
        apply_rounding: Optional[bool] = None,
        as_of: Optional[str] = None,
        extra_fields: Optional[dict[str, Any]] = None,
    ) -> Any:
        body = with_extra(
            {
                "target_margin_pct": target_margin_pct,
                "quantity": quantity,
                "shipping_revenue": shipping_revenue,
                "apply_rounding": apply_rounding,
                "as_of": as_of,
            },
            extra_fields,
        )
        return await call_api(
            client.post(f"/products/{product_id}/pricing/{channel_id}/solve", json=body)
        )

    async def get_product_margin(
        product_id: str,
        channel_id: str,
        as_of: Optional[str] = None,
        quantity: int = 1,
    ) -> Any:
        return await call_api(
            client.get(
                f"/products/{product_id}/pricing/{channel_id}/margin",
                params={"as_of": as_of, "quantity": quantity},
            )
        )

    # ---------------------------------------------------------- channels

    async def list_sales_channels(
        search: Optional[str] = None, is_active: Optional[bool] = None
    ) -> Any:
        return await call_api(
            client.get("/sales-channels", params={"search": search, "is_active": is_active})
        )

    async def create_sales_channel(
        name: str,
        platform_type: str,
        currency_code: Optional[str] = None,
        fields: Optional[dict[str, Any]] = None,
    ) -> Any:
        body = with_extra(
            {"name": name, "platform_type": platform_type, "currency_code": currency_code},
            fields,
        )
        return await call_api(client.post("/sales-channels", json=body))

    async def list_fee_rules(channel_id: str) -> Any:
        return await call_api(client.get(f"/sales-channels/{channel_id}/fee-rules"))

    async def create_fee_rule(
        channel_id: str,
        name: str,
        basis: str,
        applies_from: str,
        rate_pct: Optional[str] = None,
        fixed_amount: Optional[str] = None,
        fields: Optional[dict[str, Any]] = None,
    ) -> Any:
        body = with_extra(
            {
                "name": name,
                "basis": basis,
                "applies_from": applies_from,
                "rate_pct": rate_pct,
                "fixed_amount": fixed_amount,
            },
            fields,
        )
        return await call_api(client.post(f"/sales-channels/{channel_id}/fee-rules", json=body))

    # ------------------------------------------------------------- books

    async def get_tenant_settings() -> Any:
        return await call_api(client.get("/settings/tenant"))

    async def update_tenant_settings(
        currency_code: Optional[str] = None,
        currency_symbol: Optional[str] = None,
        name: Optional[str] = None,
        country_code: Optional[str] = None,
    ) -> Any:
        body = with_extra(
            {
                "currency_code": currency_code,
                "currency_symbol": currency_symbol,
                "name": name,
                "country_code": country_code,
            },
            None,
        )
        return await call_api(client.put("/settings/tenant", json=body))

    # --------------------------------------------------- recurring costs

    async def list_recurring_costs(
        include_history: bool = False, as_of: Optional[str] = None
    ) -> Any:
        params = {"include_history": include_history, "as_of": as_of}
        return await call_api(client.get("/recurring-costs", params=params))

    async def add_recurring_cost(
        name: str,
        amount: str,
        currency_code: str,
        period: str,
        effective_from: str,
        provenance: str = "observed",
        notes: Optional[str] = None,
    ) -> Any:
        body = with_extra(
            {
                "name": name,
                "amount": amount,
                "currency_code": currency_code,
                "period": period,
                "effective_from": effective_from,
                "provenance": provenance,
                "notes": notes,
            },
            None,
        )
        return await call_api(client.post("/recurring-costs", json=body))

    async def supersede_recurring_cost(
        cost_id: str,
        effective_from: str,
        amount: Optional[str] = None,
        currency_code: Optional[str] = None,
        period: Optional[str] = None,
        name: Optional[str] = None,
        provenance: Optional[str] = None,
        notes: Optional[str] = None,
    ) -> Any:
        body = with_extra(
            {
                "effective_from": effective_from,
                "amount": amount,
                "currency_code": currency_code,
                "period": period,
                "name": name,
                "provenance": provenance,
                "notes": notes,
            },
            None,
        )
        return await call_api(client.post(f"/recurring-costs/{cost_id}/supersede", json=body))

    async def end_recurring_cost(cost_id: str, effective_to: str) -> Any:
        return await call_api(
            client.post(f"/recurring-costs/{cost_id}/end", json={"effective_to": effective_to})
        )

    return [
        write_tool(
            "add_model_material",
            "Add a bill-of-materials line to a model: weight_grams (decimal string, a whole "
            "plate run) and spool_id, or filament_type_id to cost it at that type's catalogue "
            "price (catalogue_variant e.g. refill; empty = cheapest). A spool wins when both "
            "are given. cost_per_gram overrides both.",
            add_model_material,
        ),
        write_tool(
            "remove_model_material",
            "Remove one bill-of-materials line from a model (material_id from get_model).",
            remove_model_material,
            destructive=True,
        ),
        read_tool(
            "get_model_cost_profile",
            "A model's cost profile: print time, planned printer, items per plate, plates per "
            "run, waste, yield, labor hours.",
            get_model_cost_profile,
        ),
        write_tool(
            "set_model_cost_profile",
            "Update a model's cost profile; fields is an object of the profile fields to change "
            "(print_time_minutes, planned_printer_id, prints_per_plate, plates_per_run, "
            "waste_grams, expected_yield, failure_mode, labor_hours_per_plate, "
            "labor_hours_per_item, finishing_hours_per_item, packing_hours_per_item). "
            "plates_per_run: plates one run takes (e.g. 28 for a multi-plate item); per-plate "
            "labor is charged once per plate. Print time and material stay whole-run totals. "
            "Assembly time goes in labor_hours_per_item (or finishing_hours_per_item). "
            "Every figure is recorded as measured unless fields.sources marks it an estimate: "
            'e.g. "sources": {"labor_hours_per_plate": "assumed"}.',
            set_model_cost_profile,
        ),
        read_tool(
            "get_model_cost",
            "A model's itemised make-cost; lines show basis (spool/catalogue) and "
            "catalogue_sources lists the store prices used.",
            get_model_cost,
        ),
        read_tool("list_products", "List products (search by name or SKU).", list_products),
        read_tool(
            "list_recurring_costs",
            "Recurring business costs (subscriptions, licences) and what they add to overhead "
            "on as_of (YYYY-MM-DD, default today): monthly total in the books currency, rate "
            "per machine-hour, whether they are absorbed. include_history for closed versions.",
            list_recurring_costs,
        ),
        write_tool(
            "add_recurring_cost",
            "Record a recurring business cost absorbed into overhead per machine-hour: name, "
            "amount (decimal string), currency_code (ISO), period (monthly|yearly), "
            "effective_from YYYY-MM-DD, provenance (observed|assumed|policy). Needs an admin.",
            add_recurring_cost,
        ),
        write_tool(
            "supersede_recurring_cost",
            "Change a recurring cost from effective_from (YYYY-MM-DD): a new version, the old "
            "one closed, never edited. Only the fields given change. Needs an admin.",
            supersede_recurring_cost,
        ),
        write_tool(
            "end_recurring_cost",
            "Stop a recurring cost: its version in force closes on effective_to (YYYY-MM-DD). "
            "Needs an admin.",
            end_recurring_cost,
        ),
        read_tool(
            "get_product_cost",
            "A product's itemised make-cost, bundles included, with catalogue sources.",
            get_product_cost,
        ),
        write_tool(
            "add_product_pricing",
            "Set a product's list price on a sales channel (decimal string in the channel's "
            "currency); valid_from YYYY-MM-DD; extra_fields for min_quantity, is_active.",
            add_product_pricing,
        ),
        read_tool(
            "solve_product_price",
            "The price that reaches target_margin_pct on a channel, after its fees; saves "
            "nothing. extra_fields for margin_basis, rounding_rule, snap_to_free_shipping, "
            "extras.",
            solve_product_price,
        ),
        read_tool(
            "get_product_margin",
            "What one unit earns on a channel at its price in effect, with every fee and cost.",
            get_product_margin,
        ),
        read_tool("list_sales_channels", "List sales channels.", list_sales_channels),
        write_tool(
            "create_sales_channel",
            "Create a sales channel (platform_type: fair, online_shop, shopify, ebay, etsy, amazon, other); "
            "fields for monthly_cost, tax_remitter, expected_discount_pct, "
            "free_shipping_threshold, rounding_rule, offsite_ads_opt_in.",
            create_sales_channel,
        ),
        read_tool("list_fee_rules", "A sales channel's fee rules.", list_fee_rules),
        write_tool(
            "create_fee_rule",
            "Add a fee rule to a channel: name, basis (item_subtotal, item_plus_shipping, "
            "order_total, per_listing, per_order, per_unit_sold, per_month), applies_from "
            "YYYY-MM-DD, rate_pct and/or fixed_amount as decimal strings; fields for "
            "min_amount, max_amount, incidence_pct, sort_order, applies_to. Needs an admin.",
            create_fee_rule,
        ),
        read_tool(
            "get_tenant_settings",
            "The shop's details, including the books currency.",
            get_tenant_settings,
        ),
        write_tool(
            "update_tenant_settings",
            "Change the shop's name, country or books currency (ISO code + symbol). Every "
            "cost is entered and reported in the books currency; settled orders keep the rate "
            "they were sold at. Needs an admin.",
            update_tenant_settings,
        ),
    ]
