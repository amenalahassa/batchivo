# Feature Specification: Task backlog on an idea

**Feature Branch**: `claude/pensive-carson-f5e633` (merged to main)
**Created**: 2026-11-30
**Status**: Draft
**Builds on**: spec 007 (ideas), 010 (MCP server), 012–015 (preflight review)
**Input**: "add these to the task backlog under this idea" — an idea has only a timeline of
entries (note, link, measurement, decision, image, sketch, generation). Open work is written as
notes starting with « À faire (render) », « À faire (ship) »…, which cannot be ticked off.

## Context

An idea moves through the preflight steps (intent, risk, design, check, slice, simulate, print,
test, render, ship…). Along the way the operator and the agent find work still to do: "render the
sales pictures after the test prints", "write the notice before shipping". Today that work lives in
notes, mixed with observations and decisions, and nothing says whether it was done. The operator
needs a short list per idea that can be ticked off, and the agent needs to read and write that same
list.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - See and tick the idea's tasks (Priority: P1)

On the idea page, a **Tâches** panel lists the idea's tasks. Each task shows a checkbox, its title,
its step (if any) and its status. Ticking the checkbox marks the task done; unticking re-opens it.
By default only unfinished tasks (open or in progress) show; a toggle shows all of them.

**Why this priority**: this is the gap — work that can be seen and closed.

**Independent Test**: create an idea with two open tasks, open the idea page, tick one: it leaves
the default view, the count drops to 1, and "Toutes" shows it ticked with its close date.

**Acceptance Scenarios**:

1. **Given** an idea with tasks "Rendus de vente" (render, open) and "Notice" (ship, done),
   **When** the operator opens the idea page, **Then** the panel shows "Rendus de vente" with the
   tag `render`, and "1 tâche ouverte"; "Notice" shows only after choosing "Toutes".
2. **Given** an open task, **When** the operator ticks it, **Then** it is marked done with a close
   time, and the view updates without a page reload.
3. **Given** a done task shown under "Toutes", **When** the operator unticks it, **Then** it goes
   back to open and its close time is cleared.
4. **Given** a viewer (read-only role), **Then** checkboxes are disabled and no add or edit
   controls show.

---

### User Story 2 - Add, edit and drop tasks in the app (Priority: P1)

The operator adds a task from the panel (title required; optional body, step tag). A task can be
edited (title, body, step, status — including "in progress" and "dropped") and deleted.

**Independent Test**: add "Tester la latte au choc" with step `test`; it appears at the bottom of
the open list; set it to "abandonnée"; it leaves the default view; delete it; it is gone from
"Toutes".

**Acceptance Scenarios**:

1. **Given** an idea, **When** the operator adds a task with an empty title, **Then** it is
   refused with a plain message.
2. **Given** a task, **When** its status is set to dropped, **Then** it gets a close time and is
   shown struck through under "Toutes".
3. **Given** a task, **When** it is deleted, **Then** it no longer shows anywhere.

---

### User Story 3 - The agent manages the backlog (Priority: P1)

Through the Batchivo MCP server the agent can add a task to an idea (`add_idea_task`), list an
idea's tasks with an optional status or step filter (`list_idea_tasks`), and change a task
(`update_idea_task`: title, body, step, status, review item link).

**Independent Test**: call `add_idea_task` on an idea with step `render`, then
`list_idea_tasks(status="open")` returns it, then `update_idea_task(status="done")` closes it and the
app shows it ticked.

**Acceptance Scenarios**:

1. **Given** an idea id, **When** the agent adds a task, **Then** the response carries the task id,
   status `open`, and the task shows in the app.
2. **Given** a task linked to a preflight review item of another idea, **Then** the link is
   refused.
3. **Given** an unknown idea or task id, **Then** the tool reports "not found".

---

### User Story 4 - Existing « À faire » notes become tasks (Priority: P2)

Notes already written as « À faire (…) … » become open tasks of their idea once, with the step taken
from the first word in the parenthesis when it is a known step. The notes stay in the timeline.

**Independent Test**: an idea entry "À faire (render, après essais) : rendus PETG" becomes an open
task titled from its first line with step `render`; running the migration again does not duplicate
it.

