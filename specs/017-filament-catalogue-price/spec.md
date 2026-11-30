# Feature Specification: Filament Catalogue Price

**Feature Branch**: `claude/filament-catalogue-price-62a66e`

**Created**: 2026-11-30

**Status**: Draft

**Input**: User description: "Catalogue price per filament type, used by the cost engine when a model's bill-of-materials line has no physical spool. Effective-dated price on a filament type (amount, currency, unit per spool + net grams or per kg, variant refill / with_spool, source store + URL, observed date, provenance observed), superseded never edited. A bill-of-materials line may reference a filament type instead of a spool, costed at the catalogue price in force, converted to the books currency through the existing exchange-rate path, labelled 'catalogue'; a real spool still wins. One cost implementation. MCP tools for filament types, catalogue prices, BOM lines, cost profile, channel pricing, solve, margin, product cost, tenant currency, sales channels and fee rules. UI shows the catalogue price with source and date, and the catalogue origin on cost lines."

## Context

A filament type (brand + colour + material) today carries no price: price lives only on physical
spools, and the cost engine leaves a bill-of-materials line without a spool uncosted. A shop that
designs a product before owning a spool of every colour it will sell in cannot cost it, and so cannot
price it. Store list prices (e.g. Bambu Lab PETG Basic, 1 kg refill CA$17.99, with spool CA$21.99)
are a known, dated, sourced figure that is good enough to cost from until a real spool exists.

The operator drives Batchivo through an agent that talks only to the Batchivo MCP server; every step
of "enter prices → set the bill of materials → cost → price on a channel → read the margin" must be
reachable through MCP tools.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Record a store price for a filament type (Priority: P1)

The operator records what a filament costs at a store: CA$17.99 for a 1000 g refill of Bambu PETG
Basic Black, observed on Bambu's Canadian store on 2026-11-30, with the store's URL. Later the store
changes the price; the operator records the new price and the old one stays in the history.

**Why this priority**: without a price on the filament type nothing else can be costed.

**Independent Test**: set two successive prices on one filament type and variant; the current price is
the newer one, the history lists both, and the earlier record is unchanged.

**Acceptance Scenarios**:

1. **Given** a filament type with no price, **When** the operator records CA$17.99 per spool of
   1000 g, variant `refill`, source "Bambu Lab CA store" + URL, observed 2026-11-30, **Then** the
   filament type shows that price as current, with its source and date, and a per-kilogram figure
   of CA$17.99.
2. **Given** that price, **When** the operator records CA$16.99 for the same variant observed
   2026-12-15, **Then** the current price is CA$16.99 from 2026-12-15, the CA$17.99 record still
   exists unchanged and is closed the day before.
3. **Given** a `refill` price, **When** the operator records a `with_spool` price, **Then** both are
   current at once, one per variant.
4. **Given** any request, **When** the amount is zero or negative, the currency is not a 3-letter
   code, or a per-spool price has no net weight, **Then** it is refused with a reason.

---

### User Story 2 - Cost a model from catalogue prices (Priority: P1)

The operator adds a bill-of-materials line to a model that names a filament type and a weight instead
of a spool (3514.6 g of PETG Basic Black). The model's and product's cost now include that filament,
costed at the catalogue price in force, converted into the shop's books currency, and the cost
breakdown says the figure came from the catalogue, from which store and when.

**Why this priority**: this is the point of the feature — pricing a product before owning the spools.

**Independent Test**: a model with one spool-less line of 1000 g on a filament type priced at 20.00
per 1000 g costs 20.00 of material; the material line is labelled as costed from the catalogue, with
provenance `observed` and the observation date.

**Acceptance Scenarios**:

1. **Given** a filament type priced in the books currency, **When** a model has a spool-less line on
   it, **Then** the material cost is weight × price ÷ net grams, divided by items per plate as for
   any other line.
2. **Given** a price in another currency (CAD) than the books (GBP), **When** a rate is recorded,
   **Then** the line is converted at the rate in force on the costing date; **When** no rate is
   recorded, **Then** the line is not costed and the breakdown says why (never treated as parity).
3. **Given** a line that names both a spool and a filament type, **Then** the spool's landed cost is
   used and the catalogue price is ignored.
4. **Given** a spool-less line whose filament type has no price in force on the costing date,
   **Then** the cost is reported incomplete with a reason, not costed at zero.
5. **Given** a type with both `refill` and `with_spool` prices, **When** the line names no variant,
   **Then** the cheapest per-gram current variant is used and the breakdown names it; **When** the
   line names a variant, that variant is used.
6. **Given** the catalogue price changes, **When** the cost is read again, **Then** it reflects the
   new price (nothing cached).

---

### User Story 3 - Do all of it through the agent (Priority: P1)

The operator's agent, which has only the MCP server, creates ~120 filament types in bulk, records
their catalogue prices, sets a model's bill of materials and cost profile, creates a channel price,
solves a price for a target margin, reads the margin and the product cost, and switches the shop's
books currency.

**Why this priority**: the operator has no other route into the app for this work.

**Independent Test**: each tool, called against the API, performs its operation and returns the
API's answer; errors come back as readable messages.

**Acceptance Scenarios**:

1. **Given** a list of 40 colours, **When** the agent calls the bulk filament type tool, **Then**
   all are created (or reported as already existing) in one call.
