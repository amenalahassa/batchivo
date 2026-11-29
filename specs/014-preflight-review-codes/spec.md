# Feature Specification: Names and codes in the Preflight review

**Feature Branch**: `014-preflight-review-codes` (direct to main)
**Created**: 2026-11-28
**Status**: Draft
**Builds on**: specs 012 and 013
**Input**: "update the modeling step, to give a name, and a code to each piece, each part, each sub
model of the model for easy referencing. When a designed model is upload as the one in review, it
should also do same so user and the agent communicate easy".

## Context

Preflight now names and codes every element of a model (`.claude/skills/preflight/kb/nomenclature.md`):
model `PSV3`, sub-model `PSV3-S2`, printed piece `PSV3-P03`, CAD body `PSV3-P03.2`, named zone
`PSV3-P03.2:col`, test coupon `PSV3-T01`. Codes are stable across CAD versions and never reused.
They live in `work/<slug>/codes.yaml`, which also maps the review's part keys to codes
(`review_part_keys`). The review app must carry and show these codes so that "le col de
PSV3-P01.13 casse" means one thing to the operator and to the agent.

## User Scenarios & Testing

### US1 — Every piece shows its code (P1)

The parts of a review are listed grouped by sub-model (code and name), each with its code; the
3D view shows each piece's code on hover and, on demand, as labels; anchors name a part by its
code and label; plates list the codes of the objects they print.

**Acceptance**
1. Given a review with codes, the parts list shows "PSV3-S2 · Étage du haut" with its pieces
   "PSV3-P03 · …" under it, and parts without a sub-model under "Autres".
2. Hovering a piece in 3D shows "PSV3-P03 · <name>"; the "Codes" toggle labels every piece.
3. An item anchored on `unit_02` reads "PSV3-P03 · <label>" where it is placed.
4. A plate whose objects are `unit_02.stl` and `joint_pair.stl` lists PSV3-P03 and PSV3-T01.
5. A review without codes looks as in 012.

### US2 — Codes in text are links (P1)

In an item's title, body and replies, every code (`MOD-S1`, `MOD-P03`, `MOD-P03.2`,
`MOD-P03.2:col`, `MOD-T01`) is a link. Clicking it shows the model, highlights the pieces it names
(a body or zone highlights its piece; a sub-model all its pieces), and narrows the items to those
on these pieces or citing the code.

**Acceptance**
1. Given a reply "le col de PSV3-P01.13 casse", clicking the code highlights PSV3-P01 and the
   list shows "Code : PSV3-P01.13 · axe (…) — PSV3-P01" with a way to clear it.
2. Clicking `PSV3-S2` highlights its six pieces.
3. An unknown code is shown as code text, not a link.

### US3 — Find by code (P2)

A code field (with suggestions of every code of the review) focuses the code typed, as a click
would.

### US4 — The agent sets and reads codes (P1)

The agent publishes a review with codes (`codes` in the manifest, or `codes_path` to
`codes.yaml`), or sets them on an existing review (`update_preflight_review_codes`), and reads
replies with codes exactly as typed.

**Acceptance**
1. `update_preflight_review_codes(review_id, codes_path="…/codes.yaml")` sets the model code and
   name, the sub-models, and on each part named in `review_part_keys` its code, name, sub-model
   and bodies.
2. A part key not in the review, a malformed code, or a code given to two parts → 422; an
   unknown review → 404.
3. Setting codes again with the same file changes nothing; a new file replaces the codes.
4. Feedback returns reply bodies unchanged (codes as typed).

## Requirements

- **FR-001** A review holds an optional model code (2–6 of A–Z, 0–9) and name, and a list of
  sub-models `{code, name}`.
- **FR-002** A part holds an optional code (piece `MOD-Pnn` or coupon `MOD-Tnn`), the code of its
  sub-model, a name, and a list of bodies `{code, name, solid_index?, centroid_mm?}`. A code is
  unique among the parts of a review.
- **FR-003** `PUT /preflight-reviews/{id}/codes` takes the content of `codes.yaml` (as JSON) and
  sets all of the above; parts not named keep their codes. Codes can also be given at creation
  (review and parts).
- **FR-004** Codes are shown wherever a part is: parts list grouped by sub-model, 3D hover and
  labels, anchors, plates (object name → part key or code → code).
- **FR-005** Codes in item titles, bodies and replies are links when they resolve in the review.
- **FR-006** A code field focuses a code; focusing highlights its pieces and narrows the list.
- **FR-007** MCP: `update_preflight_review_codes(review_id, codes?, codes_path?)` (YAML or JSON);
  `publish_preflight_review` accepts `codes` / `codes_path`; the import script follows.
- **FR-008** Replies and bodies are stored and returned as typed.
- **FR-009** Tenant isolation as in 012 (no new table); members write, viewers read.

## Success Criteria

- **SC-001** On review 002c1951 with `codes.yaml` applied, every piece shows its code and every
  code cited in the simulation items links to its piece.
- **SC-002** All gates pass.

## Assumptions

- No per-body mesh exists yet: a body or zone code highlights its piece.
- Codes are names the operator and the agent agreed on: not a figure, so storing them follows no
  "derived value" rule; they are replaced as a whole when codes.yaml is applied again.
