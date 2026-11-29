# Feature Specification: GenAI Object Library

**Feature Branch**: `016-genai-object-library`

**Created**: 2026-11-29

**Status**: Draft

**Input**: User description: "Tenant-wide library of reusable reference images ("objets") in the genai layer. Today a GenAIAsset can be reused by id in input_assets but nothing lists, names, tags or browses these assets. Add: a library entry on an asset with name, description, tags and an optional cut-out link to the background-removed version; add an entry from a job output or an upload; list and search the library (API, plus MCP tools: a list tool and an add-to-library tool); a library picker wherever a generation input is chosen (idea, model, product); keep provenance: ai_generated, shows_real_item=false for AI objects, source job. Seed: 4 objects (phone, earbuds case, chalk bag, 1 L bottle), each with photo and cut-out asset ids."

## Context

The operator makes realistic product photos cheaply: each everyday object a product carries (a phone, an earbuds case, a chalk bag, a bottle) is generated once on a white background, cut out with background removal, composited onto a render of the product, and harmonised with one edit. Those object pictures are already stored in Batchivo as generation files (spec 008), but nothing names, lists or finds them: their ids live in a local file on one machine. This feature turns them into a shop-wide library that any idea, model or product can draw from, in the app and through the agent tools (spec 010).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Name a picture and keep it in the library (Priority: P1)

