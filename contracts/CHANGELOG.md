# Contract changelog

Newest first. A promotion is recorded here in the same pull request that
changes the decorator, `stable.txt`, `not_implemented.txt` or
`openapi.foundation.json`.

## 2026-12-23 - spec 015 US1 contract change (T029)

- **Five new operations, promoted to `stable` in the same change: the
  `sales-estimates` CRUD** (`GET`/`POST /sales-estimates`,
  `GET`/`PATCH`/`DELETE /sales-estimates/{id}`), the twelfth market-data
  dimension (spec 015 T026/T029). Stable because its table, RLS and tests
  exist: `sales_estimates` lands in migration `0063`,
  `supabase/tests/525_sales_estimates.sql` and
  `apps/api/tests/integration/test_sales_records.py` pass.
- **Additive changes to existing stable operations**:
  - `GET /revenue` gains `category_id`, `basis`, `level` (`company` or
    `product`), `convertible`, and `granularity` + `period_start` filters
    (contracts/http-api.md §3); its `company_id` filter now reads
    `revenue.company_id`, so company-level rows are returned too.
  - `POST /revenue` accepts `company_id` and `basis`; `product_id` is optional
    (one of company and product is required). `PATCH /revenue/{id}` accepts
    `basis`; the company and the product are fixed at creation.
  - `GET /revenue` and `GET /sales-estimates` rows carry `base_amount` (null
    when not approved or not convertible) and the page carries
    `unconvertible`, the count of approved matching rows with no usable rate.
- **The period filter** of `GET /revenue` and `GET /sales-estimates` takes
  `granularity` and `period_start` together and matches that one label. A date
  that does not start its period is `analysis_period_invalid`; one parameter
  without the other is `validation_failed`.
- **New component schemas** for the sales-estimate request/response/page
  models; the revenue models gain the two fields.
- **Compatibility: `product_id` in revenue responses can now be null.** It always
  had a value before. A client that reads revenue must accept a row with no
  product: it is a company-level figure. No screen reads revenue yet.
- No operation was removed or demoted, and every earlier request stays valid.

## 2026-12-23 - spec 015 foundational contract change (T020)

- **One new operation, promoted to `stable` in the same change:
  `GET /product-categories`** (spec 015 T015), returning
  `{items: [{id, name}], next_cursor}`. It is stable because its table, RLS
  and tests exist: `product_categories` lands in migration `0059`, its Viewer
  rule in `0061`, and `apps/api/tests/integration/test_product_categories.py`
  plus `supabase/tests/500_product_categories.sql` pass.
- **Additive query parameters on existing stable operations** (all optional):
  `GET /prices` and `GET /locations` now return at most 50 rows by default
  (maximum 200); clients follow `next_cursor` for the rest, and `total` is the
  full count. The other operations keep their behaviour.
  - every generic dimension list gains `approved_only` (with `total` in the
    response when true); `products` gains `category_id`; `features` gains
    `category_id` and `name`; `reviews` gains `category_id`; `market-share`
    gains `category_id` and `overall`; `headcount` gains `latest`.
  - `GET /prices` gains `product_id`, `category_id`, `uncategorised`,
    `in_force_on`, `convertible`, `approved_only`, `limit` and `cursor`, and
    always returns `total` beside the page (research R15, closing A30).
  - `GET /locations` gains `has_coordinates`, `approved_only`, `limit` and
    `cursor`, and always returns `total` beside the page.
- **Additive body/response fields**: `market-share` accepts `category` (text)
  and returns `category` and `category_id`; `products` returns `category_id`
  (read-only, set by the category trigger).
- **New component schemas** `ProductCategory` and `ProductCategoryPage`; the
  eleven dimension page models gain an optional `total` (omitted unless
  `approved_only=true`).
- **New problem slugs**, all 422: `period_label_invalid`, `date_range_invalid`,
  `company_mismatch`, `sales_detail_required`, `category_requires_company`
  (contracts/sql-interface.md §4).
