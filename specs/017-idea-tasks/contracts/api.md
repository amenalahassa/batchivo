# API contract: idea tasks (017)

All routes need a signed-in user of the tenant (401 otherwise). Writes need member or above (403
for a viewer). Unknown idea or task of the tenant → 404 (`Idea not found` / `Task not found`).

## IdeaTaskResponse

```json
{
  "id": "uuid", "idea_id": "uuid",
  "title": "Rendus de vente", "body": "…" ,
  "status": "open | in_progress | done | dropped",
  "step": "render | null",
  "review_item_id": "uuid | null",
  "source_entry_id": "uuid | null",
  "created_by": {"id": "uuid", "name": "…"} ,
  "created_at": "…", "updated_at": "…", "closed_at": "… | null"
}
```

## GET /api/v1/ideas/{idea_id}/tasks

Query: `status` = open | in_progress | done | dropped | unfinished (optional, default all);
`step` (optional, one of the steps; unknown → 422).
200 → `{"items": [IdeaTaskResponse], "open_count": 2, "total": 5}` (`open_count` and `total`
ignore the filters).

## POST /api/v1/ideas/{idea_id}/tasks → 201 IdeaTaskResponse

Body: `title` (required, 1–200 after strip), `body?` (≤ 20000), `step?`, `status?` (default open),
`review_item_id?`. 422 on empty title, unknown step/status, review item outside the idea.

## PATCH /api/v1/ideas/{idea_id}/tasks/{task_id} → 200 IdeaTaskResponse

Any of `title`, `body`, `step`, `status`, `review_item_id`; `null` clears `body`, `step`,
`review_item_id`; `title: null` → 422. Status transitions per `data-model.md`.

## DELETE /api/v1/ideas/{idea_id}/tasks/{task_id} → 204

## Idea responses

`IdeaSummary` / `IdeaDetail` gain `open_task_count: int`.
