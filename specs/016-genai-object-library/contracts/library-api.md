# Contract: Object library API (`/api/v1/genai/library`)

Errors follow spec 008: `{"detail": {"code", "message"}}`. Signed out → 401. Another tenant's id → 404.

## Entry (response)

```json
{
  "id": "uuid", "name": "Phone", "description": "…", "tags": ["object", "phone"],
  "asset": GenAIAssetResponse, "cutout": GenAIAssetResponse | null,
  "ai_generated": true, "shows_real_item": false,
  "source_job_id": "uuid" | null, "source_capability": "concept_image" | null,
  "created_at": "…", "updated_at": "…"
}
```

## GET `/library?q=&tag=&skip=0&limit=50` → 200 `{items: Entry[], total}`
Viewer+, token `read`. `limit` 1–100; `tag` normalised like stored tags. Invalid skip/limit → 422.

## GET `/library/{item_id}` → 200 Entry | 404 `not_found`
Viewer+, token `read`.

## POST `/library` → 201 Entry
Member+, token `genai`. Body (extra fields forbidden):
```json
{"asset_id": "uuid", "name": "Phone", "description": null, "tags": [], "cutout_asset_id": null, "ai_generated": false}
```
- 404 `not_found`: asset or cut-out not in this tenant
- 409 `already_in_library` (message names the entry id)
- 422 `wrong_kind`: a mesh; `input_invalid`: cut-out equals the photo, bad tags; pydantic 422 for blank name etc.
- 403 viewer

## PATCH `/library/{item_id}` → 200 Entry
Member+, token `genai`. Any of `name`, `description`, `tags`, `cutout_asset_id` (explicit `null` removes the cut-out). Same 404/422 rules.

## DELETE `/library/{item_id}` → 204
Member+, JWT only. Files kept. 404 when absent.

## MCP tools

- `list_library_objects(q?, tag?, skip=0, limit=50)` — scope `read`, GET `/library`.
- `add_library_object(name, asset_id?, file_path?, description?, tags?, cutout_asset_id?, cutout_file_path?, ai_generated=false)` — scope `genai`; exactly one of `asset_id`/`file_path`; at most one of the cut-out pair; files go through `/genai/uploads` first, then POST `/library`.
