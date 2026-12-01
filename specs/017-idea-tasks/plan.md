# Implementation Plan: Task backlog on an idea (017)

**Spec**: `spec.md` · builds on 007 (ideas), 010 (MCP), 012 (preflight review items)
**Artifacts**: `research.md`, `data-model.md`, `contracts/api.md`, `contracts/mcp.md`, `quickstart.md`

## Summary

A new tenant-scoped table `idea_tasks` (one row per task of an idea), a service
`IdeaTaskService`, four routes under `/api/v1/ideas/{idea_id}/tasks`, an unfinished-task count on
every idea response, three MCP tools (`add_idea_task`, `list_idea_tasks`, `update_idea_task`), a
`IdeaTasksPanel` shown on the idea page and on the page of a model made from an idea, and one
migration `idea_tasks_v1` that creates the table with forced RLS and turns « À faire » entries into
open tasks.

## Technical Context

**Language/Version**: Python 3.12 (backend), TypeScript 5.9 / React 19 (frontend)
**Primary Dependencies**: FastAPI, SQLAlchemy 2 async, Alembic, Pydantic v2; TanStack Query, shadcn/ui
**Storage**: PostgreSQL 16 with RLS (SQLite in unit tests)
**Testing**: pytest (+ PostgreSQL migration suite when `DATABASE_URL` is PostgreSQL), Vitest
**Target Platform**: Batchivo API + SPA, local MCP server (stdio) calling the API
**Project Type**: web application (backend + frontend) + MCP server inside the backend package
**Performance Goals**: an idea holds tens of tasks; list in one query; counts for a page of ideas
in one grouped query
**Constraints**: migration must keep every entry untouched and be safe to re-run (no duplicate)
**Scale/Scope**: one table, 4 endpoints, 3 MCP tools, 1 panel

## Constitution Check

| Principle | Status |
|-----------|--------|
| I. Multi-tenant isolation | `idea_tasks.tenant_id` FK + ENABLE/FORCE RLS policy; routes use `CurrentTenant` + `TenantDB`; every query filters `tenant_id`. The migration's data step sets `app.current_tenant_id` per tenant before reading entries and writing tasks. |
| II. Tests | API: 200/201, 401, 403 viewer, 422, 404 for each route; service rules; parser unit tests; PostgreSQL migration test (table, RLS, data step, re-run); MCP tool tests; Vitest panel + API tests. |
| III. One implementation | Status/closed-time rules live only in `IdeaTaskService`. The « À faire » parser lives only in the migration module (the app never parses notes at runtime). The step list is defined once per side (`IDEA_TASK_STEPS` in `app/models/idea.py`, mirrored as a TS union in `types/idea.ts`, as for other enums). |
| IV. Money | n/a |
| V. Derived figures | `open_task_count` is computed on read, never stored. |
| VI. History | `closed_at` is set by the server at the transition; migrated tasks keep the entry's `created_at`. |
| VII. Pipeline | Commits `feat:` / `test:` / `docs:`, no AI markers or trailers; nothing deployed by hand. |

Post-design re-check: no violation.

## Design

### Backend

- `app/models/idea.py`: `IdeaTask` model + `IDEA_TASK_STATUSES`, `IDEA_TASK_STEPS`; `Idea.tasks`
  relationship (`cascade="all, delete-orphan"`, `passive_deletes=True`).
- `app/schemas/idea.py`: `IdeaTaskStatus`, `IdeaTaskStep` literals; `IdeaTaskCreate`,
  `IdeaTaskUpdate`, `IdeaTaskResponse`, `IdeaTaskList`; `IdeaSummary.open_task_count: int = 0`.
- `app/services/idea_task_service.py`: `IdeaTaskService(db, tenant, user)` with `list_tasks`,
  `create`, `update`, `delete`, `open_counts(idea_ids)`; reuses `IdeaService.get_idea` for 404.
  Review item check: the item's review has `idea_id == idea.id`, or `model_id` equal to the idea's
  converted model; else 422.
- `IdeaService._summary_fields` takes the count; `list_ideas` and `to_detail` fetch counts with
  `IdeaTaskService.open_counts`.
- `app/api/v1/ideas.py`: routes `GET/POST /{idea_id}/tasks`, `PATCH/DELETE /{idea_id}/tasks/{task_id}`;
  writes need `RequireMember`.
- Migration `alembic/versions/20261130_idea_tasks.py`, revision `idea_tasks_v1`, down
  `preflight_review_carry_over_v1`.

### MCP

`app/mcp_server/tools/ideas.py`: `add_idea_task`, `list_idea_tasks` (read), `update_idea_task`
(with `clear` list for nulling body/step/review item). See `contracts/mcp.md`.

### Frontend

- `src/types/idea.ts`: `IdeaTask`, `IdeaTaskStatus`, `IdeaTaskStep`, `IDEA_TASK_STEPS`,
  `IdeaSummary.open_task_count`.
- `src/lib/api/ideas.ts`: `listTasks`, `createTask`, `updateTask`, `deleteTask`.
- `src/hooks/useIdeas.ts`: `ideaKeys.tasks`, `useIdeaTasks`, `useCreateIdeaTask`,
  `useUpdateIdeaTask`, `useDeleteIdeaTask` (invalidate tasks + idea detail/list for the count).
- `src/components/ideas/IdeaTasksPanel.tsx`: card "Tâches (n ouvertes)", filter Ouvertes/Toutes,
  rows with checkbox, title, step badge, status select (en cours / abandonnée), edit inline,
  delete; add form (title, step). Read-only when `canWrite` is false.
- `src/pages/IdeaDetailPage.tsx`: panel above the tabs. `src/components/models/ModelDetail.tsx`:
  panel when `model.source_idea_id` is set.

## Project Structure

### Documentation (this feature)

```text
specs/017-idea-tasks/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md, tasks.md
├── contracts/api.md, contracts/mcp.md
└── checklists/requirements.md
```

### Source Code (repository root)

```text
backend/
├── alembic/versions/20261130_idea_tasks.py
├── app/models/idea.py                      (IdeaTask)
├── app/schemas/idea.py                     (task schemas, open_task_count)
├── app/services/idea_task_service.py       (new)
├── app/services/idea_service.py            (counts)
├── app/api/v1/ideas.py                     (routes)
├── app/mcp_server/tools/ideas.py           (3 tools)
└── tests/
    ├── api/test_ideas_tasks_api.py
    ├── unit/test_idea_task_migration_parser.py
    ├── integration/test_idea_tasks_migration.py
    └── mcp_server/test_tools_idea_tasks.py
frontend/src/
├── types/idea.ts, lib/api/ideas.ts, hooks/useIdeas.ts
├── components/ideas/IdeaTasksPanel.tsx (+ .test.tsx)
├── pages/IdeaDetailPage.tsx
└── components/models/ModelDetail.tsx
```

**Structure Decision**: existing web-application layout; the feature extends the ideas module.

## Complexity Tracking

None.