- No operation was removed, retyped incompatibly or demoted.

## 2026-12-17 - Wave 5a contract freeze: market data and analysis promoted to `stable`

- **62 operations promoted from `draft` to `stable`** in one deliberate
  freeze (`stable.txt`, the operation decorators, the regenerated
  `openapi.foundation.json` and `packages/api-client`):
  - 60 market-data operations (spec 004 T035): `companies` and the eleven
    dimensions, five operations each (list, read, create, update, delete),
    including the pre-existing `/prices` and `/locations` reads that shared
    their templates.
  - `GET /analysis/comparison` and `GET /analysis/dashboard/executive`
    (spec 010 T091), now that their tables and RLS exist and their pgTAP
    files pass.
- **The three review-lifecycle operations of spec 005 stay `draft`** --
  `GET /reviews/queue`, `POST /reviews/bulk-approve` and
  `POST /reviews/{dimension}/{id}/transition`. This is a decision, not an
  omission: two behaviours are still pinned to interim facts owned by later
  specs. The in-scope Field Supervisor correction needs spec 008's
  `app.in_assigned_scope`, and an eligible AI auto-approval needs spec 007's
  first AI row. Their carried obligations are recorded in the input briefs
  (`docs/feature-briefs/005-ai-extraction-review.md` and
  `011-field-operations.md`).
- **The two reserved problem slugs are discharged.** `self_approval_forbidden`
  and `invalid_transition` were reserved by spec 001 `http-api.md` §4 for spec
  005; spec 005 implemented both, and they appear in the frozen document on
  the operations that can return them. No new slug is introduced by this
  freeze.
- `contracts/not_implemented.txt` is unchanged: the only stable operations not
  implemented are still the five invitation operations of spec 002.
- **422 bodies are published per operation**: the validation problem, or the
  named 422 slugs that operation itself declares (`x-problems`). An operation
  that cannot answer `expected_base_currency_required` no longer advertises it.