An operator (or the operator's agent) has a picture already stored by the AI layer — a generation result or an uploaded image — and saves it to the shop's object library with a name, a description and tags, optionally linking its cut-out (the background-removed version).

**Why this priority**: Without entries nothing can be listed or picked; this is the core of the library.

**Independent Test**: Add a generation result to the library with a name, tags and a cut-out; read it back and see the name, tags, both pictures and its provenance.

**Acceptance Scenarios**:

1. **Given** a finished generation result, **When** the operator adds it to the library as "Phone" with tags "phone, prop" and its cut-out, **Then** the entry exists with that name, those tags, both pictures, marked as AI-made, as not showing a real item of the shop, and linked to the generation that made it.
2. **Given** an image the operator uploaded, **When** it is added to the library, **Then** the entry exists and is marked as not AI-made unless the operator says the upload is AI-made, in which case it is marked AI-made and as not showing a real item.
3. **Given** a picture already in the library, **When** someone adds it again, **Then** the request is refused and the existing entry is named.
4. **Given** an entry, **When** the operator renames it, edits its description or tags, or changes or removes its cut-out, **Then** the change is saved; **When** the operator removes the entry, **Then** it leaves the library but the stored pictures and their history stay.

---

### User Story 2 - Find an object in the library (Priority: P1)

Anyone in the shop lists the library, searches it by words or filters it by tag, and sees each object's name, thumbnail, tags, cut-out and provenance.

**Why this priority**: The value of a library is finding things again; the agent and the screens both need it.

**Independent Test**: With four entries, search "bottle" and filter by tag "climbing": only the matching entries come back, newest first, with a total count.

**Acceptance Scenarios**:

1. **Given** entries named Phone, Earbuds case, Chalk bag and 1 L bottle, **When** someone searches "chalk", **Then** only Chalk bag is returned.
2. **Given** entries tagged "climbing", **When** someone filters by that tag, **Then** only those entries are returned.
3. **Given** another shop's entries, **When** someone lists or opens the library, **Then** only their own shop's entries are ever visible, and another shop's entry is reported as not found.

---

### User Story 3 - Pick a library object as a generation input (Priority: P2)

Wherever the operator starts a generation that takes input images — on an idea, a model or a product — a "Library" choice opens a searchable grid of library objects; picking one (its photo or its cut-out) adds it to the job's inputs like any other picture.

**Why this priority**: It turns the library into everyday use in the app; the agent can already pass an object by id.

**Independent Test**: Open the generation form on an idea, open the library, pick the cut-out of "Phone": the job's inputs name that picture.

**Acceptance Scenarios**:

1. **Given** the generation form on an idea, model or product, **When** the operator opens the library and picks an object, **Then** it appears among the selected inputs and the job starts with it.
2. **Given** an object with a cut-out, **When** the operator picks it, **Then** they can choose the cut-out or the photo.
3. **Given** a generation result, **When** the operator saves it to the library from the result, **Then** it is named and becomes available in the picker.

---

### User Story 4 - The agent lists and adds objects (Priority: P2)

The operator's agent lists the library (with search and tag filter) and adds a picture to it (a generation result by id, or a local file it uploads first), through the shop's agent tools.

**Why this priority**: The photo workflow is run by the agent; the seed objects are added this way.

**Independent Test**: With an agent token, list the library, then add an asset with a name and cut-out, and list again.

**Acceptance Scenarios**:

1. **Given** a read-only token, **When** the agent lists the library, **Then** it gets the entries; **When** it tries to add one, **Then** the tool is not offered.
2. **Given** a token allowed to spend on generation, **When** the agent adds a local file with a name, **Then** the file is uploaded and the entry is created.

### Edge Cases

- A cut-out that is the entry's own picture, a 3D draft rather than an image, or a picture of another shop is refused.
- An entry whose cut-out picture is later deleted keeps the entry, without cut-out.
- Deleting the generation that made a picture removes that picture and its entry (the picture no longer exists).
- Tags are trimmed, lowercased and deduplicated; empty tags are dropped; too many or too-long tags are refused.
- A blank name is refused.
- A viewer can list and search but cannot add, edit or remove entries.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The shop MUST keep a library of object entries; each entry names exactly one stored AI-layer image (its photo) and belongs to one shop only.
- **FR-002**: An entry MUST have a name (1–120 characters), MAY have a description (up to 2,000 characters) and up to 20 tags (each 1–40 characters, stored trimmed, lowercase, without duplicates).
- **FR-003**: An entry MAY link a cut-out: another stored image of the same shop, distinct from the photo.
- **FR-004**: An entry MUST be creatable from a generation result or from an uploaded image of the same shop; a 3D draft MUST be refused; the same picture MUST NOT be in the library twice.
- **FR-005**: An entry MUST show its provenance: whether it is AI-made, whether it shows a real item of the shop, and the generation that made it (when there is one). A generation result keeps its generation's answer; an upload is AI-made and does not show the real item when the operator says so on adding it, and that answer then stays with the picture.
- **FR-006**: The library MUST be listable newest first with paging and a total, searchable by words in name, description and tags (case-insensitive), and filterable by one tag.
- **FR-007**: An entry MUST be readable, editable (name, description, tags, cut-out, including removing the cut-out) and removable; removing an entry MUST NOT delete its pictures.
- **FR-008**: Every library operation MUST be confined to the caller's shop, enforced by the database as well as by the application; anything of another shop MUST be reported as not found.
- **FR-009**: Reading MUST be open to every member, viewers included; adding, editing and removing MUST need the member role or above.
- **FR-010**: The agent tools MUST offer a library list (read access) and an add-to-library tool (generation access) that accepts either an existing picture id or a local image file.
- **FR-011**: The generation form, wherever it lets the operator pick input images (idea, model, product), MUST offer a searchable library picker that adds the chosen photo or cut-out to the inputs.
- **FR-012**: A generation result shown in the form MUST offer "Save to library" with a name, for members.
- **FR-013**: The four seed objects (phone, earbuds case, chalk bag, 1 L bottle) MUST be added to the operator's library with their photo and cut-out.

### Key Entities

- **Library entry (object)**: a named, described, tagged reference to one stored image of the shop, with an optional cut-out image, who added it and when. Provenance is read from the pictures and their generation, not copied.
- **Stored image** (existing, spec 008): a generation result or an upload; carries whether it is AI-made and whether it shows the real item.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: An operator finds and picks a library object as a generation input in under 20 seconds, without knowing any id.
- **SC-002**: 100% of library requests across two shops return only the caller's own entries.
- **SC-003**: The four seed objects are in the library, each with photo and cut-out, and are listed by the agent tool.
- **SC-004**: Every library endpoint has tests for success, signed-out, invalid input and not-found; all project test, lint and type checks pass.

## Assumptions

- The library holds images only; 3D drafts are out of scope.
- "Object" means a reference image (a prop or carried item), not a product of the shop; the library does not replace product images.
- Removing an entry never deletes files; pictures are deleted with their generation, as today.
- Search over a few hundred entries per shop; no ranking beyond newest first.
- The seed import runs against the operator's local shop with the agent tools once the feature is running there.
