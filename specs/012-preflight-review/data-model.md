# Data model — Preflight visual review (012)

All tables: UUID `id`, `tenant_id` → tenants (CASCADE, indexed), `created_at`/`updated_at`,
RLS enabled + forced with policy `<table>_tenant_isolation` on `app.current_tenant_id`.
Migration `preflight_review_v1` (revises `preflight_v1`) only creates tables: no existing row moves.

## preflight_reviews
| column | type | notes |
|---|---|---|
| idea_id | FK ideas SET NULL | optional |
| model_id | FK models SET NULL | optional |
| title | varchar(200) | required |
| source_label | varchar(300) | e.g. "Fusion · Climbing Bag Holder_v3 v19" |
| summary | text | short |
| report_md | text | full report (check.md) |
| created_by_user_id | FK users SET NULL | |
Index (tenant_id, idea_id), (tenant_id, created_at).

## preflight_review_parts
| column | type | notes |
|---|---|---|
| review_id | FK reviews CASCADE | |
| key | varchar(64) | `^[a-z0-9][a-z0-9_.-]*$`, unique per review |
| label | varchar(200) | |
| kind | varchar(8) | `unit` \| `part` |
| placement | varchar(12) | `assembly` (assembly coordinates) \| `standalone` |
| members | json list[str] | |
| figures | json object | volume_cm3, size, … as given |
| sort_order | int | |
| file_url, original_filename, file_size | | STL, set by upload |

## preflight_review_slice_files
review_id, key (unique per review), label, variant (varchar 64, e.g. `supports`), sort_order,
file_url, original_filename, file_size, slicer (varchar 100, from the file header).

## preflight_review_plates
| column | type | notes |
|---|---|---|
| review_id | FK CASCADE | |
| slice_file_id | FK slice files CASCADE | |
| plate_index | int | N of `plate_N` |
| key | varchar(80) | `<file key>#<N>`, unique per review |
| print_time_s | int null | slice_info `prediction` |
| weight_g | float null | slice_info `weight` |
| support_used | bool null | |
| layer_count | int null | G-code header |
| max_z_mm | float null | G-code header |
| warnings | json list[{msg, level, code}] | |
| objects | json list[{name, bbox:[x0,y0,x1,y1]}] | plate_N.json |
| image_url | varchar(500) null | plate_N.png |

## preflight_review_items
| column | type | notes |
|---|---|---|
| review_id | FK CASCADE | |
| kind | varchar(12) | `finding` \| `suggestion` \| `question` |
| number | int ≥ 1 | unique per (review, kind) |
| title | varchar(300) | |
| body | text null | |
| severity | varchar(8) null | `blocking` `high` `medium` `low` `info` |
| rule_ids | json list[str] | kb ids |
| measured_value | varchar(500) null | as text, e.g. "paroi 0,1 mm" |
| answers | json list[int] | finding numbers a suggestion answers (validated) |
| status | varchar(8) | `open` (default) \| `accepted` \| `rejected` |
| status_at | timestamptz null | |
| status_by_user_id | FK users SET NULL | |
| sort_order | int | |

## preflight_review_anchors
item_id FK items CASCADE, review_id, part_id FK parts CASCADE null, plate_id FK plates CASCADE null
(CHECK exactly one), position json [x,y,z] null, normal json [x,y,z] null, object_name
varchar(255) null (must be an object of the plate), layer int ≥ 1 null, label varchar(200) null.

## preflight_review_events (immutable)
review_id, item_id FK CASCADE, kind (`comment` \| `decision`), body text null, status_from,
status_to (decision only, CHECK), author_user_id FK users SET NULL, source (`app` \| `agent`).
Trigger: UPDATE refused except ON DELETE SET NULL of the author. Index (tenant_id, review_id,
created_at).