- **409 bodies declared per operation**: each write publishes the named 409s it
  can answer (`own_company_exists`, `duplicate_sku`, `duplicate_fx_rate`,
  `base_currency_moved`, `company_in_use`, `region_in_use`,
  `invalid_transition`, and the mapper's generic `conflict`), merged with what
  the operation already declared rather than overwriting it.
- **The promotion gate, stated in full.** The constitution's rule is that a
  route is `stable` once its tables and RLS exist, and both conditions hold
  (the five analysis pgTAP files pass). The automated US9-US14 verification is
  the wave-4 record: `uv run pytest apps/api` **1488 passed / 4 skipped** and
  pgTAP **61 files / 977 tests** (`specs/010-comparison-and-dashboard/tasks.md`
  T059's tick), plus the web e2e suite in both locales. **The manual V1-V15
  walk (T095) is still open and is NOT part of this promotion gate**: it
  verifies the whole spec's behaviour, not the frozen shapes of two read
  operations.

## 2026-12-15 - spec 005 Wave 3: the review-lifecycle surface, as `draft`

- 3 new operations, all `x-contract-status: draft`. They stay `draft` (not
  promoted to `stable.txt`) because promotion is a separate deliberate
  review, and because two behaviours remain pinned to interim database
  facts: the Field Supervisor's correction request is refused until spec
  008 wires `app.in_assigned_scope`, and an AI record cannot move through
  the lifecycle while `tg_*_method_manual_only` (0015) stands — spec 006
  drops it when the tenant-matched `uploads` FK lands. The routes
  themselves are exercised against the built schema end to end.
  - `POST /reviews/{dimension}/{id}/transition` — the lifecycle writer's
    face over `app.transition_record`; the record's new state in the
    response.
  - `GET /reviews/queue` — the queue over `v_review_queue`, with the
    `state`/`dimension`/`confidence_min`/`method` filters.
    **Path correction, recorded in `specs/005-review-lifecycle/contracts/
    http-api.md`:** the contract table said `GET /reviews`, which is spec
    004's frozen `reviews` DIMENSION (the product-review records list, in
    this document and the generated client); the queue lives at
    `/reviews/queue`, registered before the dimension item route so the
    literal wins the parameterised path.
  - `POST /reviews/bulk-approve` — a loop over the single-record
    transition per candidate (research R6); fail-all on any refusal.
- `PATCH /{dimension}/{id}` bodies of the reviewable dimensions gain the
  optional request-only `reason` (the approved-edit reason, carried to
  `app.edit_approved_record`; mandatory under `allow_with_audit`, which
  the database decides) and the operation declares the approved-path
  refusals: `forbidden` 403, `invalid_transition` 409.
- `DELETE /{dimension}/{id}` gains the optional `{reason}` body
  (mandatory when the row is `approved`, FR-010) and the same two
  declared refusals; `fx-rates` keeps its header path unchanged.
  **Review correction, 2026-12-16 (CodeRabbit #5/#8):** the snapshot
  first published the DELETE body as `required: true` — an optional
  `reason` property does not make an optional body, and the generated
  client's DELETE type demanded `body`. The eleven reviewable DELETEs
  now publish `requestBody.required: false` (the generator honours it:
  `body?:`), and all three review operations declare their applicable
  problem responses (403; 404 for the unknown/other-tenant id; the two
  409s where the writer can return them).
- `POST /reviews/{dimension}/{id}/transition` admits EVERY member role
  (review correction, CodeRabbit #4): the matrix's resubmission arm
  names the original SUBMITTER with no role qualifier, so a submitter
  demoted to Viewer mid-correction-loop keeps that one arm; every other
  arm refuses a Viewer in the SQL with the same `forbidden` 403.
- `POST /reviews/bulk-approve` is bounded per request (review hardening,
  CodeRabbit #6/#10): the candidate selection locks its rows (`FOR
  UPDATE`) so a candidate cannot drop below the floor, or move state,
  between selection and transition, and one request approves at most
  200 candidates (the list cap) so its transaction stays inside the
  request budget; the count at the ceiling tells the caller to repeat.
- `PATCH /tenant` accepts the three auto-approval fields
  (`auto_approve_enabled`, `ai_confidence_threshold`,
  `auto_approve_dimensions`) — Owner-only, written through
  `app.set_auto_approval` (0051), audited as `tenant.auto_approval_changed`.
  The read model is unchanged.
- No new problem slugs: `invalid_transition` and
  `self_approval_forbidden` were reserved by spec 001 §4 and implemented
  by this wave; the review call sites map `P0002` to the shared
  `not_found` (NOT the global map's `invitation_invalid`) and `P0013` to
  `validation_failed`, by SQLSTATE plus call site.
- `packages/api-client` regenerated: 91 operations, 69 schemas.

## 2026-12-14 — spec 004 Wave 2: the market-data write surface, as `draft`

- 56 new operations, all `x-contract-status: draft` (spec 004 http-api: "all routes start
  `draft`"): `GET`/`POST /{d}` and `GET`/`PATCH`/`DELETE /{d}/{id}` for `companies`, `products`,
  `features`, `market-share`, `revenue`, `reviews`, `messaging`, `headcount`, `store-images`,
  `fx-rates`; and `POST`/`PATCH`/`DELETE` for `prices` and `locations`, whose reads already existed.
- `GET /prices`, `/prices/{price_id}`, `/locations`, `/locations/{location_id}` gain the opt-in
  `review_state` query parameter (C18). Without it they are unchanged.
- New problem slugs: `base_currency_moved` (409), `expected_base_currency_required` (422).
- `packages/api-client` regenerated: 88 operations, 65 schemas.
- Review corrections (same day): `X-Tenant-Id` is `required: true` on every operation that declares
  it (the generated client still omits it per call; the web wrapper sets it); FX writes require
  `expected_base_currency` / `X-Expected-Base-Currency` and declare `base_currency_moved` (409) and
  `expected_base_currency_required` (422, `oneOf` with `ValidationProblem`) over a new `Problem`
  schema; every `*Page` requires `next_cursor` (nullable); `MarketShareCreate` states the
  exactly-one-subject rule (`allOf`/`oneOf`); location bodies state `lat`/`long` as two
  numbers, two nulls, or neither (`allOf`/`oneOf`); the expected base (body field and DELETE
  header) is a non-null `^[A-Z]{3}$` code; decimal fields publish their string syntax and
  precision limits. The served `/openapi.json` is now identical on every request (it was
  post-processed in FastAPI's cache and lost the FX 422 on the second call).

## 2026-12-14 — spec 001 Wave 1: the foundation surface implemented

- Implemented, already `stable` in `stable.txt`, so removed from
  `not_implemented.txt`: `POST /auth/sign-in`, `POST /auth/magic-link`,
  `POST /auth/password-reset` (§2.2); `GET /me`, `PATCH /me`, `PATCH /tenant`
  (§2.3); the four members operations (§2.4); the four regions operations
  (§2.5); the three assignments operations (§2.6); `GET /audit-log` (§2.7).
- The five invitation operations (§2.8) are now **declared in the app** with
  their final request and response shapes (`contract("stable",
  implemented=False)`), answer `501`, and stay in `not_implemented.txt` until
  spec `002`.
- Every list answers `{items, next_cursor}` with an opaque keyset cursor and
  `limit` ≤ 200 (§1).
- Schema refusals are now the `validation_failed` problem with
  `errors: [{field, code}]` -- never FastAPI's default body, and never the
  submitted value. `rate_limited` carries `Retry-After`.
- `packages/api-client` regenerated: 32 operations.
- The document now says what the API does (review findings): every
  tenant-scoped operation declares the `X-Tenant-Id` header; every operation
  that validates input declares its 422 as the `validation_failed` problem
  (`ValidationProblem`, `application/problem+json`) instead of FastAPI's
  `HTTPValidationError`, which no response ever carried; `GET /audit-log`
  declares its JSON page (`AuditLogPage`); and the generated client reports
  `204` for the seven no-content operations instead of falling back to `200`.

## 2026-12-11 — spec 010 analysis routes registered as `draft` (T025)

- `GET /analysis/comparison` and `GET /analysis/dashboard/executive` remain
  `x-contract-status: draft` in `contracts/openapi.foundation.json` (and are
  **not** added to `stable.txt` / `not_implemented.txt`, which list the frozen
  spec-001 stable set only).
- Why not `stable` yet: the operations are implemented and their tables/RLS
  exist (migrations 0023–0039), but spec 010's own promotion gate (T091) is not
  met — the feature's acceptance/pgTAP/pytest evidence and the full US9–US14
  verification are still in flight. Per the stability rule, promotion happens in
  the same PR that freezes the verified surface (`stable.txt` +
  `openapi.foundation.json` + this changelog, together).

## 2026-12-10 — foundation contract machinery lands (spec 001 T032)

- `contracts/` created: the OpenAPI snapshot, the stable set, the declared gap.
- `GET /healthz`, `GET /readyz` — `stable` (implemented; no tables of their own).
- `GET /tenant` — `stable` (implemented and pipeline-proven; its table and RLS
  exist since spec `001`, so the frozen §2.3 status is now honest in code).
- `GET /openapi.json` serves the same document the snapshot test asserts on,
  with each operation's `x-contract-status`.
- Declared gap (`not_implemented.txt`): the remaining 23 stable operations of
  spec `001` §2 — auth (`002`), members, regions, assignments, audit-log and
  invitations (`002`), `PATCH /me`, `PATCH /tenant` settings.
