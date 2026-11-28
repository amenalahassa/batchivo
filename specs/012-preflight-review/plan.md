# Implementation Plan: Preflight visual review

**Branch**: `main` | **Date**: 2026-11-27 | **Spec**: [spec.md](spec.md)

## Summary

A new tenant-scoped aggregate, the **Preflight review**, holds one analysis of a design: its
meshes (print units or parts), its sliced files and their plates, and its items (findings,
suggestions, questions) with anchors on parts and plates. Every reply and decision is an immutable
event. The FastAPI API serves it to a new French review page (3D view built on the spec 004
viewer, sliced view with plate images and toolpaths), and new MCP tools let the Preflight agent
publish a review from local files in one call and read the operator's decisions back. The
porte-sac v3 is imported with the same publishing code from a committed manifest.

## Technical Context

**Language/Version**: Python 3.12 (backend), TypeScript 5.9 / React 19 (frontend)
**Primary Dependencies**: FastAPI, SQLAlchemy 2 async, Alembic, Pydantic v2; React Three Fiber +
drei (already used by `components/viewer`), fflate (already used by the parse worker), TanStack
Query/Router, shadcn/ui
**Storage**: PostgreSQL (7 new tables, RLS); files through `services/image_storage.py`
(owner type `preflight_reviews`, local or S3)
**Testing**: pytest (+ PostgreSQL-only RLS/migration suites), vitest
**Target Platform**: k3s web app; local dev on backend :8001
**Constraints**: tenant_id + RLS everywhere; deny-by-default token policy; no change to existing
routes; event history immutable (trigger)
**Scale/Scope**: a review holds tens of parts, tens of plates, up to a few hundred items

## Constitution Check

| Principle | How this plan complies |
|---|---|
| I. Multi-tenant isolation | Every table has `tenant_id`, RLS policy + FORCE; routes use `CurrentTenant` + `TenantDB`; service filters by tenant too. RLS test added. |
| II. Tests | API tests 200/201, 401, 422, 404 per endpoint; service/parser unit tests; migration + RLS suites; vitest for logic and panels; MCP tool tests. |
| III. One implementation | Slicer figures are read once, by `preflight_review_slices.read_sliced_file`; the frontend shows them, never recomputes. Mesh/G-code parsing reuses spec 004's worker. |
| IV. Money exact | No money. Times (s) are ints, weights/geometry floats (measured readings, not prices); listed in `NOT_PRICING_MODULES`. |
| V. Derived figures | Plate figures are a reading of an immutable uploaded file, stored with it; the file cannot be replaced, so the reading cannot go stale. |
| VI. History immutable | `preflight_review_events` guarded by an immutability trigger; a decision is a new event, the item's current status is the latest decision. |

## Project Structure

```text
specs/012-preflight-review/
├── spec.md  plan.md  data-model.md  tasks.md  quickstart.md
├── contracts/api.md  contracts/mcp-tools.md
└── demo/porte-sac-v3.review.json      # manifest of the first real review

backend/
├── alembic/versions/20261127_preflight_review.py     # preflight_review_v1 (after preflight_v1)
├── app/models/preflight_review.py                    # 7 models
├── app/schemas/preflight_review.py
├── app/services/preflight_review_service.py          # CRUD, anchors, events, files
├── app/services/preflight_review_slices.py           # reads a Bambu .gcode.3mf
├── app/services/image_storage.py                     # + save_file/get_file, owner type
├── app/api/v1/preflight_reviews.py
├── app/auth/api_token_policy.py                      # + rows
├── app/mcp_server/tools/preflight_reviews.py         # + publish orchestration
├── app/mcp_server/client.py                          # + upload with field name / put
├── scripts/import_preflight_review.py                # manifest → API (same code as MCP)
└── tests/ (unit, integration, mcp_server)

frontend/src/
├── types/preflightReview.ts  lib/api/preflightReviews.ts  hooks/usePreflightReviews.ts
├── components/preflight-review/
│   ├── reviewText.ts  reviewLogic.ts                 # French labels, pure helpers
│   ├── SliceView.tsx (plate list; toolpaths loaded lazily)
│   ├── ItemCard.tsx (with its thread)  ItemsPanel.tsx
│   └── ReviewPage.tsx  ReviewsList.tsx
├── components/viewer/ReviewAssemblyView.tsx  ReviewPlateView.tsx
│       # three.js stays in the viewer's lazy chunk (spec 004 guard test)
├── pages/PreflightReview*.tsx (thin) + routes in App.tsx
└── link from the idea page
```

## Design decisions

1. **Publishing in steps, orchestrated by the MCP tool.** Plates only exist once a sliced file is
   uploaded and read, so the API takes: create review (+ part definitions) → upload each part
   mesh → upload each sliced file (plates read from it) → add items with anchors by part key /
   plate key. `publish_preflight_review` runs the four steps from a manifest of local paths; the
   import script calls the same function.
2. **Keys, not ids, for the agent.** Parts and sliced files have a key unique in the review
   (`unit_00`, `2_cadre_supports`); a plate's key is `<file key>#<n>`. Anchors name keys.
3. **Status = latest decision.** The item row carries `status`, `status_at`, `status_by_user_id`
   for display and filtering; each change also writes an immutable `decision` event (from/to).
   Both are written in the same transaction by the service only.
4. **Source app/agent.** An event made through an API token (`request.state.api_token`) is
   `agent`, otherwise `app`. The author is always the token's or session's user.
5. **Plate reading.** From the `.gcode.3mf`: `Metadata/slice_info.config` (per plate: prediction
   s, weight g, support_used, warnings), `Metadata/plate_N.json` (objects: name + bbox on the
   bed), `Metadata/plate_N.png` (image, stored through `save_image`), and the G-code header
   (`total layer number`, `max_z_height`). Anything missing is left empty, never guessed.
6. **3D view.** Parts placed in the assembly are drawn together in their own coordinates; a
   standalone part (joint pair) is drawn alone. Selected item → its parts at full colour, others
   faded; pins via drei `Html`. Meshes parsed by the spec 004 worker.
7. **Sliced view.** Plate cards (image, time, grams, supports, warnings). The open plate loads its
   sliced file and parses plate N in the worker; object anchors draw the object's footprint
   rectangle on the bed; layer anchors set the slider.

## Complexity Tracking

None: no principle is bent.
