# Data model: Task backlog on an idea (017)

## `idea_tasks` (new, migration `idea_tasks_v1` after `preflight_review_carry_over_v1`)

| Column | Type | Rules |
|--------|------|-------|
| id | UUID PK | |
| tenant_id | UUID FK tenants ON DELETE CASCADE, indexed | RLS key |
| idea_id | UUID FK ideas ON DELETE CASCADE | |
| title | String(200) not null | 1–200 chars after strip |
| body | Text null | ≤ 20000 chars |
| status | String(12) not null default `open` | CHECK in (open, in_progress, done, dropped) |
| step | String(12) null | CHECK null or in IDEA_TASK_STEPS |
| review_item_id | UUID FK preflight_review_items ON DELETE SET NULL, null, indexed | same idea / converted model |
| source_entry_id | UUID FK idea_entries ON DELETE SET NULL, null | unique where not null (migration idempotence) |
| created_by_user_id | UUID FK users ON DELETE SET NULL, null | |
| closed_at | timestamptz null | set on done/dropped, cleared on open/in_progress |
| created_at, updated_at | timestamptz not null default now() | |

Indexes: `ix_idea_tasks_tenant_id`, `ix_idea_tasks_idea_status (idea_id, status)`,
`ix_idea_tasks_review_item_id`, unique `uq_idea_tasks_source_entry (source_entry_id)`.
RLS: ENABLE + FORCE, policy `idea_tasks_tenant_isolation` (USING + WITH CHECK on
`app.current_tenant_id`).

`IDEA_TASK_STEPS` = intent, adopt, clarify, risk, plan, sketch, animate, concept, design, check,
slice, simulate, print, test, learn, render, ship.

## State transitions

```text
open ⇄ in_progress
open | in_progress → done | dropped      (closed_at := now)
done | dropped → open | in_progress      (closed_at := null)
done ⇄ dropped                           (closed_at := now)
```

## Ordering

Unfinished (open, in_progress) first, then done/dropped; within each, `created_at`, then `id`.

## Derived

`IdeaSummary.open_task_count` = count of the idea's tasks in (open, in_progress); computed per
read.
