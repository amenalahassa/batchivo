# Spec 019 — Billable (volumetric) weight in postage; shipping data through MCP

**Status**: built on branch `feat/postage-volumetric-weight` · **Date**: 2026-12-01

## Why

Pricing the flat-packed PETG shoe rack (PROD-002) for Etsy Canada: about 3.5 kg of
parts and 0.4–0.6 kg of packaging in a 38 × 30 × 38 cm box. Canada Post bills a
parcel at the greater of its actual weight and its volume (cm³) over a divisor
(6000 Regular Parcel; 5000 Priority, Xpresspost, Expedited Parcel — "How to cube
an item", customer guide §6.6.3.1). The margin could not show why the postage was
what it was, the shipped Canada Post tariff carried 6000 for Expedited Parcel, and
an agent had no MCP tool to record a product's weight or box, so the margin said
"no recorded weight, so postage unknown".

## What already existed (kept)

- `shipping_profiles.volumetric_divisor` (packaging advisor v2), seeded per service
  from the carrier tariff, effective-dated with it; `ShippingProfile.chargeable_grams`
  already billed `max(actual, volumetric)`; `build_parcel` already computed the outer
  size (inner + 2 × wall).
- One implementation: margin, solver, ladder and the storefront checkouts all price
  through `postage_for_product` / `postage_for_order`.

## Requirements

- **FR-1** The divisor stays data per carrier service on the profile row, from the
  tariff. Canada Post edition **2026-12-01** supersedes 2026-09-07 with Expedited
  Parcel at **5000** (prices unchanged). Applying it supersedes the seeded rows; it
  never edits them. No schema change, so **no migration**.
- **FR-2** `ShippingProfile.volumetric_grams(parcel)`: outer cm³ / divisor × 1000,
  in `Decimal`; None without a divisor or an outer size.
- **FR-3** `Postage.parcels`: per priced parcel, `ParcelWeight` (actual, volumetric,
  billable grams, divisor, service, outer size); `Postage.actual_grams`,
  `volumetric_grams`, `billable_grams` sum them. A gap has none.
- **FR-4** A parcel priced without an outer size carries note `no_parcel_dimensions`
  and is priced on weight alone, as before.
- **FR-5** `GET …/margin` and `POST …/solve` return `postage_weight` (grams rounded to
  0.1 at the edge) and `postage_notes`; the margin screen shows "Billed at … g by
  volume (L × W × H mm ÷ divisor); actual weight … g" and the no-dimensions note.
- **FR-6** MCP tools (group `shipping`): `set_product_shipping` (weight_grams,
  packaging_consumable_id, packaging_quantity, postage_service, free_shipping,
  clear_postage_service → `PUT /products/{id}`), `list_packaging`,
  `create_packaging` (→ `/consumables/types`), `list_postage_carriers`,
  `list_postage_tariff_updates`, `apply_postage_carrier` (→ `/postage/...`).
  Token policy opens those routes; applying a tariff still needs an admin.

## Not done (follow-up)

- The Canada Post tariff ships no **domestic** parcel service (Regular Parcel,
  Priority, Xpresspost): consumer domestic prices depend on origin and destination
  postal codes. A shop shipping inside Canada records its own profile (with
  `volumetric_divisor` 6000 for Regular Parcel) until a domestic table is sourced.
- Seeding a new shop picks the latest edition even when it is dated in the future
  (pre-existing behaviour).

## Tests

`tests/unit/test_postage_volumetric.py`, `tests/api/test_postage_volumetric_api.py`
(margin/solve with weight + box, no-dimensions note, PUT 200/401/422/404),
`tests/mcp_server/test_tools_shipping.py`, `ProductMarginBreakdown.test.tsx`;
`tests/integration/test_mcp_tools_reach_api.py` checks every new tool's route
accepts a token.
