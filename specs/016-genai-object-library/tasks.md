# Tasks: GenAI Object Library

**Input**: [plan.md](plan.md), [spec.md](spec.md), [data-model.md](data-model.md), [contracts/library-api.md](contracts/library-api.md), [research.md](research.md)
**Tests**: required (constitution II).

## Phase 1: Setup

- [X] T001 Confirm Alembic head is `preflight_review_comments_v1` and record it as `down_revision` in backend/alembic/versions/20261129_genai_library.py

## Phase 2: Foundational

- [X] T002 Create `GenAILibraryItem` in backend/app/models/genai_library.py: `tenant_id` FK tenants CASCADE indexed; `asset_id` FK genai_assets CASCADE; `cutout_asset_id` FK genai_assets SET NULL nullable; `name` String(120); `description` Text nullable; `tags` JSON/JSONB list; `tags_index` Text default `""`; `created_by_user_id` FK users SET NULL; unique `uq_genai_library_items_asset (tenant_id, asset_id)`; check `ck_genai_library_items_cutout (cutout_asset_id IS NULL OR cutout_asset_id <> asset_id)`; index `ix_genai_library_items_tenant_created`; joined `asset`/`cutout` relationships; export from backend/app/models/__init__.py
- [X] T003 Migration `genai_library_v1` in backend/alembic/versions/20261129_genai_library.py: create the table, constraints and indexes; on PostgreSQL ENABLE + FORCE RLS and policy `genai_library_items_tenant_isolation` like 20261124_genai.py; downgrade drops policy then table
- [X] T004 [P] Model constraint tests (unique per tenant, cut-out ≠ photo, cascade on photo delete and on deleting the photo's generation job, SET NULL on cut-out delete) in backend/tests/genai/test_library_model.py
- [X] T005 [P] Migration test (upgrade creates table + RLS policy on PostgreSQL, downgrade removes it) in backend/tests/integration/test_genai_library_migration.py
- [X] T006 Make `GenAIService._asset_shows_real_item` public as `asset_shows_real_item` (keep callers) in backend/app/services/genai/service.py
- [X] T007 Add `AlreadyInLibrary` (409, code `already_in_library`) to backend/app/services/genai/errors.py

## Phase 3: User Story 1 — Name a picture and keep it in the library (P1)

**Independent test**: add an output with name, tags and cut-out; read it back with provenance.

- [X] T008 [US1] `LibraryService` in backend/app/services/genai/library.py: `normalize_tags` ("≤ 20, each 1–40, lowercase, trimmed, unique, no `|`"), `create(asset_id, name, description, tags, cutout_asset_id, ai_generated)` (tenant-scoped asset lookup → NotFound; mesh → WrongKind; cut-out equal → InputInvalid; duplicate → AlreadyInLibrary naming the entry; upload with ai_generated → set asset `ai_generated=True, shows_real_item=False` one-way), `get`, `update` (explicit null clears cut-out), `delete` (files kept), `provenance(items)` loading jobs of the page in one query
- [X] T009 [US1] Schemas `LibraryItemCreate` (extra forbid, name 1–120 stripped non-blank, description ≤ 2000), `LibraryItemUpdate`, `LibraryItemResponse`, `LibraryItemList` in backend/app/schemas/genai.py
- [X] T010 [US1] Routes POST `/library` (201), GET `/library/{item_id}`, PATCH `/library/{item_id}`, DELETE `/library/{item_id}` (204) with `RequireMember` on writes in backend/app/api/v1/genai.py
- [X] T011 [US1] Token scopes: `create_library_item`/`update_library_item` → `genai`, `get_library_item` → `read` in backend/app/auth/api_token_policy.py
- [X] T012 [P] [US1] Service tests (tag normalisation and limits, provenance of output vs upload vs declared-AI upload, one-way flag, cut-out rules, duplicate) in backend/tests/genai/test_library_service.py
- [X] T013 [P] [US1] API tests: 201 create from output and from upload, 401 signed out, 422 blank name / mesh / cut-out = photo / extra field, 404 unknown and other-tenant asset or cut-out, 409 duplicate, 403 viewer, PATCH 200/404/422, DELETE 204/404 and files kept in backend/tests/genai/test_library_api.py

## Phase 4: User Story 2 — Find an object (P1)

**Independent test**: four entries; `q=chalk` and `tag=climbing` return only matches with total.

- [X] T014 [US2] `LibraryService.list(q, tag, skip, limit)`: newest first, ILIKE on name/description/tags_index, tag filter `tags_index LIKE '%|tag|%'` with `tag` trimmed and lowercased like stored tags, total count in backend/app/services/genai/library.py
- [X] T015 [US2] Route GET `/library` (`limit` 1–100) + token scope `list_library_items` → `read` in backend/app/api/v1/genai.py and backend/app/auth/api_token_policy.py
- [X] T016 [P] [US2] API tests: 200 list/search/tag/paging, 401, 422 bad limit, viewer allowed, other tenant's entries never listed and GET of one → 404 in backend/tests/genai/test_library_api.py

## Phase 5: User Story 3 — Pick a library object as input (P2)

**Independent test**: GenerateDialog → Library → pick cut-out → job inputs name it.

- [X] T017 [P] [US3] Types `LibraryItem`, `LibraryItemList`, `LibraryItemCreate`, `LibraryListParams` in frontend/src/types/genai.ts; API `listLibrary`, `getLibraryItem`, `addToLibrary`, `updateLibraryItem`, `removeLibraryItem` in frontend/src/lib/api/genai.ts
- [X] T018 [US3] Hooks `useLibrary(params)`, `useAddToLibrary()` in frontend/src/hooks/useGenAI.ts
- [X] T019 [US3] `LibraryPicker` (dialog: search box, tag chips, grid of thumbnails, "Photo"/"Cut-out" choice, onPick(InputCandidate)) in frontend/src/components/genai/LibraryPicker.tsx
- [X] T020 [US3] Wire a "Library" tile next to "Upload" in the input grid of frontend/src/components/genai/GenerateDialog.tsx; picked objects join candidates and selection like uploads
- [X] T021 [US3] `SaveToLibrary` (name, tags; members only via `useGenAIRoles`) on image results in `ResultCard` in frontend/src/components/genai/SaveToLibrary.tsx and GenerateDialog.tsx
- [X] T022 [P] [US3] Tests: picker lists/searches/picks photo or cut-out in frontend/src/components/genai/LibraryPicker.test.tsx; SaveToLibrary posts the body in frontend/src/components/genai/SaveToLibrary.test.tsx; GenerateDialog sends a picked library asset in frontend/src/components/genai/GenerateDialog.test.tsx

## Phase 6: User Story 4 — Agent lists and adds (P2)

- [X] T023 [US4] MCP tools `list_library_objects` (read) and `add_library_object` (genai; asset_id xor file_path; cutout_asset_id xor cutout_file_path; uploads files first) in backend/app/mcp_server/tools/genai.py
- [X] T024 [P] [US4] Tool tests (scopes, list params, add by id, add by file uploads then posts, both/neither ids → error, API 409 reaches the agent) in backend/tests/mcp_server/test_tools_genai.py

## Phase 7: Polish & seed

- [X] T025 Seed script reading assets.yaml and calling the API (skips 409) in backend/scripts/seed_genai_library.py, with a test of its parsing in backend/tests/genai/test_seed_library_script.py
- [ ] T026 Run gates: `poetry run pytest`, `ruff check`, `ruff format --check`; frontend `npm test`, `npm run lint`, `npm run typecheck`
- [ ] T027 Apply migration on the local dev DB and add the 4 seed objects to the operator's library via the MCP tool or seed script; verify with `list_library_objects` (SC-003)

## Dependencies

Phase 2 blocks all. US1 → US2 (list shares service). US3 and US4 need the API (US1+US2). T025/T027 need US4 or the API.

## Parallel examples

- T004, T005 together after T002/T003. T012, T013 together after T010. T017 alongside backend US2. T024 alongside T019–T022.

## Strategy

MVP = Phases 1–4 (API). Then US4 (agent seeding) and US3 (UI), then seed.
