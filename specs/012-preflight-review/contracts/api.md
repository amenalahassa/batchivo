# API — Preflight reviews (012)

Prefix `/api/v1`. All routes: `CurrentUser` + `CurrentTenant` + `TenantDB`; writes also
`RequireMember`. Other tenant's id → 404. Token scopes in brackets (DELETE stays JWT-only).

| Method | Path | Body / query | Answer |
|---|---|---|---|
| POST [write] | `/preflight-reviews` | `{title, idea_id?, model_id?, source_label?, summary?, report_md?, parts?: PartIn[]}` | 201 ReviewDetail |
| GET [read] | `/preflight-reviews` | `idea_id?`, `model_id?`, `skip`, `limit` | `{items: ReviewSummary[], total}` |
| GET [read] | `/preflight-reviews/{id}` | | ReviewDetail |
| PATCH [write] | `/preflight-reviews/{id}` | title, source_label, summary, report_md, idea_id, model_id | ReviewDetail |
| DELETE | `/preflight-reviews/{id}` | | 204 |
| POST [write] | `/preflight-reviews/{id}/parts` | `{parts: PartIn[]}` | 201 Part[] |
| PUT [write] | `/preflight-reviews/{id}/parts/{key}/file` | multipart `file` (.stl ≤ 100 MB) | Part |
| GET [read] | `/preflight-reviews/{id}/parts/{key}/file` | | STL bytes, `Cache-Control: private` |
| POST [write] | `/preflight-reviews/{id}/slice-files` | multipart `file` (.gcode.3mf), `key`, `label`, `variant?` | 201 SliceFile (with plates) |
| GET [read] | `/preflight-reviews/{id}/slice-files/{key}/file` | | bytes |
| GET [read] | `/preflight-reviews/{id}/plates/{plate_id}/image` | | PNG |
| POST [write] | `/preflight-reviews/{id}/items` | `{items: ItemIn[]}` | 201 Item[] |
| POST [write] | `/preflight-reviews/{id}/items/{item_id}/replies` | `{body}` | 201 Event |
| POST (JWT only: the operator decides) | `/preflight-reviews/{id}/items/{item_id}/decision` | `{status: open\|accepted\|rejected, reason?}` | Item |
| GET [read] | `/preflight-reviews/{id}/events` | `since?` (ISO time) | `{items: Event[]}` oldest first |

`PartIn`: `{key, label, kind: unit|part, placement: assembly|standalone, members?, figures?, sort_order?}`.

`ItemIn`: `{kind, number, title, body?, severity?, rule_ids?, measured_value?, answers?, anchors?: AnchorIn[]}`.

`AnchorIn`: `{part_key?, plate_key?, position?, normal?, object_name?, layer?, label?}` — exactly one
of `part_key`/`plate_key`; `position`/`normal` only with a part; `object_name`/`layer` only with a
plate; the object must be listed by the plate.

Errors: unknown part/plate key or object → 422 naming it; duplicate key or item number → 409;
file of the wrong type → 422; decision to the current status → 422.

ReviewDetail: review fields + `parts[]`, `slice_files[]` (each with `plates[]`), `items[]` (each
with `anchors[]`, `events[]`, `status_by`), `counts: {open, accepted, rejected}` per kind and in
total. Every person is a `PersonRef {id, name}`.
