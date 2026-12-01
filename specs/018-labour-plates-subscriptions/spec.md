# Spec 018 — Labour per plate of a multi-plate run; business subscriptions in overhead

**Status**: built on branch `feat/labour-plates-subscriptions` · **Date**: 2026-11-30

## Why

Pricing the modular shoe rack (model SCH, 28 plates for one rack) showed two gaps:

1. The engine charged `labor_hours_per_plate / prints_per_plate`, assuming one item
   is one plate. A 28-plate item is set up 28 times per item; that labour was missing.
2. The operator's recurring business subscriptions (e.g. an AI assistant
   subscription) were not in costs except as part of a hand-typed overhead pool.

## Requirements

### Plates per run

- **FR-1** `models.plates_per_run`: integer ≥ 1, default 1, CHECK in the database.
- **FR-2** Handling labour per item =
  `labor_hours_per_item + labor_hours_per_plate × plates_per_run / prints_per_plate`.
  A missing, zero or negative count reads as one plate.
- **FR-3** Print time, bill-of-materials weights and purge on the model remain the
  whole run's figures and are not multiplied.
- **FR-4** Provenance: registered input (`model.plates_per_run`, not learnable);
  a member writes it through `PUT /models/{id}/cost-profile`, recorded `measured`.
  The handling line is as weak as the plate count when the count is above one.
- **FR-5** Exposed by `get/set_model_cost_profile` (API + MCP) and the cost-profile
  form. Assembly stays in `labor_hours_per_item` / `finishing_hours_per_item`; the
  form says so.

- **FR-5a** A cost-profile write may say a figure is an estimate:
  `sources: {field: "measured" | "assumed"}`, default `measured`. Only profile
  figures this write sets may be named (else 422); `observed`/`policy` are refused.
  Exposed in the MCP `set_model_cost_profile` (`fields.sources`) and as a
  "These figures are estimates" checkbox in the form.

### Recurring business costs

- **FR-6** Table `recurring_costs` (tenant_id, RLS forced): name, amount (Numeric,
  > 0), currency_code, period (`monthly` | `yearly`), provenance (`observed` |
  `assumed` | `policy`), effective_from/effective_to, superseded_at, series_id.
- **FR-7** Insert-only: a change of price supersedes the current version of the
  series (closed the day before, or the same day for a same-day correction); ending
  a cost closes its current version. A change dated before the version in force, or
  to a closed version, is refused (409).
- **FR-8** For a costing date, each series' version in force is converted to the
  books currency at that date's rate (`currency_edge.recurring_cost_to_books`).
  No rate → reported incomplete, never parity.
- **FR-9** Under `per_machine_hour`, the monthly sum ÷ `expected_monthly_machine_hours`
  is charged per machine-hour as its own at-risk line `overhead_subscriptions`
  beside the pool's `overhead` line; the breakdown lists each cost and its share
  per unit (`recurring_costs`). Under `percentage` they are not absorbed.
  The flat legacy `overhead_cost` includes both lines.
- **FR-10** Resolved once per cost read in `resolve_cost_policy` onto the frozen
  `CostPolicy.recurring`; the engine issues no query (Constitution III).
- **FR-11** API `/api/v1/recurring-costs`: `GET` (list + overhead summary, `as_of`,
  `include_history`), `GET /{id}`, `POST` (create), `POST /{id}/supersede`,
  `POST /{id}/end`. Reads: every role. Writes: admin/owner. Token scopes read/write.
- **FR-12** MCP tools: `list_recurring_costs`, `add_recurring_cost`,
  `supersede_recurring_cost`, `end_recurring_cost`.
- **FR-13** Settings → Pricing → "Business subscriptions" panel.

## Non-goals

- No real subscription data is entered by this change.
- `PRICING_ENGINE_REV` is unchanged: with no recurring cost and one plate per run
  every figure is identical to before.

## Migration

`labour_plates_recurring_costs_v1` — adds the column (default 1, no cost moves)
and the empty table.
