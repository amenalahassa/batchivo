# Quickstart: GenAI Object Library

## Automated checks

```bash
cd backend && poetry run pytest tests/genai/test_library_api.py tests/genai/test_library_service.py tests/mcp_server -q
cd backend && poetry run ruff check && poetry run ruff format --check
cd backend && poetry run alembic upgrade head      # reaches genai_library_v1
cd frontend && npm test -- LibraryPicker SaveToLibrary GenerateDialog && npm run lint && npm run typecheck
```

## Manual scenario (local backend on :8001)

1. `GET /api/v1/genai/library` → 200 `{items: [], total: 0}` on a fresh shop.
2. Add the 4 seed objects (see [contracts/library-api.md](contracts/library-api.md)) with the MCP `add_library_object` tool using the asset ids in `preflight/work/assets_objets/assets.yaml`.
3. `list_library_objects` with `q="bottle"` → the 1 L bottle only; each entry `ai_generated=true`, `shows_real_item=false`, `source_job_id` set, `cutout` present.
4. In the app, open an idea → Generate → Edit image → "Library": search "phone", pick the cut-out; the job's `input_assets` names the cut-out asset.
