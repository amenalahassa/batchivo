# MCP tools — Preflight reviews (012)

Group `app/mcp_server/tools/preflight_reviews.py`, registered in `tools/__init__.py`.

| Tool | Scope | Does |
|---|---|---|
| `publish_preflight_review` | write | From a manifest `{title, idea_id?, model_id?, source_label?, summary?, report_md? \| report_path?, parts: [PartIn + file_path], slice_files: [{key, label, variant?, file_path}], items: [ItemIn]}`: create the review, upload each mesh and sliced file, add the items. Returns the review id and counts. Stops at the first failure and says which step. |
| `upload_preflight_review_part` | write | Upload a local STL for a part key. |
| `upload_preflight_review_slice` | write | Upload a local `.gcode.3mf` (plates read from it). |
| `add_preflight_review_items` | write | Add findings/suggestions/questions with anchors. |
| `reply_preflight_review_item` | write | Reply in an item's thread (source `agent`). |
| `get_preflight_review` | read | The review with parts, plates, items, statuses and threads. |
| `list_preflight_reviews` | read | By idea or model. |
| `get_preflight_review_feedback` | read | Replies and decisions since a time (oldest first), each with item kind/number/title, author, source, status from/to. |

The agent never decides on an item: accept/reject is the operator's.
