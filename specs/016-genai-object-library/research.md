# Research: GenAI Object Library

## R1. Separate table vs. columns on `genai_assets`

- **Decision**: a new table `genai_library_items` (one row per library photo, unique `(tenant_id, asset_id)`).
- **Rationale**: most assets are transient inputs/outputs; a library entry is a curated record with its own lifecycle (removing it must not delete the file, FR-007) and its own cut-out link.
- **Alternatives**: `name/tags/library` columns on `genai_assets` — mixes curation into a file record and makes "remove from library" a multi-column reset.

## R2. Tags storage and filtering

- **Decision**: `tags` JSON list (JSONB on PostgreSQL) plus `tags_index` text `"|tag1|tag2|"` written by the service; tag filter `tags_index LIKE '%|tag|%'`, search `ILIKE` on name, description and `tags_index`.
- **Rationale**: same query on PostgreSQL and SQLite (unit tests); no extension needed; scale is a few hundred rows. `|` is refused inside a tag.
- **Alternatives**: JSONB `@>` (PostgreSQL only, breaks SQLite tests); a tags table (heavier, no need).

## R3. Provenance

- **Decision**: computed on read. `ai_generated` = asset flag; `shows_real_item` = `GenAIService.asset_shows_real_item(asset)` (output → its job's flag, upload → the asset's own flag); `source_job_id` = `asset.job_id`, `source_capability` = that job's capability. Library list loads jobs of the page in one query.
- **Upload declared AI**: on add (`ai_generated=true`) the service sets the upload asset's `ai_generated=True`, `shows_real_item=False`, once; it is never cleared (constitution VI). Declaring an output as non-AI is impossible (outputs are always AI).

## R4. Using an entry as an input

- **Decision**: no new reference type; the picker and agents pass `{"type": "asset", "id": <photo or cut-out asset id>}`, which `resolve_input` already handles with tenant scope and `shows_real_item`.
- **Alternatives**: `{"type": "library"}` — a second resolution path for the same file (constitution III).

## R5. Cut-out integrity

- **Decision**: FK `cutout_asset_id → genai_assets.id ON DELETE SET NULL`; must be an image of the same tenant, different from the photo (check constraint + service). Photo FK `ON DELETE CASCADE` (the entry has nothing to show without it).

## R6. Roles and token scopes

- **Decision**: reads open to viewers (`read` token scope); POST/PATCH need `RequireMember` (`genai` token scope, matching upload/adopt); DELETE JWT-only (policy forbids DELETE for tokens).

## R7. MCP tools

- **Decision**: `list_library_objects(q, tag, skip, limit)` (read) and `add_library_object(name, asset_id | file_path, description, tags, cutout_asset_id | cutout_file_path, ai_generated)` (genai): a file path is uploaded through `/genai/uploads` first.

## R8. Seed

- **Decision**: add the four objects through the running local backend with the MCP add tool (or `scripts/seed_genai_library.py` calling the API), English names, French descriptions from `assets.yaml`, tags `object`, `prop` + a specific tag. Idempotent: an already-present asset (409) is skipped.
