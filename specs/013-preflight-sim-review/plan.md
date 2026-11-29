# Implementation Plan: Preflight simulation in the review app (013)

**Spec**: `spec.md` · builds on `specs/012-preflight-review`

## Technical context

Same stack and layers as 012: FastAPI + SQLAlchemy async + Alembic, React 19 +
TanStack Query. No new dependency. The video is played by the browser's
`<video>` element from a blob URL; the timeline markers are an overlay on our
own scrubber (native controls kept off so the markers sit on the timeline).

## Constitution check

- Multi-tenant: new table with `tenant_id`, RLS enabled + forced + policy.
- Nothing derived is stored: results, events and FEA are recordings of the
  simulation, stored as uploaded, immutable (a video cannot be replaced).
- No money involved. History immutable: the events trigger is unchanged; new
  event columns are set at insert only.
- Tests for every endpoint (201/200/401/404/409/413/422).

## Data model

`preflight_review_videos` (new): id, tenant_id, review_id, key (unique per
review), label, variant, variant_label, scenario, sort_order, file_url,
original_filename, file_size, poster_url, duration_s, fps, camera (JSON),
results (JSON), events (JSON list), fea (JSON list), timestamps.

Changes:
- `preflight_reviews.sim_report_md` text, nullable.
- `preflight_review_items.kind` accepts `note`.
- `preflight_review_anchors.video_id` (FK cascade), `time_s` float; the target
  check becomes `num_nonnulls(part_id, plate_id, video_id) = 1`; `time_s` only
  with a video and ≥ 0.
- `preflight_review_events.video_id` (FK cascade), `time_s` float; same check.

Migration `preflight_sim_review_v1` after `preflight_review_v1`; downgrade
removes note items and video anchors, restores the checks, drops the columns
and the table.

## API (additions under `/api/v1/preflight-reviews/{id}`)

| Method | Path | Body | Answer |
|--------|------|------|--------|
| POST | `/videos` | multipart: key, label, variant, variant_label, scenario, sort_order, duration_s, fps, results, events, fea, camera (JSON strings), file (mp4), poster (opt.) | 201 VideoResponse |
| GET | `/videos/{key}/file` | — | video/mp4, private |
| GET | `/videos/{key}/poster` | — | image, private |
| POST | `/notes` | `{body, anchors[]}` | 201 ItemResponse |

- `AnchorIn` gains `video_key`, `time_s`. `ReplyIn` gains `video_key`, `time_s`.
- `EventResponse` / `FeedbackEvent` gain `video_key`, `time_s`;
  `AnchorResponse` gains `video_key`, `time_s`; `ReviewDetail` gains
  `videos[]`, `sim_report_md`; `ReviewCreate/Update` gain `sim_report_md`.
- Token policy: upload video, read video/poster, add note: read/write rows.

## MCP

- `upload_preflight_review_video(review_id, key, label, variant, scenario,
  file_path, results?, json_path?, fea_path?, poster_path?, variant_label?,
  sort_order?)` — reads `<scenario>.json` next to the video and `fea.json` in
  its parent folder when not given.
- Manifest `videos: [{key, label, variant, variant_label, scenario, file,
  json?, fea?, poster?, sort_order?}]`, uploaded after slice files and before
  items. `sim_report` path in the manifest → `sim_report_md`.
- `reply_preflight_review_item(..., video_key?, time_s?)`.

## Frontend

- `components/preflight-review/SimulationView.tsx`: cards by variant ×
  scenario, results summary, FEA table, events; opens a `ReviewVideoPlayer`.
- `components/preflight-review/ReviewVideoPlayer.tsx`: `<video>` from blob,
  play/pause, scrubber with markers, current time, "note at current time".
  (No three.js: stays outside the viewer chunk.)
- `ItemCard`: optional `videoTime` → "épingler à 0:03,1" checkbox on reply;
  event time chips seek the video.
- `ReviewPage`: Simulation tab, selection opens an item's video and seeks;
  Rapport shows `sim_report_md`.
- `reviewLogic`: `videoAnchorsOf`, `itemTouchesVideo`, `videosByVariant`,
  `topPivots`; `reviewText`: `formatTime`, note kind texts, scenario labels.

## Files

```text
backend/alembic/versions/20261128_preflight_sim_review.py
backend/app/models/preflight_review.py            (+ PreflightReviewVideo, columns)
backend/app/schemas/preflight_review.py           (+ video, note, anchor/reply fields)
backend/app/services/preflight_review_service.py  (+ videos, notes, time anchors)
backend/app/api/v1/preflight_reviews.py           (+ 4 routes)
backend/app/auth/api_token_policy.py              (+ rows)
backend/app/mcp_server/tools/preflight_reviews.py (+ tool, manifest videos)
backend/tests/... (API, service, RLS, migration, MCP)
frontend/src/components/preflight-review/SimulationView.tsx, ReviewVideoPlayer.tsx (+ tests)
docs-site/docs/preflight-review.md (Simulation section)
```
