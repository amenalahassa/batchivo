# Quickstart: validate idea tasks (017)

## Automated

```powershell
cd backend; poetry run pytest tests/api/test_ideas_tasks_api.py tests/unit/test_idea_task_migration_parser.py tests/mcp_server -q
```

With a PostgreSQL `DATABASE_URL`: `poetry run pytest tests/integration/test_idea_tasks_migration.py`
(table, RLS, « À faire » entries → tasks, re-run creates nothing).

```powershell
cd frontend; npx vitest run src/components/ideas/IdeaTasksPanel.test.tsx src/lib/api/ideas.test.ts
```

## Manual (local dev, backend :8001)

1. `poetry run alembic upgrade head`; the shoe-rack idea `8c50ed62…` shows three open tasks
   (render, render, ship) taken from its « À faire » notes; the notes stay in the timeline.
2. On the idea page, tick one task: it leaves "Ouvertes", the count drops.
3. Add "Tester la latte au choc" with step test; set it to "Abandonnée"; delete it.
4. Open the model converted from an idea: the same panel shows.
5. MCP: `add_idea_task` → `list_idea_tasks(status="open")` → `update_idea_task(status="done")`.
