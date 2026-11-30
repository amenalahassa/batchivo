# Tasks: Filament Catalogue Price

**Input**: `specs/017-filament-catalogue-price/` (plan.md, spec.md, research.md, data-model.md, contracts/)
**Tests**: mandatory (Constitution II) — every phase lists its tests.

## Phase 1: Setup

- [X] T001 Confirm alembic head is `preflight_review_carry_over_v1` and note it as `down_revision` for backend/alembic/versions/20261130_filament_catalogue_price.py

## Phase 2: Foundational (blocks every story)

- [X] T002 Create `FilamentCataloguePrice` model in backend/app/models/filament_catalogue_price.py with the columns of data-model.md verbatim: `variant varchar(30) NOT NULL default 'refill'`, `amount Numeric(12,4) CHECK > 0`, `currency_code char(3)`, `unit varchar(10) CHECK in ('per_spool','per_kg')`, `net_weight_grams Numeric(10,2) NULL CHECK unit <> 'per_spool' OR (net_weight_grams IS NOT NULL AND net_weight_grams > 0)`, `source_name varchar(200) NOT NULL`, `source_url varchar(500) NULL`, `observed_at date NOT NULL`, `provenance varchar(20) default 'observed' CHECK in ('observed','assumed','policy','measured')`, `effective_from date NOT NULL`, `effective_to date NULL CHECK >= effective_from`, `superseded_at timestamptz NULL`, `created_by_user_id`, `notes`, tenant_id FK CASCADE; partial unique index `(tenant_id, filament_type_id, variant) WHERE superseded_at IS NULL`; register in backend/app/models/__init__.py
- [X] T003 Add `catalogue_prices` relationship (lazy="select", order by effective_from) to backend/app/models/filament_type.py
- [X] T004 Change backend/app/models/model_material.py: `spool_id` nullable, add `filament_type_id` (FK filament_types RESTRICT, nullable, indexed), `catalogue_variant varchar(30) NULL`, `filament_type` relationship (lazy="joined"), CHECK `ck_model_materials_spool_or_filament_type`
- [X] T005 Write migration backend/alembic/versions/20261130_filament_catalogue_price.py: create table + indexes + RLS (ENABLE, FORCE, `tenant_isolation` policy as in 20261129_genai_library.py); alter `model_materials`; downgrade deletes spool-less lines then reverses; computed values of existing rows are unchanged (no per-record diff needed — assert it in T006)
- [X] T006 [P] Migration test backend/tests/migrations/test_filament_catalogue_price_migration.py: upgrade keeps existing model_materials rows/spool ids; constraints enforced; downgrade/upgrade round trip
- [X] T007 [P] Model/constraint tests backend/tests/unit/models/test_filament_catalogue_price_model.py (CRUD, relationship, each CHECK, partial unique, model_materials spool-or-type CHECK)

## Phase 3: User Story 1 — Record a store price (P1)

**Goal**: effective-dated, supersede-only prices on a filament type. **Independent test**: two successive prices → newer current, older closed and unchanged.

- [X] T008 [US1] Schemas in backend/app/schemas/filament_catalogue_price.py: `CataloguePriceCreate` (amount > 0; currency `^[A-Za-z]{3}$` upper-cased; unit Literal; net_weight_grams required > 0 for per_spool; variant lower-cased 1–30; source_url http(s); provenance Literal), `CataloguePriceResponse` (+ `per_gram`, `per_kg`, `is_current`), list response
- [X] T009 [US1] Service backend/app/services/catalogue_price.py: `record_price(db, tenant, filament_type, data, user)` (supersede per research R2, 409 error class for backdating), `list_prices(...)`, `per_gram(price)`
- [X] T010 [US1] Routes in backend/app/api/v1/filament_types.py: `POST/GET /{id}/catalogue-prices`; current prices on `FilamentTypeResponse` and `FilamentTypeAggregatedResponse` (backend/app/schemas/filament_type.py); `DELETE /{id}` → 409 when referenced by a BOM line
- [X] T011 [P] [US1] Service tests backend/tests/unit/test_catalogue_price_service.py (supersede, same-day, backdate 409, per-gram both units, history immutable)
- [X] T012 [P] [US1] API tests backend/tests/integration/test_filament_catalogue_prices_api.py: 201, 401, 422 (each rule), 404, 409, list history/current, tenant isolation, type list carries current prices

## Phase 4: User Story 2 — Cost from the catalogue (P1)

**Goal**: spool-less BOM lines costed through the one engine. **Independent test**: 1000 g at 20.00/1000 g → material 20.00, basis catalogue, provenance observed.

