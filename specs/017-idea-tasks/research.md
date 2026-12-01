# Research: Task backlog on an idea (017)

## R1 — A table of its own, not an entry kind

- **Decision**: new table `idea_tasks`.
- **Rationale**: a task has a status, a close time, a step and a link; entries are an append-only
  timeline whose kinds share a body. Adding `kind='task'` would push status columns onto every
  entry and mix closed work into the timeline.
- **Alternatives**: entry kind `task` with a JSON payload (rejected: no constraint on status, hard
  to filter and count).

## R2 — Migrating « À faire » entries under forced RLS

- **Decision**: the migration loops over `tenants`, runs
  `SELECT set_config('app.current_tenant_id', :tenant, true)` (PostgreSQL only), then reads that
  tenant's non-archived entries whose body matches `^\s*[ÀàAa]\s*faire\b`, parses them in Python
  and inserts tasks with `source_entry_id`. Rows whose `source_entry_id` already has a task are
  skipped; a partial unique index on `source_entry_id` backs this.
- **Rationale**: `idea_entries` has FORCE RLS, so the migration owner sees nothing without the
  setting; per-tenant setting works whether or not the role bypasses RLS.
- **Alternatives**: a single `INSERT … SELECT` with SQL regex (rejected: step parsing and title
  extraction are clearer and testable in Python; SQLite has no regex).

## R3 — Parser rules

- Prefix `À faire` (any case, with or without accent), optional `( … )`, optional separator
  `:`/`-`/`–`/`—`.
- Step = first comma-separated word of the parenthesis, lower-cased, kept only if in
  `IDEA_TASK_STEPS`.
- Title = first sentence (up to `.`, `;`, `!` or `?` followed by a space) of the first non-empty
  line after the prefix, whitespace collapsed, first letter capitalised, at most 200 characters
  cut on a word with "…"; when empty, "À faire". Checked against the three real « À faire »
  notes of the dev database (shoe-rack idea): render, render, ship with one-sentence titles.
- Body = the whole entry body. `created_at` and author = the entry's.
- The parser is a pure function `parse_todo(body) -> (title, step) | None` in the migration
  module; unit-tested by loading the module with `importlib`.

## R4 — Closed time

- **Decision**: server-side rule — status changes into `done`/`dropped` from any other status set
  `closed_at = now`; into `open`/`in_progress` clear it; unchanged status leaves it.

## R5 — Review item link scope

- **Decision**: the item's review must belong to the idea (`idea_id`) or to the model converted
  from it (`model_id == idea.converted_model_id`). The spec's FR-005 "review of the same idea"
  covers reviews made after conversion on the idea's model.
- FK `ON DELETE SET NULL` keeps the task when the item goes.

## R6 — Model page

- **Decision**: no new endpoint; the model already carries `source_idea_id`, the panel calls the
  idea's task routes. Ticking from the model page edits the idea's task.

## R7 — Clearing optional fields over MCP

- **Decision**: `update_idea_task` takes `clear: list["body" | "step" | "review_item_id"]`; those
  fields are sent as `null`. Other `None` arguments are omitted (PATCH semantics on
  `model_fields_set`).
