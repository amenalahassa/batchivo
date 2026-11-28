# Feature Specification: Preflight visual review — findings anchored on the model and the sliced plates

**Feature Branch**: `main` (spec 012, direct to main per CLAUDE.md)

**Created**: 2026-11-27

**Status**: Draft

**Input**: User description (relayed by the session that ran `/preflight check` on the user's Fusion
design "Climbing Bag Holder_v3"):

> Extend Batchivo (FastAPI `backend/` + React `frontend/`) with a visual review interface for
> Preflight analyses. The user is visual: they want to see comments, suggestions and corrections
> directly on the model, and answer them.
> 1. 3D view — a 3D viewer of the model, split by part or print unit. Each finding is a comment
>    anchored on the part (3D point or highlight) with severity, kb rule and measured value.
>    Correction suggestions are listed below, each linked to its part (a click highlights it).
> 2. Sliced view — same on the slicing result: per plate, a layer preview or the plate image,
>    time, grams and supports. Comments anchored on a plate, an object or a layer.
> 3. Review flow — on each comment or suggestion the user can reply (thread), accept or reject.
>    The status is stored, timestamped and attributed to its author.
> 4. Agent writing — Batchivo MCP tools so the Preflight agent publishes an analysis (model,
>    parts, anchored findings, suggestions, slicing results) and later reads the user's replies
>    and decisions.
> Constraints: tenant_id + RLS on every new table; `get_current_tenant`; an Alembic migration
> that preserves existing data; tests 200/401/422/404 per endpoint, vitest; clean lint and
> typecheck; plug into ideas and design briefs, MCP tools, and `image_storage.py`.
> Demo data: `preflight/work/porte-sac-v3/` (check.md with 10 findings and 10 suggestions,
> measures.json, units.json, source STLs and STEP, slice_PLA.json and the `*.gcode.3mf` plates).
> Done when the user can open the porte-sac v3 in the app, see each finding on the right part
> and the right sliced plate, reply, accept or reject it, and the agent can read those decisions
> back through MCP. The interface is in French.

## Clarifications

### Session 2026-11-27

No question was put to the user: the relaying session gave the scope, the constraints and the
done-criterion in full. Choices made from the context are listed under Assumptions.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - See each finding on the part it concerns (Priority: P1)

The operator opens the Preflight review of a design (from the idea it belongs to, or from the list
of reviews) and sees the model in 3D, assembled from its parts or print units. Each finding is a
numbered pin on the part it concerns, coloured by severity; hovering or selecting it shows the
finding, the kb rule it cites (e.g. `fit.snap.strain`) and the measured value. Selecting a part
highlights it and filters the list to its findings. Suggestions are listed under the viewer; a
click on one highlights its part and points at it.

**Why this priority**: it is what replaces reading `check.md`: the operator sees where each
problem is, which is the whole point of the feature.

**Independent Test**: publish a review with three parts and two findings anchored on two parts;
open it; each pin sits on its part, the part list highlights the right part, and a click on a
suggestion highlights its part.

**Acceptance Scenarios**:

1. **Given** a review whose finding n° 3 is anchored on unit 0 at a point, **When** the operator
   opens the 3D view, **Then** a pin "3" in the high-severity colour sits at that point on unit 0
   and its card shows the rule id and the measured value.
2. **Given** the review, **When** the operator clicks suggestion n° 4, **Then** the part it is
   linked to is highlighted in the viewer and the other parts are dimmed.
3. **Given** a finding anchored on a part with no point, **When** the review is shown, **Then** the
   whole part is highlighted when the finding is selected, and the finding is listed with its part.
4. **Given** a part stored on its own (not placed in the assembly, e.g. a joint pair), **When** the
   operator selects it, **Then** the viewer shows that part alone with its pins.

---

### User Story 2 - Reply to, accept or reject each finding and suggestion (Priority: P1)

On every finding, suggestion or open question, the operator can write a reply (a thread, oldest
first), accept it or reject it (with an optional reason), or reopen it. Each reply and each
decision records who made it and when. The review shows how many items are open, accepted and
rejected.

**Why this priority**: the done-criterion is that the user can answer and decide; without it the
review is read-only.

**Independent Test**: on one finding, post a reply, then accept it; reload; the thread shows the
reply with author and time, the finding shows "Validé" with who and when, and the history lists
the decision.

**Acceptance Scenarios**:

1. **Given** an open finding, **When** the operator accepts it, **Then** its status is "accepted",
   the decision is stored with the operator's name and the time, and the counters change.
