# Implementation Plan: Filament Catalogue Price

**Branch**: `claude/filament-catalogue-price-62a66e` | **Date**: 2026-11-30 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `specs/017-filament-catalogue-price/spec.md`

## Summary

Add an effective-dated, supersede-only `filament_catalogue_prices` table on filament types; let a
bill-of-materials line (`model_materials`) reference a filament type instead of a spool; resolve the
catalogue prices in force (converted to the books currency) **once per cost read, beside the policy**,
and hand them to the existing synchronous engine through the frozen `CostPolicy`, so every cost read
(model/product cost, margin, solve, ladder, scenarios, queue) costs a spool-less line the same way
(Constitution III). Expose the whole chain through new MCP tools and show prices/catalogue origin in
the UI.

## Technical Context

**Language/Version**: Python 3.12 (backend, MCP server), TypeScript 5.9 (frontend)
**Primary Dependencies**: FastAPI, SQLAlchemy 2.0 async, Alembic, Pydantic v2; `mcp` SDK (MCP server);
React 19 + TanStack Query + shadcn/ui
**Storage**: PostgreSQL 16 with RLS (`app.current_tenant_id`)
**Testing**: pytest (+ pytest-asyncio, respx for the MCP client), Vitest + Testing Library
**Target Platform**: k3s / local dev (backend :8001)
**Project Type**: web application (backend + frontend) + MCP server inside backend
**Performance Goals**: one extra query (+ one FX resolution per foreign currency) per cost read
**Constraints**: exact Decimal money; no float; no second cost implementation; existing costs unchanged
**Scale/Scope**: ~120 filament types × 1–2 variants per tenant

## Constitution Check

| Principle | Status | How |
|-----------|--------|-----|
| I Multi-tenant | PASS | New table carries `tenant_id`, RLS enabled + forced + `tenant_isolation` policy; endpoints use `CurrentTenant` + `TenantDB`; every query filters `tenant_id` too. `model_materials` has no `tenant_id` today (scoped through `models`); the new FK is checked against the tenant in the handler. |
| II Tests | PASS | Unit (resolution, supersede, engine), API (200/201, 401, 422, 404), migration, MCP tool tests, frontend component tests (tasks.md). |
| III One implementation | PASS | Catalogue per-gram resolved in one service (`catalogue_price.py`), consumed only by `landed_cost.material_cost_per_gram`; engine unchanged otherwise; FX only through `currency_edge`. |
| IV Exact money | PASS | `Numeric` columns, Decimal on the wire as strings, no rounding before display; the books currency comes from the tenant setting. |
| V Derived expire | PASS | Nothing stored: the catalogue figure is resolved on every read. |
| VI History immutable, provenance visible | PASS | Prices are insert-only; supersede only closes `effective_to`/`superseded_at`; no PUT/DELETE route. Lines carry the price's provenance + observed date; breakdown lists catalogue sources. |
| VII Pipeline | PASS | Commits `type: description`, no AI markers; no manual deploy. |

**Token policy deviation (justified)**: spec 010 keeps every DELETE and settings JWT-only. FR-010 requires
the agent (token-only) to remove a BOM line and update the books currency. Two rows are added:
`DELETE /models/{id}/materials/{mid}` (`write`, tool flagged destructive) and `PUT /settings/tenant`
(`write`; the endpoint still requires the Admin role of the token's owner). No other DELETE or settings
route is opened.

## Project Structure

### Documentation (this feature)

```text
specs/017-filament-catalogue-price/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── api.md
│   └── mcp-tools.md
└── tasks.md
```

### Source Code (repository root)

```text
backend/
├── alembic/versions/20261130_filament_catalogue_price.py   # new table + model_materials columns
├── app/models/filament_catalogue_price.py                  # new
├── app/models/filament_type.py                             # relationship
├── app/models/model_material.py                            # spool_id nullable, filament_type_id, catalogue_variant
├── app/schemas/filament_catalogue_price.py                 # new
├── app/schemas/filament_type.py                            # current prices on response, types batch
├── app/schemas/model.py                                    # BOM line schema, CostLine.basis, CostBreakdown.catalogue_sources
├── app/services/catalogue_price.py                         # new: record (supersede) + resolve in force
├── app/services/currency_edge.py                           # catalogue_to_books()
├── app/services/pricing_policy.py                          # CostPolicy.catalogue, resolve_cost_policy fills it
├── app/services/landed_cost.py                             # material_cost_per_gram(…, catalogue)
├── app/services/costing.py                                 # thread policy.catalogue, basis + sources
├── app/services/cost_resolution.py                         # entities for catalogue lines
├── app/api/v1/filament_types.py                            # price routes, types batch, 409 on referenced delete
├── app/api/v1/models.py                                    # BOM line by filament type; production-defaults skip
├── app/auth/api_token_policy.py                            # token rows
├── app/mcp_server/client.py                                # delete()
├── app/mcp_server/tools/catalogue.py                       # new: filament types + prices
├── app/mcp_server/tools/pricing.py                         # new: BOM, cost profile, products, channels, fees, tenant
└── tests/…                                                 # unit, integration, mcp_server

frontend/src/
├── types/filament-type.ts, lib/api/filament-types.ts       # price types + calls
├── components/… filament type list                         # current price + source/date
├── components/… model BOM / cost breakdown                 # "catalogue" marker
└── *.test.tsx
```

**Structure Decision**: existing web-application layout; one new service, one new model, two new MCP tool
groups.

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| Token rows for one DELETE and `PUT /settings/tenant` | Agent has only a token (FR-010) | Leaving them JWT-only makes FR-010 unachievable |
| `catalogue` map carried on `CostPolicy` | Engine is synchronous and query-free; the policy is the one frozen-at-a-date input already threaded to every cost path | A new parameter threaded through ~10 signatures and every caller of the engine invites a caller to forget it — a second, divergent cost |
