# MCP contract: idea tasks (017)

Group: `app/mcp_server/tools/ideas.py`. Errors come back as the API's readable message
(404 not found, 422 field errors, 403 missing scope).

| Tool | Scope | Arguments | Calls |
|------|-------|-----------|-------|
| `list_idea_tasks` | read | `idea_id`, `status?` (open, in_progress, done, dropped, unfinished), `step?` | `GET /ideas/{idea_id}/tasks` |
| `add_idea_task` | write | `idea_id`, `title`, `body?`, `step?`, `status?`="open", `review_item_id?` | `POST /ideas/{idea_id}/tasks` |
| `update_idea_task` | write | `idea_id`, `task_id`, `title?`, `body?`, `step?`, `status?`, `review_item_id?`, `clear?` (list of body, step, review_item_id) | `PATCH /ideas/{idea_id}/tasks/{task_id}` |

`update_idea_task` sends only the arguments given; names in `clear` are sent as `null`.
No delete tool: the agent drops a task with `status="dropped"`.