2. **Given** an accepted finding, **When** the operator rejects it with the reason "déjà corrigé",
   **Then** the status is "rejected", the reason appears in the thread, and the earlier decision
   is still listed in the history (nothing is overwritten).
3. **Given** a viewer-role user, **When** they open the review, **Then** they can read everything
   but have no reply, accept or reject action.

---

### User Story 3 - See the findings on the sliced plates (Priority: P2)

The sliced view lists the plates of the review (grouped by slicing variant, e.g. "avec supports" /
"sans supports"), each with its slicer image, print time, filament weight, whether supports were
used and the slicer's warnings. Opening a plate shows its toolpaths with a layer slider. Findings
anchored on the plate, on an object of the plate or on a layer are pinned there: an object anchor
outlines the object's footprint on the bed, a layer anchor moves the slider to that layer.

**Why this priority**: the slicing result is half of the analysis (time, grams, supports), but the
3D view already carries most findings.

**Independent Test**: publish a review with one sliced file of two plates and a finding anchored on
object "o_Bone_Corps1.stl" of plate 1; open the sliced view; plate 1 shows its image, time and
grams; selecting the finding outlines the bone footprints in the toolpath view.

**Acceptance Scenarios**:

1. **Given** a sliced file with 3 plates, **When** it is published, **Then** the review lists
   3 plates with the time, weight and support flag the slicer recorded for each.
2. **Given** a finding anchored on layer 12 of a plate, **When** the operator selects it, **Then**
   the layer slider moves to layer 12.
3. **Given** a finding anchored on a plate and on a part, **When** it is shown in either view,
   **Then** it is the same item, with the same thread and status.

---

### User Story 4 - The Preflight agent publishes a review and reads the answers back (Priority: P1)

The Preflight agent, through the Batchivo MCP server, creates a review (title, idea or model it
belongs to, report summary), uploads the parts' meshes and the sliced files, adds findings,
suggestions and questions with their anchors, and later reads the review back with each item's
status, decision history and thread — or only what changed since a given time. It can also reply
in a thread (to answer a question the operator asked).

**Why this priority**: without it the review has no producer, and the agent cannot act on the
operator's decisions.

**Independent Test**: with an API token, call the MCP tools to create a review, upload one STL and
add one finding; accept the finding in the app; call the feedback tool; it returns the finding as
accepted by the operator, with the time.

**Acceptance Scenarios**:

1. **Given** a token with `write` scope, **When** the agent publishes a review with items and
   anchors in one call, **Then** every item and anchor is stored, and an anchor naming a part key
   or plate that does not exist is refused with a message naming it.
2. **Given** a token with `read` scope only, **When** the agent tries to publish, **Then** it is
   refused; reading the review and its feedback works.
3. **Given** decisions and replies made after time T, **When** the agent asks for feedback since T,
   **Then** it receives exactly those events, oldest first.

---

### User Story 5 - The porte-sac v3 is the first real review (Priority: P2)

The porte-sac v3 analysis (10 findings, 10 suggestions, 3 open questions, 13 print units plus the
joint pair, 8 sliced files totalling 10 plates) is imported into the operator's shop and attached
to the idea it came from, with every finding anchored on its unit and its plate.

**Why this priority**: it is the done-criterion and proves the model on real data.

**Independent Test**: run the import against a local backend; open the review; finding n° 3
(plateau du sac) is on unit 0 at the bag support and on object "o_Bag_support_Corps3.stl" of the
"2 cadre" plates.

### Edge Cases

- A mesh too large for the browser: the existing viewer caps (spec 004) apply and say so.
- A sliced file that is not a Bambu `.gcode.3mf` (no `Metadata/plate_N.gcode`): refused at upload
  with a message saying what is expected.
- A part file that is not an STL: refused at upload.
- An anchor naming an object that the plate does not list: refused.
- Deleting a review: its parts, plates, items, anchors and thread go with it (members and above).
- An item deleted or edited by the agent after the operator decided on it: items are not edited
  by the agent once decided; the agent adds a new item instead (history stays readable).
- Two people deciding at once: the last decision wins as the current status; both stay in the
  history.

## Requirements *(mandatory)*

### Functional Requirements

**Review**

- **FR-001**: A review MUST belong to one shop and MAY be attached to an idea, a model, or both;
  it carries a title, a source label (e.g. "Fusion · Climbing Bag Holder_v3 v19"), a short
  summary and the full report text (Markdown).
- **FR-002**: Reviews MUST be listable (newest first, filterable by idea and model) and shown on
  the idea's page as a link.

**Parts and plates**

