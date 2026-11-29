# Feature Specification: Preflight simulation in the review app

**Feature Branch**: `013-preflight-sim-review` (direct to main)
**Created**: 2026-11-28
**Status**: Draft
**Builds on**: spec 012 (Preflight visual reviews)
**Input**: "une commande sim.py render qui produit une vidéo par scénario ; oui, et aussi
l'ajouter dans l'app", and for the simulation findings: "oui, et aussi lorsqu'on regarde
chaque vidéo de test de scénario".

## Context

Preflight's `simulate` step runs physical scenarios on an assembly with MuJoCo
(carry, swing forward, swing vertically, drop, fold) and an FEA check of the
critical parts. `sim.py render` renders one video per scenario, and each video
comes with a JSON file of its results and timed events. Spec 012 shows the
findings of a review on the 3D model and on the sliced plates. This feature
adds the simulation: the videos, their results, and findings anchored at a
moment of a video.

## User Scenarios & Testing

### User Story 1 — Watch the scenarios with their results (P1)

The operator opens a review's **Simulation** tab. They see one card per
variant (e.g. "tel que modélisé", "corrigé") and scenario (porter,
balancer_avant, balancer_vertical, lacher, plier). Each card has the video and
its results as the simulation recorded them: the grip peak (N), the top pivot
peaks (N), each payload's drift and whether it was lost, the change in fold
distance, and the FEA margins of the variant.

**Acceptance**
1. Given a review with videos, when the operator opens Simulation, then the
   cards are grouped by variant, in scenario order, each with a playable video.
2. Given a card, then its summary shows the grip peak, the three largest pivot
   peaks, payload drift and lost, fold distance change, and the FEA table
   (part, force, von Mises p99.5, allowable, margin, displacement), with
   margins below 1 marked.
3. Given a video's timed events (peak, release, lost, fold), then they are
   listed and clicking one seeks the video to its time.
4. Given the review has a simulation report, then the Rapport tab shows it
   under the analysis report.

### User Story 2 — Findings at a moment of a video (P1)

An item can be anchored at a time of a video, beside its part and plate
anchors. On the video's timeline, markers show each item's number in its
severity colour; clicking a marker seeks to it and selects the item; choosing
an item with a video anchor opens its video at that time.

**Acceptance**
1. Given an item with a video anchor at 2.4 s, when the operator opens its
   video, then a marker labelled with its number sits at 2.4 s on the timeline.
2. When the operator clicks the marker, the video seeks to 2.4 s and the item
   is selected (its thread opens).
3. When the operator selects that item from the list, its video is shown and
   seeks to 2.4 s.
4. An item may carry part, plate and video anchors at once; each view shows
   the anchors it can.

### User Story 3 — Answer while watching (P1)

While a video is open, a reply to an item can be pinned at the current time
of the video, and the operator can add a new note at the current time.
Accept, reject and reopen work as in spec 012.

**Acceptance**
1. Given a video paused at 3.1 s and an item selected, when the operator
   replies with "pin at the current time" checked, then the reply is stored
   with the video and 3.1 s, shown in the thread as "à 0:03,1", and clicking
   that chip seeks the video there.
2. When the operator adds a note at 3.1 s, then a new item of kind *note*
   (N1, N2…) is created, anchored on that video at 3.1 s, with the note text
   as the first message of its thread; it shows as a marker.
3. Notes can be accepted, rejected and reopened like the other items.

### User Story 4 — The agent publishes videos and reads replies (P1)

The agent uploads each video with its results (MCP
`upload_preflight_review_video`, or `videos` in the publish manifest, or the
import script), anchors items on videos, and reads the feedback, which includes
the video and time of replies and notes.

**Acceptance**
1. Given an mp4 and its scenario JSON, when the agent calls
   `upload_preflight_review_video`, then the video is stored with its variant,
   scenario, duration, fps, results, events and the variant's FEA table.
2. A non-mp4 file, a file over the size limit, a duplicate key or a missing
   review are refused (422, 413, 409, 404).
3. An item anchor `{video_key, time_s, label}` is accepted by
   `add_preflight_review_items` and `publish_preflight_review`; an unknown
   video or a time past its duration is refused (422).
4. `get_preflight_review_feedback` returns replies and notes with
   `video_key` and `time_s` when they were made at a video time.

### Edge cases

- A video without a JSON: stored, with empty results; the card says so.
- A video without a poster: the player shows its first frame.
- A browser that cannot play the file: the card says so and offers the file.
- A note is created by the operator; the agent replies to it like any item.
- Deleting a review deletes its videos and posters.

## Requirements

- **FR-001** A review holds videos: key (unique in the review), label,
  variant, variant label, scenario, order, the mp4, an optional poster image,
  duration and fps, the camera, the results, the timed events and the FEA
  table of its variant, all as the simulation recorded them. Batchivo never
  recomputes them.
- **FR-002** Uploading accepts only mp4 (`ftyp` box) up to 200 MB, poster
  PNG/JPEG up to 5 MB; results/events/FEA are JSON of bounded size.
- **FR-003** Videos and posters are served only to signed-in users of the
  shop, through the API.
- **FR-004** An anchor names exactly one target: a part, a plate or a video;
  a video anchor has a time ≥ 0 and not past the video's duration (when known).
- **FR-005** A reply may carry a video and a time; the time requires the
  video.
- **FR-006** A note is an item of kind `note`, numbered N1, N2… in the review,
  created from the app or by the agent with a text and anchors; its text is
  the first message of its thread.
- **FR-007** The review detail lists the videos; the review has an optional
  simulation report (Markdown).
- **FR-008** The Simulation tab groups cards by variant, scenario order,
  shows the results summary, the FEA table, the events and the markers.
- **FR-009** Markers carry the item number in its severity colour (notes in
  violet); clicking seeks and selects.
- **FR-010** MCP: `upload_preflight_review_video`; video anchors and `videos`
  in `publish_preflight_review` and `add_preflight_review_items`;
  `reply_preflight_review_item` may carry `video_key`/`time_s`; feedback
  carries `video_key`/`time_s`. The import script follows the manifest.
- **FR-011** Tenant isolation and RLS on the new table; decisions stay
  JWT-only.

## Success Criteria

- **SC-001** On the porte-sac v3 review, every simulation finding appears on
  the right video at the right moment, and on its part.
- **SC-002** A reply at a video time made in the app is read back by the agent
  with its video and time.
- **SC-003** All quality gates pass (pytest incl. RLS and migration, ruff,
  vitest, eslint, tsc).

## Assumptions

- Videos are H.264 mp4, 30 fps, 1280×720, a few MB each; the browser plays
  them from a blob fetched with the signed-in client (seeking works on a
  blob URL).
- `fea.json` sits in the simulation output folder, one per variant; the agent
  sends it with each video of that variant.
