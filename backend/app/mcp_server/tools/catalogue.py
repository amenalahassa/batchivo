"""Filament catalogue tools: filament types and their store prices (spec 017).

Money travels as decimal strings ("17.99"), never floats, so a price the agent
reads off a store page reaches the books exactly (Constitution IV).
"""

from typing import Any, Literal, Optional

from app.mcp_server.client import BatchivoClient
from app.mcp_server.tools.base import ToolSpec, call_api, read_tool, with_extra, write_tool


def build_tools(client: BatchivoClient) -> list[ToolSpec]:
    """The filament type and catalogue price tool group."""

    async def list_filament_types(
        search: Optional[str] = None,
        material_type_id: Optional[str] = None,
        page: int = 1,
        page_size: int = 100,
    ) -> Any:
        params = {
            "search": search,
            "material_type_id": material_type_id,
            "page": page,
            "page_size": page_size,
        }
        return await call_api(client.get("/filament-types", params=params))

    async def create_filament_types(items: list[dict[str, Any]]) -> Any:
        return await call_api(client.post("/filament-types/types-batch", json={"items": items}))

    async def set_filament_catalogue_price(
        filament_type_id: str,
        amount: str,
        currency_code: str,
        source_name: str,
        observed_at: str,
        unit: Literal["per_spool", "per_kg"] = "per_spool",
        net_weight_grams: Optional[str] = None,
        variant: str = "refill",
        source_url: Optional[str] = None,
        provenance: Literal["observed", "assumed", "policy", "measured"] = "observed",
        notes: Optional[str] = None,
    ) -> Any:
        body = with_extra(
            {
                "amount": amount,
                "currency_code": currency_code,
                "unit": unit,
                "net_weight_grams": net_weight_grams,
                "variant": variant,
                "source_name": source_name,
                "source_url": source_url,
                "observed_at": observed_at,
                "provenance": provenance,
                "notes": notes,
            },
            None,
        )
        return await call_api(
            client.post(f"/filament-types/{filament_type_id}/catalogue-prices", json=body)
        )

    async def list_filament_catalogue_prices(
        filament_type_id: str,
        variant: Optional[str] = None,
        include_history: bool = True,
    ) -> Any:
        params = {"variant": variant, "include_history": str(include_history).lower()}
        return await call_api(
            client.get(f"/filament-types/{filament_type_id}/catalogue-prices", params=params)
        )

    return [
        read_tool(
            "list_filament_types",
            "List filament types (brand + colour + material) with their current catalogue "
            "prices; search by brand or colour; page_size max 100.",
            list_filament_types,
        ),
        write_tool(
            "create_filament_types",
            "Find or create up to 200 filament types in one call, without creating spools. "
            "Each item: material_type_code (PLA, PETG, TPU...) or material_type_id, brand, "
            "color, and optionally color_hex (e.g. 000000), finish, pattern, spool_type, notes. "
            "Existing types (same brand + colour + material) are reported with created=false.",
            create_filament_types,
        ),
        write_tool(
            "set_filament_catalogue_price",
            "Record a store price for a filament type variant (refill, with_spool...). "
            "amount is a decimal string in currency_code; unit per_spool needs "
            "net_weight_grams (e.g. '1000'), or use per_kg. observed_at is YYYY-MM-DD. "
            "Supersedes the current price of that variant; history is kept, never edited.",
            set_filament_catalogue_price,
        ),
        read_tool(
            "list_filament_catalogue_prices",
            "A filament type's catalogue prices, newest first; include_history=false for "
            "the current one per variant.",
            list_filament_catalogue_prices,
        ),
    ]
