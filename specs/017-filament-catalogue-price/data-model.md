# Data Model: Filament Catalogue Price

## filament_catalogue_prices (new, tenant-scoped, RLS)

| Column | Type | Rules |
|--------|------|-------|
| id | UUID PK | |
| tenant_id | UUID FK tenants CASCADE, NOT NULL, indexed | RLS `tenant_isolation` (USING + WITH CHECK), FORCE |
| filament_type_id | UUID FK filament_types CASCADE, NOT NULL, indexed | same tenant (checked in handler) |
| variant | varchar(30) NOT NULL default `refill` | lower-case, trimmed, 1–30 chars |
| amount | Numeric(12,4) NOT NULL | CHECK > 0 |
| currency_code | char(3) NOT NULL | upper-case ISO 4217 letters |
| unit | varchar(10) NOT NULL | CHECK in (`per_spool`, `per_kg`) |
| net_weight_grams | Numeric(10,2) NULL | CHECK `unit <> 'per_spool' OR (net_weight_grams IS NOT NULL AND net_weight_grams > 0)` |
| source_name | varchar(200) NOT NULL | |
| source_url | varchar(500) NULL | http(s) URL |
| observed_at | date NOT NULL | |
| provenance | varchar(20) NOT NULL default `observed` | CHECK in (`observed`, `assumed`, `policy`, `measured`) |
| effective_from | date NOT NULL | = observed_at |
| effective_to | date NULL | CHECK `effective_to IS NULL OR effective_to >= effective_from` |
| superseded_at | timestamptz NULL | NULL = current |
| created_by_user_id | UUID FK users SET NULL, NULL | |
| notes | text NULL | |
| created_at / updated_at | timestamptz | TimestampMixin |

Indexes: unique partial `(tenant_id, filament_type_id, variant) WHERE superseded_at IS NULL`;
`(tenant_id, filament_type_id, variant, effective_from)`.

**Lifecycle**: insert → current. Next insert for the same (type, variant): previous row gets
`superseded_at`, `effective_to = max(new.effective_from − 1 day, previous.effective_from)`; no other
column ever changes. No delete via API (cascade only when the filament type is deleted, which is refused
while a BOM line references it).

**Per gram**: `per_spool`: amount / net_weight_grams; `per_kg`: amount / 1000. Per kg (display):
per gram × 1000.

## model_materials (changed)

| Column | Change |
|--------|--------|
| spool_id | now NULL-able (FK RESTRICT unchanged) |
| filament_type_id | new UUID FK filament_types RESTRICT, NULL, indexed |
| catalogue_variant | new varchar(30) NULL |
| CHECK `ck_model_materials_spool_or_filament_type` | `spool_id IS NOT NULL OR filament_type_id IS NOT NULL` |

Existing rows: unchanged (all have a spool). Downgrade: deletes spool-less lines (reported in the
migration log), drops the columns, restores NOT NULL.

## Resolution (not stored)

`CataloguePerGram` (frozen dataclass, service layer): `price_id`, `filament_type_id`, `label`
(`brand material colour`), `variant`, `amount`, `currency_code`, `unit`, `net_weight_grams`,
`per_gram_books: Optional[Decimal]`, `fx_rate`, `fx_note`, `source_name`, `source_url`, `observed_at`,
`provenance`, `reasons`.

`CostPolicy.catalogue: Mapping[UUID, tuple[CataloguePerGram, ...]]` — in-force prices per filament
type, one per variant, resolved for the policy's `as_of`.

`MaterialPerGram` gains `catalogue: Optional[CataloguePerGram]` and `basis`
(`override` | `spool` | `catalogue` | None).

## Cost breakdown (schema additions)

- `CostLine.basis: Optional[str]` — on `material`/`waste`: `spool`, `catalogue`, `override`, `mixed`.
- `CostBreakdown.catalogue_sources: list[CatalogueSource]` — each price used: `price_id`,
  `filament_type_id`, `label`, `variant`, `amount`, `currency_code`, `unit`, `net_weight_grams`,
  `cost_per_gram` (books), `fx_rate`, `source_name`, `source_url`, `observed_at`, `provenance`.
