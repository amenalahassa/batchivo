# Implementation Plan: Names and codes in the Preflight review (014)

**Spec**: `spec.md` · builds on 012/013 · convention: `.claude/skills/preflight/kb/nomenclature.md`

## Data model (migration `preflight_review_codes_v1` after `preflight_sim_review_v1`)

- `preflight_reviews`: `model_code` String(6), `model_name` String(200), `submodels` JSON list
  (`[{code, name}]`, default `[]`).
- `preflight_review_parts`: `code` String(32), `name` String(300), `submodel_code` String(32),
  `bodies` JSON list (default `[]`); partial unique index `(review_id, code) WHERE code IS NOT NULL`.
- No new table: RLS is unchanged.

## API

- `ReviewCreate`/`ReviewUpdate`: `model_code`, `model_name`, `submodels`.
- `PartIn`: `code`, `name`, `submodel_code`, `bodies`.
- `PUT /preflight-reviews/{id}/codes` — body `CodesIn` = codes.yaml as JSON:
  `{model{code,name}, submodels[{code,name,pieces[]}], pieces[{code,name,submodel?,bodies[]}],
  tests[{code,name}], review_part_keys{key: code}}` → `ReviewDetail`. Token policy: write.
- Responses: `PartResponse` + `code`, `name`, `submodel_code`, `bodies`; `ReviewDetail` /
  `ReviewSummary` + `model_code`, `model_name`; detail + `submodels`.

Patterns: model `^[A-Z0-9]{2,6}$`; sub-model `^MOD-S\d+$`; piece `^MOD-P\d{2,3}$`; coupon
`^MOD-T\d{2,3}$`; body `^<piece>\.\d+$`. Every code starts with the model code when one is set.

## MCP

- `update_preflight_review_codes(review_id, codes=None, codes_path=None)` reads YAML/JSON.
- `publish_preflight_review(..., codes=None, codes_path=None)`; `publish_review` PUTs the codes
  after the parts exist and before items.

## Frontend

- `reviewCodes.ts`: `CODE_IN_TEXT` regex, `resolveCode(review, code)` → `{code, title, partKeys}`,
  `allCodes(review)`, `partCodeLabel(part)`, `objectPart(review, objectName)`, `groupBySubmodel`.
- `CodeText` component: splits text, renders resolvable codes as buttons.
- `ItemCard`: title, body and thread through `CodeText`; prop `onCode`.
- `ReviewPage`: code field (datalist), `codeFocus` state → highlight + narrowed list + scope chip;
  parts list grouped by sub-model with codes.
- `ReviewAssemblyView`: `highlightKeys` prop, hover overlay "code · name", "Codes" labels toggle.
- `SliceView` plate cards: codes of the plate's objects.
- `placeLabelFor`: part anchors as "CODE · label".

## Tests

pytest: codes endpoint (200/401/403 viewer/404/422 ×4/409?), create with codes, idempotence,
migration up/down, feedback as typed; MCP tool YAML/JSON and publish. vitest: reviewCodes,
CodeText, ItemCard links, ReviewPage focus by link and by field, grouping, plate codes.
