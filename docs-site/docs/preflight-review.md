---
sidebar_position: 7
title: Preflight reviews
---

# Preflight reviews: findings on the model and on the plates

A **Preflight review** is one Preflight analysis of a part, published by the
agent so that you can go through it visually instead of reading a report.
Every finding, suggestion and open question is placed where it applies: on a
part or print unit of the 3D model, and on the sliced plate, object or layer
it concerns. You answer each one, accept it or reject it, and the agent reads
your decisions back.

Reviews are listed under **/preflight-reviews** and in an idea's
**Revues preflight** tab.

## What a review holds

| Part of the review | What it is |
|--------------------|------------|
| **Parts** | The model split by part or print unit, each with its mesh. A part is placed in the assembly, or shown on its own (a test piece, a joint pair). |
| **Sliced files** | The `.gcode.3mf` files exported by Bambu Studio. Each plate shows the slicer's image, print time, filament weight, supports, layer count and warnings, as the slicer recorded them. Batchivo does not recompute them, and they are not prices. |
| **Findings (C)** | What the analysis found: severity, Preflight rule ids, measured value, and where (a point on a part, a part, a plate, an object on a plate, a layer). |
| **Suggestions (S)** | Corrections, each naming the findings it answers. |
| **Questions (Q)** | What the agent needs you to decide. |
| **Report** | The Markdown report of the analysis, for reference. |

## A new review starts from the last one

Each Preflight step (check, slicing, simulation) publishes a new review. A new
review **takes over the last review of the same idea** (or of the same model,
when it has no idea). It keeps everything that the step did not publish again:

- the parts and their meshes, including the assembly;
- the sliced files and their plates;
- the simulation videos, with their results and FEA table;
- the simulation report and the codes.

So the latest review always shows the whole model, and you don't have to
reopen older reviews. Under the title, the review says **Reprend la revue X**,
with a link to X. It also says what was carried over unchanged, for example
"Repris sans changement : 3 pièces, 29 fichiers tranchés et 4 vidéos".

- Something published again under the same key (a part, a sliced file, a
  video) **replaces** the copy that was carried over.
- **Findings, suggestions, questions and their threads are not carried
  over.** They are the decisions of the review they were made in.
- Carried-over files are **not copied**. Both reviews point to the same stored
  file. A file is removed from storage only when no review uses it any more,
  so deleting an older review never breaks a newer one.

The agent can start an empty review (`carry_over: false`) or take over a
different review than the last one (`previous_review_id`).

## Going through a review

- **Modèle 3D.** The assembly is drawn with each finding pinned where it
  sits; parts carrying open findings are tinted by their worst severity.
  Choosing an item lights its parts in its severity colour and fades the
  rest; choosing a part narrows the list to the items on it. A standalone part
  (for example the joint test pair) opens on its own when you choose an item
  on it.
- **Tranchage.** Plates are grouped by sliced file. Choosing an item opens the
  plate it sits on, outlines its objects on the bed in red and moves the layer
  slider to its layer.
- **Answering.** Each item has its thread. *Répondre* adds a reply;
  *Valider* and *Rejeter* (with an optional reason) record a decision;
  *Rouvrir* sets it back to open. Every reply and decision is kept with its
  author, time and source (app or agent). The history cannot be edited.

Viewers can read a review; members can reply and decide.

## Simulation

