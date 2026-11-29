# Data Model: GenAI Object Library

## GenAILibraryItem (`genai_library_items`)

| Field | Type | Rules |
|-------|------|-------|
| id | UUID PK | |
| tenant_id | UUID FK tenants, CASCADE | indexed, RLS |
| asset_id | UUID FK genai_assets, CASCADE | the photo; image only; unique with tenant_id |
| cutout_asset_id | UUID FK genai_assets, SET NULL, nullable | image of same tenant; `<> asset_id` (check) |
| name | String(120) | required, trimmed, 1–120 |
| description | Text, nullable | ≤ 2000 |
| tags | JSON/JSONB list[str] | ≤ 20, each 1–40, lowercase, trimmed, unique, no `|` |
| tags_index | Text | `"|a|b|"`, `""` when no tags; written by the service only |
| created_by_user_id | UUID FK users, SET NULL | |
| created_at / updated_at | timestamps | |

Constraints: `uq_genai_library_items_asset (tenant_id, asset_id)`, `ck_genai_library_items_cutout (cutout_asset_id IS NULL OR cutout_asset_id <> asset_id)`, index `ix_genai_library_items_tenant_created (tenant_id, created_at)`.

Relationships: `asset` (GenAIAsset, joined), `cutout` (GenAIAsset, joined).

## Derived (not stored)

- `ai_generated` = `asset.ai_generated`
- `shows_real_item` = output → job.shows_real_item; upload → asset.shows_real_item
- `source_job_id` = `asset.job_id`; `source_capability` = job.capability

## Change to GenAIAsset (no schema change)

Adding an upload with `ai_generated=true` sets `ai_generated=True`, `shows_real_item=False` on that asset (one-way).