- **FR-003**: A review MUST hold parts: a key unique within the review, a French label, a kind
  (print unit or part), whether it is placed in the assembly (its coordinates are the assembly's)
  or stands alone, its members and figures (volume, size) as given, and its mesh file (STL).
- **FR-004**: A review MUST hold sliced files (Bambu `.gcode.3mf`), each with a label and a
  variant (e.g. with/without supports). On upload the system MUST read each plate's print time,
  filament weight, support flag, warnings, object list with footprints, and slicer image from the
  file itself, and list them as the review's plates.
- **FR-005**: Files MUST be stored through the shop's existing file storage
  (`image_storage.py`, local or S3) and served only to signed-in users of the shop.

**Items and anchors**

- **FR-006**: A review MUST hold items of kind finding, suggestion or question, each with a number
  (unique per kind within the review), a title, a body, a severity (blocking, high, medium, low,
  info), the kb rule ids it cites, the measured value as text, and for a suggestion the finding(s)
  it answers.
- **FR-007**: An item MAY have several anchors. An anchor targets a part (optionally a 3D point and
  normal in the part's coordinates) or a plate (optionally an object name of that plate and/or a
  layer number). Anchors MUST reference parts and plates of the same review.

**Review flow**

- **FR-008**: Members and above MUST be able to reply to an item, accept it, reject it (optional
  reason) or reopen it. Each action MUST be stored as an event with its author, the time and,
  for a decision, the status before and after.
- **FR-009**: The item's current status, the time it was set and who set it MUST be shown; the
  history of decisions MUST never be rewritten.
- **FR-010**: Viewers MUST be able to read reviews, items, threads and files, and MUST NOT be able
  to reply or decide.
- **FR-011**: An event MUST record whether it came from the app or from an agent (API token).

**Agent (MCP)**

- **FR-012**: The MCP server MUST offer tools to: publish a review with items and anchors; upload a
  part mesh; upload a sliced file; add items to an existing review; get a review (with items,
  status, threads); list reviews; get feedback events since a time; reply in a thread.
- **FR-013**: The API token policy MUST allow these routes (read scope for reads, write scope for
  writes), like the other Preflight routes.

**Interface**

- **FR-014**: The review page MUST be in French and offer two views, "Modèle 3D" and "Tranchage",
  a part/plate list, the items list grouped by kind with counters by status, and the full report.
- **FR-015**: In the 3D view, selecting an item MUST highlight its anchored part(s) and show its
  pin(s); selecting a part MUST filter the items to it.

### Key Entities

- **Preflight review**: one analysis of a design — title, source, summary, report, idea/model link,
  author, created time.
- **Review part**: a mesh of the review (print unit or part), with key, label, placement, members,
  figures and file.
- **Review slice file**: an uploaded sliced project with its label and variant.
- **Review plate**: one plate of a slice file — index, time, weight, supports, warnings, objects
  with footprints, image.
- **Review item**: a finding, suggestion or question — number, title, body, severity, rule ids,
  measured value, linked findings, current status (open/accepted/rejected) with who and when.
- **Review anchor**: where an item sits — a part (point, normal) or a plate (object, layer).
- **Review event**: a reply or a decision on an item — author, source (app/agent), time, text,
  status before/after.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: For the porte-sac v3, 10 of 10 findings are pinned on the unit named in the report,
  and every finding the report ties to a slicing plate is pinned on that plate.
- **SC-002**: The operator can answer and decide on an item in at most two clicks plus typing,
  without leaving the 3D view.
- **SC-003**: An accept/reject made in the app is returned by the agent's feedback tool on its
  next call, with author and time.
- **SC-004**: The review of the porte-sac v3 (≈ 110 k triangles across 14 parts) opens and becomes
  interactive in under 5 seconds on the operator's workstation.
- **SC-005**: No review data of one shop is readable from another (RLS and tenant filters tested).

## Assumptions

- Reviews are a new aggregate rather than typed model-file notes (spec 009): the porte-sac is still
  an idea with no model, a review spans many meshes and plates, and its items need threads and
  accept/reject, which notes do not have. Typed notes stay as they are.
- The demo data folder `preflight/` is git-ignored; the import is a script fed by a small manifest
  (committed with the spec) that maps each finding to its units and plates.
- Geometry (points, sizes) is not money: floats are fine. Slicer times and weights are measured
  figures read from the file and shown as given; they are not prices and feed no costing.
- The slicer's figures are stored at upload because the uploaded file is immutable; they are a
  reading of that file, not a derived business figure.
- The UI language of the new pages is French; the rest of the app is unchanged.
