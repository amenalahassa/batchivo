# Quickstart: Filament Catalogue Price

## Automated

```powershell
cd backend; poetry run alembic upgrade head; poetry run pytest tests/unit/test_catalogue_price_service.py tests/integration/test_filament_catalogue_prices_api.py tests/integration/test_catalogue_bom_cost.py tests/mcp_server -q; poetry run ruff check
```

```powershell
cd frontend; npm test; npm run lint; npm run typecheck
```

## Manual (local stack, backend :8001), through the MCP tools

1. `create_filament_types` with one PETG Bambu Lab colour → `created: 1`.
2. `set_filament_catalogue_price` 17.99 CAD per_spool 1000 g, variant refill → `per_kg = 17.99`.
3. `add_model_material` on a test model with `filament_type_id`, 1000 g.
4. `get_model_cost` → `material` line `basis = "catalogue"`, `catalogue_sources[0].observed_at` set;
   with books in GBP and no CAD→GBP rate → `incomplete_reasons` names the missing rate.
5. Second `set_filament_catalogue_price` with a later date → `list_filament_catalogue_prices` shows two
   rows, the first with `effective_to` set.
6. Filament types screen shows the price, source link and date; model BOM shows "catalogue".