2. **Given** a filament type, **When** the agent sets a catalogue price, **Then** the price is
   recorded as in User Story 1.
3. **Given** a model, **When** the agent adds a line by filament type, **Then** the line is created
   and appears in the model's cost.
4. **Given** a product on a channel, **When** the agent solves and reads the margin, **Then** it
   receives the same figures the screens show.

---

### User Story 4 - See catalogue prices and catalogue-costed lines on screen (Priority: P2)

On the filament type screen the operator sees each type's current catalogue price, its source (as a
link) and its date. On a model's bill of materials and in a cost breakdown, a line costed from the
catalogue is marked "catalogue".

**Why this priority**: the agent can do everything; the screens make it trustworthy to a human.

**Independent Test**: render the filament type list with a priced type and see price, source and
date; render a breakdown whose material line came from the catalogue and see the marker.

**Acceptance Scenarios**:

1. **Given** a priced filament type, **When** the operator opens the filament types screen,
   **Then** the price, currency, unit, variant, source and observed date are visible.
2. **Given** a model whose line is spool-less, **When** the operator opens the model, **Then** the
   line shows the filament type instead of a spool and is marked "catalogue".

### Edge Cases

- Two prices for the same type and variant observed the same day: the later recorded one supersedes;
  the earlier is closed on that day (zero-length validity is allowed, history kept).
- A price recorded with an observed date earlier than the current one: refused — history is not
  rewritten backwards.
- A filament type deleted while a line references it: refused while referenced.
- A spool-less line moved to a production run: production consumes spools, so a run started from a
  model with spool-less lines needs a spool chosen for those lines; the catalogue line never deducts
  inventory.
- A line naming neither a spool nor a filament type: refused.
- Price per kg with a net weight given: the net weight is ignored for costing (kept for reference).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: A filament type MUST be able to carry catalogue prices, each with amount (exact
  decimal, > 0), currency (ISO 4217 code), unit (`per_spool` with net filament grams > 0, or
  `per_kg`), variant (free short text, default `refill`), source name, source URL (optional),
  observed date, provenance (default `observed`), and an effective-from / effective-to period.
- **FR-002**: Recording a price for a (filament type, variant) MUST close the current one the day
  before the new one's observed date (or the same day when equal) and MUST NOT modify any other
  field of an existing price. Prices MUST NOT be editable or deletable through the API.
- **FR-003**: The system MUST list a filament type's price history and its current price per variant,
  and include the current prices when listing filament types.
- **FR-004**: Prices MUST be tenant-scoped and isolated by row-level security.
- **FR-005**: A bill-of-materials line MUST reference a spool, or a filament type, or both; at least
  one is required. It MAY name a catalogue variant.
- **FR-006**: A line with a spool MUST cost at the spool's landed cost (unchanged behaviour). A line
  with an operator per-gram override MUST cost at the override (unchanged).
- **FR-007**: A line with only a filament type MUST cost at the catalogue price in force on the
  costing date (named variant, else cheapest per gram), converted to the books currency at the rate
  in force that day; with no price or no rate the line MUST be reported incomplete with a reason.
- **FR-008**: A catalogue-costed line's provenance MUST be the price's provenance and observed date,
  and the breakdown MUST state which lines were costed from the catalogue (filament type, variant,
  price, source, date).
- **FR-009**: Every cost read (model cost, product cost, margin, solve, scenarios, queue) MUST use
  the same resolution; there is one calculation.
- **FR-010**: The MCP server MUST expose tools for: listing and bulk-creating filament types;
  setting and listing catalogue prices; adding and removing model bill-of-materials lines (by spool
  or filament type); setting a model's cost profile; creating a product price on a channel; solving a
  channel price; reading a channel margin; reading a product cost; updating tenant settings including
  currency; listing and creating sales channels; listing and creating fee rules.
- **FR-011**: The filament type screen MUST show the current catalogue price(s) with source and date;
  the model bill of materials MUST show spool-less lines and mark them "catalogue".
- **FR-012**: Existing data MUST survive the schema change unchanged; existing lines keep their
  spool and cost exactly as before.

### Key Entities

- **Filament catalogue price**: one observed price of one filament type variant at one store, valid
  over a period; immutable once written except for closing its period.
- **Bill-of-materials line**: now references a spool and/or a filament type (+ optional variant).
- **Cost line provenance**: gains a "catalogue" basis listing which filament types were priced from
  the catalogue.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A product whose filament exists only as catalogue prices gets a complete make-cost,
  margin and solved price with no spool in inventory.
- **SC-002**: 120 filament types and their prices can be entered by the agent in under 10 tool calls
  for types (bulk) plus one call per price.
- **SC-003**: Every catalogue-costed figure on screen and in tool output shows its source and date.
- **SC-004**: All existing costs are identical before and after the change (regression suite green).

## Assumptions

- The costing date is "today" unless a caller passes another; catalogue prices and exchange rates are
  resolved for that date.
- Store prices are entered in the store's currency; conversion happens only at costing time.
- No shipping, tax or remainder allocation applies to catalogue prices (they are list prices); the
  operator's override per line remains available.
- Real catalogue data and tenant settings are entered afterwards by the operator's agent, not by this
  feature.
