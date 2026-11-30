# MCP Tool Contract: Filament Catalogue Price

Each tool returns the API response as one JSON text block; API errors become tool errors (spec 010).

## Group `catalogue` (`app/mcp_server/tools/catalogue.py`)

| Tool | Scope | API | Parameters |
|------|-------|-----|------------|
| `list_filament_types` | read | GET /filament-types | `search?`, `material_type_code?`, `page=1`, `page_size=100` |
| `create_filament_types` | write | POST /filament-types/types-batch | `items: list[dict]` (material_type_code or material_type_id, brand, color, color_hex?, finish?, pattern?, spool_type?, notes?, …) |
| `set_filament_catalogue_price` | write | POST /filament-types/{id}/catalogue-prices | `filament_type_id`, `amount`, `currency_code`, `source_name`, `observed_at`, `unit="per_spool"`, `net_weight_grams?`, `variant="refill"`, `source_url?`, `provenance="observed"`, `notes?` |
| `list_filament_catalogue_prices` | read | GET /filament-types/{id}/catalogue-prices | `filament_type_id`, `variant?`, `include_history=true` |

## Group `pricing` (`app/mcp_server/tools/pricing.py`)

| Tool | Scope | API | Parameters |
|------|-------|-----|------------|
| `add_model_material` | write | POST /models/{id}/materials | `model_id`, `weight_grams`, `spool_id?`, `filament_type_id?`, `catalogue_variant?`, `cost_per_gram?` |
| `remove_model_material` | write, destructive | DELETE /models/{id}/materials/{mid} | `model_id`, `material_id` |
| `get_model_cost_profile` | read | GET /models/{id}/cost-profile | `model_id` |
| `set_model_cost_profile` | write | PUT /models/{id}/cost-profile | `model_id`, `fields: dict` |
| `get_model_cost` | read | GET /models/{id}/cost | `model_id`, `printer_id?` |
| `list_products` | read | GET /products | `search?`, `page=1`, `page_size=50` |
| `get_product_cost` | read | GET /products/{id}/cost | `product_id` |
| `add_product_pricing` | write | POST /products/{id}/pricing | `product_id`, `sales_channel_id`, `list_price`, `valid_from?`, `extra_fields?` |
| `solve_product_price` | read* | POST /products/{id}/pricing/{ch}/solve | `product_id`, `channel_id`, `target_margin_pct`, `quantity=1`, `shipping_revenue?`, `apply_rounding?`, `as_of?`, `extra_fields?` |
| `get_product_margin` | read | GET /products/{id}/pricing/{ch}/margin | `product_id`, `channel_id`, `as_of?`, `quantity=1` |
| `list_sales_channels` | read | GET /sales-channels | `is_active?` |
| `create_sales_channel` | write | POST /sales-channels | `name`, `platform_type`, `currency_code?`, `fields?` |
| `list_fee_rules` | read | GET /sales-channels/{ch}/fee-rules | `channel_id` |
| `create_fee_rule` | write | POST /sales-channels/{ch}/fee-rules | `channel_id`, `name`, `basis`, `applies_from`, `rate_pct?`, `fixed_amount?`, `fields?` |
| `get_tenant_settings` | read | GET /settings/tenant | — |
| `update_tenant_settings` | write | PUT /settings/tenant | `currency_code?`, `currency_symbol?`, `name?`, `country_code?` |

\* solve persists nothing; it is a POST only because it takes a body.

All rows are added to `app/auth/api_token_policy.py` with these scopes.
