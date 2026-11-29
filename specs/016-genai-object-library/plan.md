# Implementation Plan: GenAI Object Library

**Branch**: `016-genai-object-library` | **Date**: 2026-11-29 | **Spec**: [spec.md](spec.md)

## Summary

A tenant-scoped table `genai_library_items` names, describes and tags one stored image of the
genai layer (`genai_assets`, spec 008) and optionally links its cut-out. A `LibraryService`
under `app/services/genai/` validates, creates, lists/searches, edits and removes entries;
provenance (`ai_generated`, `shows_real_item`, source job) is read from the assets and their job
through the existing `GenAIService` rule, never copied. Thin routes under `/api/v1/genai/library`,
two MCP tools (`list_library_objects`, `add_library_object`), a library picker and a "Save to
library" action in the shared `GenerateDialog`, and a one-off seed of the four objects.

## Technical Context

**Language/Version**: Python 3.12 (backend), TypeScript 5.9 (frontend)
**Primary Dependencies**: FastAPI, SQLAlchemy 2.0 async, Alembic, Pydantic v2; React 19, TanStack Query, shadcn/ui; MCP server (spec 010)
**Storage**: PostgreSQL (RLS); SQLite in the default unit-test run
**Testing**: pytest (+ respx for MCP), Vitest + Testing Library
**Target Platform**: k3s cluster and single-tenant VPS
**Project Type**: web application (backend + frontend) + MCP server
**Performance Goals**: list/search of a few hundred entries per tenant in one indexed query
**Constraints**: no change to how jobs resolve inputs (`{"type": "asset"}` stays the reference); provenance never duplicated
**Scale/Scope**: 1 table, 5 endpoints, 2 MCP tools, 1 picker component, 1 seed run

## Constitution Check

| Principle | Status |
|-----------|--------|
| I. Multi-tenant isolation | `tenant_id` + RLS policy (`FORCE`) in the migration; routes use `CurrentTenant` + `TenantDB`; service filters `tenant_id` too; asset/cut-out ids resolved within the tenant. PASS |
| II. Tests | Endpoint tests 201/200/204, 401, 422, 404, 403 (viewer), cross-tenant; model constraints; service rules; MCP tools; picker component tests; migration test. PASS |
| III. One implementation | `shows_real_item` reuses `GenAIService._asset_shows_real_item` (made public as `asset_shows_real_item`); tag normalisation lives once in the service. PASS |
| IV. Money | No money involved. PASS |
| V. Derived figures | Provenance computed on read, nothing cached; `tags_index` is rewritten by the only writer (service) in the same flush as `tags`. PASS |
| VI. Provenance visible | Entry response carries `ai_generated`, `shows_real_item`, `source_job_id`, `source_capability`; an upload's AI declaration is one-way (can be set, never cleared). PASS |
| VII. Pipeline | Commits `feat: ...` without AI markers; no manual deploy. PASS |

Post-design re-check: unchanged, PASS.

## Project Structure

### Documentation (this feature)

```text
specs/016-genai-object-library/
├── plan.md  research.md  data-model.md  quickstart.md
├── contracts/library-api.md
└── tasks.md
```

### Source Code

```text
backend/
├── alembic/versions/20261129_genai_library.py
├── app/models/genai_library.py            # GenAILibraryItem
├── app/schemas/genai.py                   # Library* schemas (added)
├── app/services/genai/library.py          # LibraryService
├── app/services/genai/service.py          # asset_shows_real_item made public
├── app/api/v1/genai.py                    # /library routes
├── app/auth/api_token_policy.py           # token scopes for the routes
├── app/mcp_server/tools/genai.py          # list_library_objects, add_library_object
├── scripts/seed_genai_library.py          # one-off seed from assets.yaml
└── tests/genai/test_library_*.py, tests/mcp_server/test_tools_genai.py, tests/integration/test_genai_library_migration.py
frontend/src/
├── types/genai.ts  lib/api/genai.ts  hooks/useGenAI.ts
└── components/genai/LibraryPicker.tsx (+ test), SaveToLibrary.tsx (+ test), GenerateDialog.tsx
```

**Structure Decision**: extend the existing genai backend package and the shared `GenerateDialog`
(already used by idea, model and product screens), so one picker covers all three targets.

## Complexity Tracking

None.
