# Implementation Plan: Operator comments and the model's vocabulary (015)

**Spec**: `spec.md` · builds on 012/013/014 · codes: `.claude/skills/preflight/kb/nomenclature.md`

## Data model (migration `preflight_review_comments_v1` after `preflight_review_codes_v1`)

- `preflight_review_anchors`: `code` String(40) nullable; `sketch_entry_id` UUID nullable, FK
  `idea_entries.id` ON DELETE CASCADE, indexed. No new table: RLS unchanged.

## API

- `AnchorIn`: `code` (pattern `^[A-Z0-9]{2,6}(-(S\d+|[PT]\d{2,3})(\.\d+)?(:[a-z0-9-]+)?)?$`),
  `sketch_entry_id`. A target is exactly one of part / plate / video / sketch, **or** a code alone.
  A sketch anchor takes a 2-number position in [0, 1]; a part anchor 3 numbers.
- Service `_resolve_anchors` (items and notes): a code must name something of the review
  (sub-model, piece, test, body, or a body/zone under a piece); a code alone becomes a part anchor
  on the piece holding it (sub-model: no part); a part anchor's code must belong to that part; a
  sketch must be an image/sketch entry of the review's idea, same tenant, not archived.
- `AnchorResponse` + `code`, `sketch_entry_id`.
- `ReviewDetail.sketches`: `[{id, idea_id, kind, iteration, label, caption, created_at}]` — the
  idea's non-archived image entries of kind `sketch` with an image. Images load through the
  existing `GET /ideas/{idea_id}/entries/{entry_id}/image`.
- `FeedbackEvent.item_anchors: list[AnchorResponse]`.
- `GET /models/{model_id}/vocabulary` → `ModelVocabulary {model_id, review_id, model_code,
  model_name, submodels[{code, name, pieces[]}], pieces[{code, name, label, part_key,
  submodel_code, bodies[]}], tests[...]}` from the most recent review of that model with a
  `model_code`; 404 otherwise. Lives in the preflight-reviews router module (route path under
  `/preflight-reviews/vocabulary?model_id=`), token scope read.

## MCP

- `get_model_vocabulary(model_id)`; `get_preflight_review_feedback` passes `item_anchors` through.
- `add_preflight_review_items` already forwards anchors: `code` and `sketch_entry_id` pass as is.

## Frontend

- `lib/api/preflightReviews.ts`: `addNote(reviewId, {body, severity?, anchors})`;
  `vocabulary(modelId)`.
- `NoteComposer` (shared): target text, code field (datalist of the review's codes), textarea,
  Envoyer/Annuler, error text. Used by the 3D, plate and sketch views.
- `ReviewPage` Model tab: **Commenter** toggles comment mode; `AssemblyView.onPickPoint(partKey,
  position)` in comment mode; composer prefilled with the part's code; **Commentaire global**.
- Slicing tab: **Commenter cette plaque** (object select from plate objects, layer number, code).
- **Croquis** tab: `SketchView` lists sketches (image via idea image route), click → point,
  pins of sketch-anchored items, composer.
- **Vocabulaire** tab: `ModelVocabulary` (levels table with real examples + codes by sub-model;
  codes are links to focus). `ModelDetailPage`: same component fed by `vocabulary(modelId)`,
  hidden on 404.
- `placeLabelFor`: sketch anchor → "Croquis …"; code-only anchor → the code's title; no anchor →
  "Toute la revue".

## Tests

- API: notes with each target, code validation (unknown code, code not on the part, sub-model
  code), sketch from another idea / other tenant, 2D bounds; feedback anchors; vocabulary 200 /
  404 / 401; token read scope. Migration up/down keeps rows.
- MCP: vocabulary tool, feedback anchors, items with code/sketch anchors.
- Vitest: composer, vocabulary component (examples from codes), sketch view pins and click,
  ReviewPage comment flows (3D pick stubbed, global, plate), placeLabel.
- Walkthrough (Edge) on a seeded test review + idea with a sketch + model.
