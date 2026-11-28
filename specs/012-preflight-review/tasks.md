# Tasks: Preflight visual review (012)

Legend: [P] parallelisable. Paths from repo root.

## Phase 1 — Backend foundation
- [x] T001 Models `backend/app/models/preflight_review.py` (7 tables, checks, uniques) + `models/__init__.py`
- [x] T002 Migration `backend/alembic/versions/20261127_preflight_review.py` (`preflight_review_v1` after `preflight_v1`): tables, RLS + FORCE + policy, events immutability trigger; downgrade drops them
- [x] T003 `image_storage.py`: owner type `preflight_reviews`, `save_file` / `get_file` (any bytes, size cap), unit tests
- [x] T004 Schemas `backend/app/schemas/preflight_review.py` (PartIn, ItemIn, AnchorIn, responses, validators)
- [x] T005 Slice reader `backend/app/services/preflight_review_slices.py` + unit tests on a synthetic .gcode.3mf
- [x] T006 Service `backend/app/services/preflight_review_service.py`: create/list/get/patch/delete, parts, files, slice files → plates, items + anchors (key resolution, object check, numbering), replies, decisions (event + status), feedback since; source app/agent
- [x] T007 Routes `backend/app/api/v1/preflight_reviews.py` + `main.py`; token policy rows (decision and delete JWT-only); `NOT_PRICING_MODULES` + role-guard registry
- [x] T008 Tests: models/constraints (unit), API 201/200/401/422/404/409 per endpoint, viewer role 403, tenant isolation 404, PostgreSQL RLS + migration suites

## Phase 2 — Agent
- [x] T009 MCP group `backend/app/mcp_server/tools/preflight_reviews.py` (8 tools, publish orchestration) + `client.put_upload` if needed + `tools/__init__.py`
- [x] T010 Tests `backend/tests/mcp_server/test_tools_preflight_reviews.py`
- [x] T011 Import script `backend/scripts/import_preflight_review.py` reusing the publish function; manifest `specs/012-preflight-review/demo/porte-sac-v3.review.json`

## Phase 3 — Frontend
- [x] T012 [P] Types, API client, hooks
- [x] T013 [P] `reviewText.ts` (French), `reviewLogic.ts` (counts, filters, anchor lookups, footprint) + tests
- [x] T014 ItemCard, ItemThread (reply, accept, reject with reason, reopen, history), ItemsPanel (grouped, counters, filter by part/plate) + tests
- [x] T015 AssemblyView `components/viewer/ReviewAssemblyView.tsx`, lazy-loaded (meshes via the 004 worker, highlight, pins), PartsList
- [x] T016 SliceView: plate cards (image, time, g, supports, warnings), PlateToolpath `components/viewer/ReviewPlateView.tsx`, lazy-loaded (layer slider, object footprints, pins)
- [x] T017 ReviewPage (tabs "Modèle 3D" / "Tranchage" / "Rapport"), ReviewsList, routes in `App.tsx`, link on idea page + tests

## Phase 4 — Real case and verification
- [x] T018 Import porte-sac v3 into the local shop (backend :8001), attach to idea 83969e9e
- [x] T019 Walk through in the app with a local test account: pins on units, plates, reply/accept/reject; read back via MCP feedback
- [x] T020 Gates: `poetry run pytest` (relevant suites + full), `ruff check`, `ruff format --check`; `npm test`, `npm run lint`, `npm run typecheck`; docs page `docs-site/docs/preflight-review.md`