When Preflight's `simulate` step has run, the review has a **Simulation** tab:
one card per variant (for example *tel que modélisé*, *corrigé*) and scenario
(porter, balancer vers l'avant, balancer verticalement, lâcher, plier).

- **The open card** plays the scenario's video. Under it are the results as the
  simulation recorded them: the grip peak, the three largest pivot peaks,
  each payload's drift and whether it was lost, and the change in fold
  distance. Then come the timed events (peak, release, lost payload, fold),
  and the variant's FEA table with margins below 1 in red. Batchivo does not
  recompute any of these figures.
- **Markers.** Every item placed at a moment of the video is a marker on the
  timeline, with its number in its severity colour. Clicking a marker jumps to
  that moment and opens the item. Choosing an item in the list opens its video
  at its moment. One item can sit on a part, a plate and a video at the same
  time.
- **Answering while watching.** A reply is pinned at the video's current time
  unless you untick *Épingler*. In the thread it shows as *▶ à 0:03,1*, which
  jumps back there. *Ajouter une note* creates a note (N1, N2…) at the current
  time. You accept, reject or reopen a note like any other item.
- **Report.** The *Rapport* tab shows the simulation report (`sim/sim.md`)
  under the analysis report.

The videos are H.264 MP4 files (up to 200 MB each) that `sim.py render` writes
to `<out>/videos/<scenario>.mp4`, each with a `<scenario>.json` of its results
and events. The variant's FEA table is read from `<out>/fea.json`.

## Names and codes

Preflight gives the model, each sub-model, each printed piece and each CAD body
a stable name and code (its `codes.yaml`): `PSV3` the model, `PSV3-S2` a
sub-model, `PSV3-P03` a piece, `PSV3-P03.2` a body of that piece,
`PSV3-P03.2:col` a named zone on it, `PSV3-T01` a test coupon. When a review
carries them:

- the parts are listed by sub-model, each with its code; hovering a part in 3D
  shows its code and name, and **Codes** labels every part;
- an item placed on a part shows the code before the part's name; a plate lists
  the codes of the pieces it prints (when the sliced object is named after the
  part's key or code);
- a code written in an item, a reply or a note becomes a link. Clicking it, or
  typing a code in the field under the counts, lights the parts it names (a
  body or a zone lights its piece, a sub-model all its pieces) and keeps only
  the items placed on them or citing the code; **tout afficher** clears it.

Write codes as they are, in capitals (`PSV3-P03.2:col`): the agent reads your
replies as typed and finds the piece the same way.

## Your comments

You can comment wherever you look; a comment is a *note* (N1, N2…) that shows
with the other items, takes replies, and can be accepted or rejected.

- **Model 3D**: **Commenter**, then click a piece to pin the comment at that
  point (its code is filled in: change it to a body or a zone, e.g.
  `PSV3-P03.2:col`), or only type a code, or write nothing else for a comment
  on the whole review.
- **Tranchage**: open a plate, **Commenter cette plaque**, optionally choose an
  object of the plate (its piece's code is filled in when the object is named
  after it) and a layer.
- **Croquis**: the sketches of the idea the review belongs to. **Commenter ce
  croquis**, then click where you mean, or write for the whole sketch.

A code the review does not know is refused, with the reason shown under the
text. The agent reads each comment with where it sits (piece and point, plate,
object and layer, sketch and point, code).

## Vocabulaire

The **Vocabulaire** tab explains how this model's parts are named: each level
(model, sub-model, printed piece, CAD body, zone, test piece) with an example
from this model, then every code by sub-model. Click a code to see it on the
model. The model's page (Models → the model) shows the same section, from the
most recent review of that model that has codes.

## For the agent (MCP)

| Tool | Does |
|------|------|
| `publish_preflight_review` | Publishes a review from a manifest (parts and meshes, sliced files, videos, items and anchors), with its codes from `codes_path` or `codes`. By default it takes over the last review of the same idea or model, so send only what changed; `carry_over: false` starts empty, `previous_review_id` picks the source. It returns `previous_review_id` and `carried_at_create`. |
| `update_preflight_review_codes` | Sets the codes of an existing review from the Preflight `codes.yaml` (`codes_path`, or its content as `codes`). `review_part_keys` maps the review's part keys to piece codes. Running it again with the same file changes nothing. |
| `upload_preflight_review_part`, `upload_preflight_review_slice`, `add_preflight_review_items` | Add to an existing review. Anchors: `{part_key, position}`, `{plate_key, object_name, layer}`, `{video_key, time_s, label}`. |
| `upload_preflight_review_video` | Adds a scenario video. The tool reads its results and events from the `.json` beside it, and the FEA table from `../fea.json`. |
| `reply_preflight_review_item` | Replies in an item's thread (marked *agent*), optionally at a video time. |
| `get_preflight_review`, `list_preflight_reviews` | Read reviews. |
| `get_preflight_review_feedback` | Reads the replies, notes and decisions made since a given time, with `video_key` and `time_s` when made at a moment of a video, and each item's anchors (`item_anchors`: piece and point, plate, object, layer, sketch and point, code). |
| `get_model_vocabulary` | A model's codes (model, sub-models, pieces and test pieces with their bodies), from its most recent coded review. |

Deciding on an item and deleting a review need a signed-in person: an API
token cannot do either. The agent proposes; you decide.

From a shell, `backend/scripts/import_preflight_review.py` publishes a
manifest the same way (`--api`, `--token` or `BATCHIVO_API_TOKEN`,
`--idea-id`).
