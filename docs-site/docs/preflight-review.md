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

## For the agent (MCP)

| Tool | Does |
|------|------|
| `publish_preflight_review` | Publishes a whole review from a manifest (parts and meshes, sliced files, items and anchors). |
| `upload_preflight_review_part`, `upload_preflight_review_slice`, `add_preflight_review_items` | Add to an existing review. |
| `reply_preflight_review_item` | Replies in an item's thread (marked *agent*). |
| `get_preflight_review`, `list_preflight_reviews` | Read reviews. |
| `get_preflight_review_feedback` | Reads the replies and decisions made since a given time. |

Deciding on an item and deleting a review need a signed-in person: an API
token cannot do either. The agent proposes; you decide.

From a shell, `backend/scripts/import_preflight_review.py` publishes a
manifest the same way (`--api`, `--token` or `BATCHIVO_API_TOKEN`,
`--idea-id`).
