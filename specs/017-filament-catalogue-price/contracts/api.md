# API Contract: Filament Catalogue Price

All routes under `/api/v1`, JWT or token (see token scopes), tenant-scoped. Decimals are strings.

## Filament type prices

### `POST /filament-types/{id}/catalogue-prices` → 201 `CataloguePriceResponse` (member)

```json
{ "amount": "17.99", "currency_code": "CAD", "unit": "per_spool", "net_weight_grams": "1000",
  "variant": "refill", "source_name": "Bambu Lab CA store",
  "source_url": "https://ca.store.bambulab.com/...", "observed_at": "2026-11-30",
  "provenance": "observed", "notes": null }
```

- 404 filament type not in tenant; 422 amount ≤ 0, bad currency/unit/provenance, per_spool without
  net weight; 409 `observed_at` before the current price's `effective_from` for that variant.
- Response: all columns + `per_gram`, `per_kg`, `is_current`.

### `GET /filament-types/{id}/catalogue-prices?variant=&include_history=true` → 200 `{items, total}`

Newest first. `include_history=false` → current rows only. 404 unknown type.

### Filament type responses

`FilamentTypeResponse` gains `catalogue_prices: CataloguePriceResponse[]` (current, one per variant) on
`GET /filament-types` and `GET /filament-types/{id}`.

### `POST /filament-types/types-batch` → 201 (member)

```json
{ "items": [ { "material_type_code": "PETG", "brand": "Bambu Lab", "color": "Black",
               "color_hex": "000000", "finish": "basic", "spool_type": "refill" } ] }
```

Each item: `material_type_id` or `material_type_code` (one required), plus the `FilamentTypeCreate`
fields. Find-or-create by (brand, color, material). ≤ 200 items. Response
`{ "items": [ {"filament_type_id", "brand", "color", "material_type_code", "created": bool} ],
   "created": n, "existing": m }`. 422 unknown material code (lists known codes).

### `DELETE /filament-types/{id}` — 409 while a BOM line references it.

## Bill of materials

### `POST /models/{id}/materials` → 201

`{ "weight_grams": "3514.6", "spool_id": null, "filament_type_id": "…", "catalogue_variant": "refill",
   "cost_per_gram": null }` — at least one of `spool_id` / `filament_type_id` (422 otherwise); 404 model,
spool or filament type outside tenant. Response adds `filament_type_id`, `catalogue_variant`,
`filament_type` (`{id, brand, color, color_hex, material_type_code}` or null), `basis`.

### `GET /models/{id}/production-defaults` — spool-less lines appear in `catalogue_lines`
(`{filament_type_id, label, weight_grams}`), not in `bom_materials`.

## Cost reads

`GET /models/{id}/cost`, `GET /products/{id}/cost`, margin, solve, ladder: `lines[].basis` and
`catalogue_sources[]` as in data-model.md. Incomplete reasons name the filament type when no price or no
rate applies.