**Acceptance Scenarios**:

1. **Given** an entry "À faire (ship) : notice + GPSR", **Then** a task with step `ship`, title
   "Notice + GPSR", body the full note, status open, exists after migration.
2. **Given** an entry "À faire : vérifier" (no parenthesis), **Then** the task has no step.
3. **Given** an entry "À faire (plus tard) …" whose first word is not a known step, **Then** the
   task has no step.
4. **Given** an archived entry, or one that does not start with « À faire », **Then** no task is
   created.
5. The source entries are unchanged.

---

### User Story 5 - Tasks follow the idea to its model (Priority: P3)

A model made from an idea shows the idea's open tasks on its detail page, with the same panel, so
the work still to do (render, ship) is visible where the operator now works.

**Acceptance Scenarios**:

1. **Given** a model converted from an idea with open tasks, **When** the operator opens the model,
   **Then** the Tâches panel shows those tasks and ticking one updates the idea's task.
2. **Given** a model not made from an idea, **Then** no Tâches panel shows.

### Edge Cases

- A task's idea is archived: the tasks remain readable and editable.
- The idea is deleted: its tasks go with it.
- A linked review item is deleted: the task stays, its link is cleared.
- Setting status to the value it already has does not move the close time.
- Moving from done to dropped keeps a close time (re-stamped at the change).
- Step tag outside the known list is refused (422), so filters stay reliable.
- Two shops never see each other's tasks, even with a guessed id.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: An idea MUST hold any number of tasks; a task belongs to exactly one idea and one shop.
- **FR-002**: A task MUST have a title (1–200 characters) and MAY have a body (free text).
- **FR-003**: A task's status MUST be one of open, in progress, done, dropped; new tasks are open.
- **FR-004**: A task MAY carry one step tag from the preflight steps: intent, adopt, clarify, risk,
  plan, sketch, animate, concept, design, check, slice, simulate, print, test, learn, render, ship.
- **FR-005**: A task MAY link to one preflight review item, which MUST belong to a review of the
  same idea, or of the model made from it.
- **FR-006**: A task MUST record when it was created and last changed; moving to done or dropped
  MUST record a close time; moving back to open or in progress MUST clear it.
- **FR-007**: Tasks MUST list open and in-progress first, then by creation order; listing MUST
  filter by status (one or "unfinished") and by step.
- **FR-008**: The operator MUST be able to list, add, edit, change status and delete tasks of an
  idea in the app; a read-only member MUST only see them.
- **FR-009**: The agent MUST be able to add, list (with filters) and update tasks through the MCP
  server, with the operator's permissions.
- **FR-010**: Idea summaries MUST expose the count of unfinished tasks, so the panel header and
  lists can show it.
- **FR-011**: A one-time migration MUST create an open task for every non-archived idea entry
  whose body starts with « À faire », keeping the entry, without duplicates on re-run.
- **FR-012**: A model converted from an idea MUST show that idea's tasks on its page.
- **FR-013**: Tasks MUST be isolated per shop at the database level.

### Key Entities

- **Idea task**: title, body, status, step tag, optional review item link, created / updated /
  closed times, the author, the source entry it was migrated from (if any), shop.
- **Idea** (existing): gains its tasks and an unfinished-task count.
- **Preflight review item** (existing): may be linked from a task.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Marking a task done takes one click from the idea page.
- **SC-002**: 100 % of existing « À faire » notes appear as open tasks after the migration, and
  none twice.
- **SC-003**: The agent can create, find and close a task in three tool calls without reading the
  timeline.
- **SC-004**: The operator sees how many tasks remain on an idea without scrolling its timeline.

## Assumptions

- Tasks are a flat list per idea (no sub-tasks, assignees, due dates or ordering by drag) in this
  version.
- Deletion is a hard delete of the task only; history of a closed task is its close time.
- The migrated task title is the first sentence of the first line after « À faire (…) : »,
  capitalised, at most 200 characters (cut on a word); the full note is kept as the body.
- Step tag parsing takes the first comma-separated word in the parenthesis, lower-cased.
- The model page shows the source idea's tasks; tasks are not copied to the model.
- UI labels are in French, like the rest of the idea page.
