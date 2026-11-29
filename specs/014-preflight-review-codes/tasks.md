# Tasks: Names and codes in the Preflight review (014)

- [x] T001 Model columns (review model code/name/submodels; part code/name/submodel_code/bodies) + migration `preflight_review_codes_v1` with partial unique index, downgrade
- [x] T002 Schemas: code patterns, CodesIn, PartIn/Review* fields, responses
- [x] T003 Service: create with codes, `apply_codes` (validate keys, patterns, model prefix, uniqueness), responses
- [x] T004 Route `PUT /{id}/codes` + token policy; API tests (200/401/403/404/422), idempotence, feedback as typed
- [x] T005 Migration test (up keeps rows, unique index, down)
- [x] T006 MCP `update_preflight_review_codes` (YAML/JSON) + publish `codes`/`codes_path`; tests; import script docstring
- [x] T007 Frontend types, API, `reviewCodes.ts` + tests
- [x] T008 `CodeText`, ItemCard links + tests
- [x] T009 ReviewPage: code field, focus (highlight, narrowed list), parts grouped by sub-model; AssemblyView hover/labels/highlightKeys; plate codes; placeLabel + tests
- [x] T010 Walkthrough with the real codes.yaml on a test review; agent read-back
- [x] T011 Gates (pytest full, ruff, vitest, eslint, tsc); docs section
