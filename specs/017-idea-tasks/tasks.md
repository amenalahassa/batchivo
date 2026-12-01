# Tasks: Task backlog on an idea (017)

**Input**: `spec.md`, `plan.md`, `data-model.md`, `contracts/api.md`, `contracts/mcp.md`, `research.md`
**Tests**: mandatory (constitution II).

## Phase 1: Setup

- [X] T001 Confirm the alembic head is `preflight_review_carry_over_v1` (`poetry run alembic heads` in backend/) before writing the migration in backend/alembic/versions/20261130_idea_tasks.py

## Phase 2: Foundational (blocks every story)

- [X] T002 Add `IDEA_TASK_STATUSES` ("open", "in_progress", "done", "dropped"), `IDEA_TASK_STEPS` (intent, adopt, clarify, risk, plan, sketch, animate, concept, design, check, slice, simulate, print, test, learn, render, ship) and the `IdeaTask` model to backend/app/models/idea.py: `title` String(200) not null, `body` Text null, `status` String(12) not null default "open" with CHECK, `step` String(12) null with CHECK "null or in IDEA_TASK_STEPS", `review_item_id` FK preflight_review_items ON DELETE SET NULL indexed, `source_entry_id` FK idea_entries ON DELETE SET NULL unique, `created_by_user_id` FK users ON DELETE SET NULL, `closed_at` timestamptz null, tenant_id FK tenants CASCADE indexed, idea_id FK ideas CASCADE, index (idea_id, status); `Idea.tasks` relationship with cascade delete-orphan + passive_deletes; export in backend/app/models/__init__.py
- [X] T003 Write migration `idea_tasks_v1` (down `preflight_review_carry_over_v1`) creating `idea_tasks` per data-model.md with ENABLE + FORCE RLS and policy `idea_tasks_tenant_isolation` (USING + WITH CHECK), downgrade drops policy and table, in backend/alembic/versions/20261130_idea_tasks.py
- [X] T004 Add schemas `IdeaTaskStatus`, `IdeaTaskStep`, `IdeaTaskFilter` (statuses + "unfinished"), `IdeaTaskCreate` (title 1–200 after strip, body ≤ 20000, step?, status default open, review_item_id?), `IdeaTaskUpdate` (all optional; title null → 422), `IdeaTaskResponse`, `IdeaTaskList` (items, open_count, total) and `IdeaSummary.open_task_count: int = 0` in backend/app/schemas/idea.py
- [X] T005 [P] Model tests: CRUD, cascade on idea delete, SET NULL on review item and entry delete, status/step CHECK, unique source_entry_id, in backend/tests/unit/test_idea_task_model.py

## Phase 3: US1 + US2 — see, tick, add, edit, delete in the app (P1)

**Goal**: the operator manages an idea's tasks on the idea page.
**Independent test**: create an idea, add two tasks, tick one, filter, delete.

