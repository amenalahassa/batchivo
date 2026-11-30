# Research: Filament Catalogue Price

## R1 Where the catalogue price enters the engine

- **Decision**: resolve "prices in force at `as_of`, per filament type and variant, converted to the
  books currency" in `resolve_cost_policy(db, tenant, as_of)` (via `catalogue_price.resolve_in_force`)
  and carry them as `CostPolicy.catalogue`. `material_cost_per_gram(material, catalogue)` uses it when
  the line has no override and no spool.
- **Rationale**: the engine issues no queries; every cost path already resolves a `CostPolicy` once
  and passes it down the recursion. Hanging the catalogue on it means every path (cost, margin, solve,
  ladder, scenario, queue, legacy flat shape) gets the same figure with no new parameter to forget.
- **Alternatives**: eager-load `FilamentType.catalogue_prices` and pick in the engine — FX still needs a
  query, and each loader would need extending; a separate `catalogue=` parameter — ~10 signatures and
  ~15 callers to keep in sync.

## R2 Supersede semantics

- **Decision**: insert-only rows. A new price for (type, variant) sets on the current row
  `superseded_at = now()` and `effective_to = max(new.effective_from - 1 day, old.effective_from)`.
  `effective_from = observed_at`. A new observed date earlier than the current row's `effective_from`
  → 409. In-force at `d` = the row with `effective_from <= d` having the greatest
  `(effective_from, created_at)` per (type, variant).
- **Rationale**: matches the policy-row pattern ("closed the day before"); a same-day correction keeps
  both rows and the newer wins by `created_at`, so the check `effective_to >= effective_from` holds.
- **Alternatives**: update in place (violates VI); exclusive `effective_to` (breaks the house pattern).

## R3 Unit and per-gram figure

- **Decision**: `per_spool` → `amount / net_weight_grams`; `per_kg` → `amount / 1000`. Converted:
  `× rate(price currency → books)`.
- **Variant choice**: the line's `catalogue_variant` if set (no price for that variant → incomplete);
  otherwise the cheapest per-gram variant in force (ties → alphabetical variant). The chosen variant is
  reported.

## R4 Currency conversion

- **Decision**: new `currency_edge.catalogue_to_books(db, tenant, currency, as_of)` built on
  `fx_service.resolve_rate(price_currency, books)`. No rate → the line is incomplete with the reason
  (never parity). Stale rate → costed, reason kept in the catalogue source entry (`fx_note`).

## R5 Provenance and labelling

- **Decision**: the line origin is `_Origin(source=price.provenance, as_of=price.observed_at)` plus the
  line's `model_material.weight_grams` origin. `CostLine.basis` (`spool` | `catalogue` | `override` |
  `mixed`) on `material` and `waste` lines; `CostBreakdown.catalogue_sources` lists each catalogue
  price used (type, label, variant, amount, currency, unit, net grams, per gram in books, source, URL,
  observed date, provenance). Product breakdowns merge the sources of their items (dedupe by price id).
- **Provenance values**: `observed` (default), `assumed`, `policy`, `measured` — the existing
  `ProvenanceSource` set.

## R6 BOM line shape

- **Decision**: `model_materials.spool_id` becomes nullable; add `filament_type_id` (FK RESTRICT) and
  `catalogue_variant`; CHECK `spool_id IS NOT NULL OR filament_type_id IS NOT NULL`. A spool line keeps
  its spool (unchanged cost). Deleting a referenced filament type → 409.
- **Production**: `production-defaults` skips spool-less lines (no spool to suggest) and returns them in
  a new `catalogue_lines` list so a screen can ask for a spool. Inventory is never deducted for them.

## R7 MCP

- **Decision**: two groups, `catalogue` (filament types + prices) and `pricing` (BOM lines, cost profile,
  costs, product prices, solve, margin, channels, fee rules, tenant settings). A types-only batch
  endpoint `POST /filament-types/types-batch` (find-or-create by brand + colour + material, material by
  id or code) supports bulk entry without creating spools. `BatchivoClient.delete()` added.
