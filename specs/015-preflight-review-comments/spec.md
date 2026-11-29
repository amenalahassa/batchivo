# Feature Specification: Operator comments on the model, plates and sketches; the model's vocabulary

**Feature Branch**: `015-preflight-review-comments` (direct to main)
**Created**: 2026-11-28
**Status**: Draft
**Builds on**: specs 012 (visual review), 013 (notes, simulation), 014 (codes)
**Input** (user's words, relayed): "user should also be able to add comment on the 3d model or
sliced item on the plate in the review section. He can attribute it to a piece, or just globally;
same with the sketch too; the user must also have in the app, for each model, a section where the
vocabulary to identify each part is explained with examples of pieces."

## Context

Since 013 an operator can add a *note* (an item of kind `note`) at a moment of a simulation video.
The agent reads notes and replies through `get_preflight_review_feedback`. Since 014 every piece,
body and sub-model of a review can carry a Preflight code. The operator cannot yet write a note
where they look the most: on the 3D model, on a sliced plate, or on the 2D sketch the agent drew
(sketches are idea entries of kind `sketch`, shown on the idea's page). And nothing in the app
explains the codes: what `PSV3-P03.2:col` means, with this model's own pieces as examples.

## User Scenarios & Testing

### US1 — Comment on the 3D model (P1)

In the Model tab, **Commenter** lets the operator write a comment:
- global to the review (no anchor);
- on a piece: choose its code (piece, body, or zone such as `PSV3-P03.2:col`), or click the piece
  in 3D, which pins the comment at the clicked point and fills the piece's code.

The comment is a note: it shows in the items list with the others, can be replied to, accepted or
rejected, and its pin shows on the model.

**Acceptance**
1. Given a review with codes, the operator clicks **Commenter**, clicks piece PSV3-P03 in 3D,
   writes "trop fin ici", sends: a note N<k> appears, anchored on `unit_02` at the clicked point
   with code `PSV3-P03`; its place reads "PSV3-P03 · …"; a pin N<k> shows on the model.
2. Choosing the body `PSV3-P03.2` (or typing `PSV3-P03.2:col`) without clicking anchors the note
   on the piece holding that body, with that code, and no point.
3. A global comment has no anchor and reads "Toute la revue".
4. A code the review does not know is refused (422) and the composer says so.
5. A viewer (read-only role) does not see **Commenter**.

### US2 — Comment on a sliced plate (P1)

In the Slicing tab, with a plate open, **Commenter cette plaque** writes a note on the plate,
optionally on one of its objects and/or a layer, optionally with a piece code (prefilled when the
object is named after a coded piece).

**Acceptance**
1. A note on plate `2_cadre_sans#1`, object `unit_02.stl`, layer 40, code PSV3-P03 is listed with
   the plate's items and opens that plate when selected.
2. Without an object, the note is on the whole plate.

### US3 — Comment on a sketch (P1)

A **Croquis** tab shows the sketches of the review's idea (idea entries of kind `sketch`, newest
iteration first). Clicking a sketch in comment mode pins a comment at that point (coordinates
relative to the image, 0–1); a comment can also be global to the sketch, and carry a piece code.
Pins of existing comments show on the sketch; selecting one selects its item.

**Acceptance**
1. A review linked to an idea with two sketches shows both; clicking the second at its centre and
   sending "agrandir le crochet" with code PSV3-P12 creates a note anchored on that sketch at
   (0.5, 0.5) with that code, and its pin shows there.
2. A sketch from another idea (or another shop) is refused (422 / 404).
3. A review without an idea, or an idea without sketches, says so in the tab.

### US4 — The agent reads every comment with where it is (P1)

`get_preflight_review_feedback` returns each new note and reply with its item's anchors: part key,
code, point, plate, object, layer, sketch and point, video and time. The agent can anchor its own
items on a code or a sketch too (`add_preflight_review_items`).

**Acceptance**
1. After US1–US3, feedback lists the three notes with `item_anchors` holding `code`,
   `part_key`/`position`, `plate_key`/`object_name`/`layer`, `sketch_entry_id`/`position`.
2. Codes in bodies come back exactly as typed.

### US5 — The model's vocabulary (P1)

For each model, a **Vocabulaire** section explains the code levels (model, sub-model, printed
piece, CAD body, zone `:nom`, test piece `T`) and how to write them, each with an example taken
from this model's own codes ("PSV3-P03 = Bras du haut avec axe et bague (avant gauche)"), then the
full list of the model's codes grouped by sub-model. It shows:
- in the review, as a **Vocabulaire** tab;
- on the model's page (Models → model), from the most recent review of that model that has codes.

**Acceptance**
1. Given a model with a coded review, its page shows the Vocabulaire section with a real example
   per level present (sub-model, piece, body, zone built on a real body, test piece) and the list.
2. A model without a coded review shows nothing (no empty section on its page).
3. Clicking a code in the review's Vocabulaire tab focuses it as in 014.
4. The agent can read the same vocabulary (`get_model_vocabulary`).

### Edge cases

- A piece code resolves to its part; a body or zone code to the part holding the body (or whose
  code prefixes it). A sub-model code is accepted as the code of a global comment (no part).
- Deleting a sketch's idea entry removes its anchors (the note stays, global).
- Points: 3D `position` is 3 numbers (assembly mm); sketch `position` is 2 numbers in [0, 1].
- Tenant isolation: the sketch must belong to the review's idea in the same shop.

## Requirements

- **FR-001** An anchor may carry `code` (sub-model, piece, body, zone or test code of the review).
- **FR-002** An anchor may name a sketch (`sketch_entry_id`) with an optional 2D point in [0, 1].
- **FR-003** A note may be global (no anchor), on a code only, on a part (+point), on a plate
  (+object, +layer), on a sketch (+point), or on a video moment; each with an optional code.
- **FR-004** The review detail lists the sketches of its idea.
- **FR-005** Feedback events carry their item's anchors.
- **FR-006** `GET /models/{id}/vocabulary` (and MCP `get_model_vocabulary`) returns the codes of
  the model's most recent coded review; 404 when none.
- **FR-007** Comment UI in 3D, plate and sketch views; read-only roles cannot comment.
- **FR-008** Vocabulaire section in the review and on the model page.

## Success Criteria

- An operator places a comment on a piece, a plate and a sketch in under 20 s each.
- The agent's feedback read names the piece code of every anchored comment.