- [X] T006 [US1] Implement `IdeaTaskService(db, tenant, user)` in backend/app/services/idea_task_service.py: `list_tasks(idea_id, status_filter, step)` ordered unfinished first then created_at, id; `create`; `update` (closed_at := now when moving into done/dropped from another status, cleared when moving into open/in_progress, unchanged when status unchanged); `delete`; `open_counts(idea_ids) -> dict` in one grouped query; review item check (item's review `idea_id == idea.id` or `model_id == idea.converted_model_id`, else 422 "Review item does not belong to this idea"); 404 "Task not found"; every query filters tenant_id; touches idea.updated_at on writes
- [X] T007 [US1] Fill `open_task_count` in `IdeaService.list_ideas` and `IdeaService.to_detail` via `IdeaTaskService.open_counts` in backend/app/services/idea_service.py
- [X] T008 [US1] Add routes `GET/POST /{idea_id}/tasks`, `PATCH/DELETE /{idea_id}/tasks/{task_id}` (writes `RequireMember`, DELETE 204) in backend/app/api/v1/ideas.py
- [X] T009 [US1] API tests in backend/tests/api/test_ideas_tasks_api.py: list 200 with ordering, filters (status, unfinished, step), open_count/total; create 201; 401 without auth; 403 viewer on writes; 422 empty title, unknown step, unknown status, review item of another idea; 404 unknown idea/task and other tenant's task; status transitions and closed_at (done sets, reopen clears, same status keeps, done→dropped re-stamps); PATCH null clears body/step; delete 204; review item of the idea's converted model accepted; tasks of an archived idea can still be added and edited; idea detail and list carry open_task_count
- [X] T010 [P] [US1] Types `IdeaTask`, `IdeaTaskStatus`, `IdeaTaskStep`, `IDEA_TASK_STEPS`, `IdeaTaskList`, `IdeaTaskCreate`, `IdeaTaskUpdate`, `IdeaSummary.open_task_count` in frontend/src/types/idea.ts
- [X] T011 [US1] API client `listTasks`, `createTask`, `updateTask`, `deleteTask` in frontend/src/lib/api/ideas.ts with tests in frontend/src/lib/api/ideas.test.ts
- [X] T012 [US1] Hooks `ideaKeys.tasks`, `useIdeaTasks`, `useCreateIdeaTask`, `useUpdateIdeaTask`, `useDeleteIdeaTask` (invalidate tasks + idea detail/list) in frontend/src/hooks/useIdeas.ts
- [X] T013 [US1] Component `IdeaTasksPanel` (props ideaId, canWrite) in frontend/src/components/ideas/IdeaTasksPanel.tsx: header "Tâches" + "n ouverte(s)", filter Ouvertes/Toutes (default Ouvertes = unfinished), rows with checkbox (done ⇄ open), title, step badge, "en cours" badge, struck-through dropped/done under Toutes, close date; status select (Ouverte, En cours, Faite, Abandonnée), inline edit of title/body/step, delete; add form (title required with plain error, step select); read-only when canWrite false (disabled checkboxes, no controls)
- [X] T014 [US1] Component tests in frontend/src/components/ideas/IdeaTasksPanel.test.tsx: lists unfinished by default, "Toutes" shows done, tick calls update with done, untick reopens, add with empty title refused, add sends title+step, status select dropped, delete, viewer read-only
- [X] T015 [US1] Mount `IdeaTasksPanel` above the tabs in frontend/src/pages/IdeaDetailPage.tsx, passing `canWrite` unchanged (tasks stay editable on an archived idea, spec edge case)

## Phase 4: US3 — the agent manages the backlog (P1)

**Goal**: MCP tools per contracts/mcp.md.
**Independent test**: add → list(open) → update(done) against a mocked API.

- [X] T016 [US3] Add `list_idea_tasks` (read), `add_idea_task`, `update_idea_task` (write; `clear` list nulls body/step/review_item_id) in backend/app/mcp_server/tools/ideas.py
- [X] T017 [US3] Tests in backend/tests/mcp_server/test_tools_idea_tasks.py: each tool's request path, params and body; only given fields sent; `clear` sends nulls; 404 and 422 messages readable

## Phase 5: US4 — « À faire » notes become tasks (P2)

**Goal**: data step of `idea_tasks_v1`.
**Independent test**: parser unit tests + PostgreSQL migration test.

- [X] T018 [US4] Add pure `parse_todo(body) -> tuple[str, str | None] | None` (research R3) and the data step to backend/alembic/versions/20261130_idea_tasks.py: per tenant `set_config('app.current_tenant_id', tenant, true)` on PostgreSQL, select non-archived entries with a body, parse, insert open tasks with title, step, body = entry body, source_entry_id, created_by = entry author, created_at = entry created_at, skipping entries that already have a task
- [X] T019 [P] [US4] Parser unit tests (load the migration module with importlib) in backend/tests/unit/test_idea_task_migration_parser.py: "À faire (render, après essais) : …" → render; "À faire (ship) : notice + GPSR" → title "notice + GPSR", ship; no parenthesis → no step; unknown word → no step; "a faire" lower/no accent; not a todo → None; empty rest → "À faire"; long title cut to 200
- [X] T020 [US4] PostgreSQL migration test in backend/tests/integration/test_idea_tasks_migration.py: table has RLS forced + 1 policy; todo entries become tasks with step; archived and non-todo entries ignored; entries unchanged; re-running the data step creates no duplicate; downgrade drops the table

## Phase 6: US5 — tasks on the model page (P3)

- [X] T021 [US5] Show `IdeaTasksPanel` for `model.source_idea_id` in frontend/src/components/models/ModelDetail.tsx, with a test in frontend/src/components/models/ModelDetail.test.tsx (panel shows with a source idea, absent without)

## Phase 7: Polish

- [X] T022 Run `poetry run pytest`, `poetry run ruff check`, `poetry run ruff format --check` in backend/ and `npm test`, `npm run lint`, `npm run typecheck` in frontend/; fix failures
- [X] T023 Verify the « À faire » parser on the dev database's real notes, read-only (backend/alembic/versions/20261130_idea_tasks.py `parse_todo` over `idea_entries`): the shoe-rack idea's three notes give render, render, ship with one-sentence titles. The dev database is shared with `main`, which does not have `idea_tasks_v1` yet, so the upgrade itself is run by `/deploy-dev` once this branch is merged (an unknown revision there would break `alembic upgrade` for the other sessions)
- [X] T024 Commit with `feat:` messages, no AI markers or trailers

## Dependencies

Setup → Foundational (T002–T005) → US1/US2 (T006–T015) → US3 (T016–T017, needs routes) ; US4
(T018–T020) needs only T003; US5 (T021) needs T013. Polish last.

## Parallel examples

- T005, T010, T019 in parallel after T002–T004.
- US3 and US4 in parallel once T008 is done.

## Implementation strategy

MVP = Phases 1–3 (panel + API). Then MCP (US3), migration data (US4), model page (US5).

## Phase 8: Convergence

- [X] T025 Add the `Idea.tasks` relationship (`cascade="all, delete-orphan"`, `passive_deletes=True`, ordered by created_at) in backend/app/models/idea.py, with a model test that tasks load through it in backend/tests/unit/test_idea_models.py per plan: Design/Backend (partial)
- [X] T026 Guard the step and status lists: a test asserting `IdeaTaskStep`/`IdeaTaskStatus` in backend/app/schemas/idea.py and `TaskStep`/`TaskStatus` in backend/app/mcp_server/tools/ideas.py equal `IDEA_TASK_STEPS`/`IDEA_TASK_STATUSES`, in backend/tests/unit/test_idea_task_lists.py per plan: Constitution III (contradicts)
