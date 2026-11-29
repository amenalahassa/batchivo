# Tasks: Preflight simulation in the review app (013)

## Phase 1 — Backend data

- [x] T001 Model `PreflightReviewVideo`; columns on reviews (sim_report_md), anchors and events (video_id, time_s); kind `note`
- [x] T002 Migration `preflight_sim_review_v1` (table + RLS, columns, checks; downgrade cleans notes and video anchors)
- [x] T003 Schemas: VideoResponse, AnchorIn/ReplyIn video fields, NoteIn, responses with video_key/time_s, ReviewDetail.videos

## Phase 2 — Backend behaviour

- [x] T004 Service: add_video (mp4 check, size, poster, JSON fields), open video/poster, delete files with review
- [x] T005 Service: video anchors in add_items (unknown video, time past duration), replies at a time, notes (number, first message), feedback with video/time
- [x] T006 Routes POST /videos, GET /videos/{key}/file, GET /videos/{key}/poster, POST /notes; token policy rows
- [x] T007 Tests: API (201/200/401/404/409/413/422), RLS, migration up/down

## Phase 3 — Agent

- [x] T008 MCP `upload_preflight_review_video`; manifest `videos` and `sim_report`; reply with video time
- [x] T009 MCP tests; import script supports the manifest (shared publish)

## Phase 4 — Frontend

- [x] T010 Types, API client (video blob, poster, note, reply with time), hooks
- [x] T011 reviewText/reviewLogic additions + tests
- [x] T012 ReviewVideoPlayer (blob, scrubber, markers, seek, note at time) + tests
- [x] T013 SimulationView (cards by variant × scenario, results, FEA, events) + tests
- [x] T014 ItemCard reply at time, event time chips; ReviewPage Simulation tab, selection → video + seek; Rapport shows sim report + tests

## Phase 5 — Verify

- [x] T015 Demo: synthetic videos (ffmpeg) + scenario JSON on a test review; walkthrough with a local test account (markers, seek, reply at time, note, accept); agent feedback read-back
- [x] T016 Gates: pytest full, ruff; vitest, eslint, tsc; docs page section