- [X] T013 [US2] `resolve_in_force(db, tenant, as_of)` in backend/app/services/catalogue_price.py returning `CataloguePerGram` per type/variant (research R2/R3), converting with new `catalogue_to_books()` in backend/app/services/currency_edge.py (no rate → reason; stale → fx_note)
- [X] T014 [US2] `CostPolicy.catalogue` field + fill it in `resolve_cost_policy` (backend/app/services/pricing_policy.py)
- [X] T015 [US2] `material_cost_per_gram(material, catalogue=None)` in backend/app/services/landed_cost.py: override → spool → catalogue (variant or cheapest), `basis` + `catalogue` on `MaterialPerGram`, reasons naming the type
- [X] T016 [US2] Thread `policy.catalogue` through `_average_cost_per_gram`, `_item_lines`, `_material_origins` (catalogue origin = provenance + observed_at) and set `basis` on material/waste lines and `catalogue_sources` on breakdowns incl. product absorb, in backend/app/services/costing.py; `CostLine.basis`, `CatalogueSource`, `CostBreakdown.catalogue_sources` in backend/app/schemas/model.py
- [X] T017 [US2] `_model_entities` handles spool-less lines (backend/app/services/cost_resolution.py)
- [X] T018 [US2] BOM line API in backend/app/api/v1/models.py + backend/app/schemas/model.py: create by spool and/or filament type (422 none, 404 foreign), response fields `filament_type_id`, `catalogue_variant`, `filament_type`, `basis`; `production-defaults` skips spool-less lines into `catalogue_lines`; other readers of `ModelMaterial.spool` tolerate None (models export/import in backend/app/api/v1/models.py, backend/app/services/print_queue_service.py, backend/app/services/scenario_service.py, backend/app/services/variance_service.py, backend/app/services/model_file_version_service.py)
- [X] T019 [P] [US2] Engine unit tests backend/tests/unit/pricing/test_catalogue_material_cost.py: catalogue line cost, spool wins, override wins, variant pick, cheapest pick, no price → incomplete, provenance/basis, waste average uses catalogue, mixed basis
- [X] T020 [P] [US2] Integration tests backend/tests/integration/test_catalogue_bom_cost.py: add line by type (201/401/422/404), model cost, product cost, margin and solve use it, FX conversion with a recorded rate, missing rate → incomplete, new price reflected immediately, production-defaults catalogue_lines, referenced type delete 409
- [X] T021 [US2] Regression: existing pricing suites unchanged (backend/tests/unit/pricing, backend/tests/integration pricing tests) — run and keep green

## Phase 5: User Story 3 — MCP tools (P1)

**Goal**: every step through the agent. **Independent test**: each tool hits its route and returns the API body.

- [X] T022 [US3] `POST /filament-types/types-batch` (find-or-create by brand+colour+material; id or code; ≤200) in backend/app/api/v1/filament_types.py + schemas; tests in backend/tests/integration/test_filament_types_batch_api.py (201, 401, 422 unknown code, idempotent)
- [X] T023 [US3] `BatchivoClient.delete()` in backend/app/mcp_server/client.py
- [X] T024 [US3] Tool group backend/app/mcp_server/tools/catalogue.py (contracts/mcp-tools.md §catalogue)
- [X] T025 [US3] Tool group backend/app/mcp_server/tools/pricing.py (contracts/mcp-tools.md §pricing); register both in backend/app/mcp_server/tools/__init__.py
- [X] T026 [US3] Token rows for every route used by the new tools in backend/app/auth/api_token_policy.py (incl. the justified DELETE and PUT /settings/tenant)
- [X] T027 [P] [US3] Tool tests backend/tests/mcp_server/test_tools_catalogue.py and backend/tests/mcp_server/test_tools_pricing.py (respx: route, method, body, error mapping); update destructive set in backend/tests/mcp_server/test_tool_coverage.py
- [X] T028 [P] [US3] Token policy test: new rows resolve to live routes (existing backend/tests test for TOKEN_ROUTE_SCOPES) and a token can call one write route

## Phase 6: User Story 4 — UI (P2)

- [X] T029 [P] [US4] Types + API: `CataloguePrice` in frontend/src/types (filament type file), `catalogue_prices` on filament type types, `getCataloguePrices` in frontend/src/lib/api (filament types file); `basis`/`catalogue_sources` on cost breakdown types; BOM line type (`spool_id` nullable, `filament_type`)
- [X] T030 [US4] Show current catalogue price (amount, currency, unit/per-kg, variant, source link, observed date) in frontend/src/components/filaments/FilamentTypeRow.tsx and FilamentTypeCard.tsx
- [X] T031 [US4] Mark catalogue lines: "catalogue" badge + filament type label in frontend/src/components/models/BOMEditor.tsx; `basis` badge and catalogue sources list in frontend/src/components/pricing/CostBreakdownPanel.tsx
- [X] T032 [P] [US4] Tests: FilamentTypeCard.test.tsx (price shown), BOMEditor test (spool-less line), CostBreakdownPanel test (catalogue badge + source)

## Phase 7: Polish

- [X] T033 `cd backend && poetry run pytest && poetry run ruff check && poetry run ruff format --check`
- [X] T034 `cd frontend && npm test && npm run lint && npm run typecheck`
- [ ] T035 Apply migration on the local dev DB (backup first) and smoke the quickstart through the API — deferred: needs the branch merged into main first (dev backend runs main); parent session runs /deploy-dev
- [X] T036 Commit on `claude/filament-catalogue-price-62a66e` (`feat: …`, no AI markers)

## Dependencies

Phase 2 → US1 → US2 (needs prices) → US3 (needs routes) ; US4 after US1/US2 schemas. T019/T020 after T013–T018.

## Parallel examples

- T006 ∥ T007; T011 ∥ T012; T019 ∥ T020; T027 ∥ T028; T029 ∥ T032 (tests written against agreed types).

## Implementation strategy

MVP = Phases 2–4 (price + cost). Then MCP (the operator's only route), then UI.
