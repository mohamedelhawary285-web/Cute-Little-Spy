# Contract changelog

Newest first. A promotion is recorded here in the same pull request that
changes the decorator, `stable.txt`, `not_implemented.txt` or
`openapi.foundation.json`.

## 2026-12-30 - names in the audit log (spec 002 US8, T093)

- **Two new fields on `AuditEntry`**, in `GET /audit-log`: `actor_name` (the
  person's name at reading time, never stored with the entry) and
  `actor_erased`. Both are always present. The name is null for an erased
  person, who is marked with `actor_erased: true`, and for an entry that no
  person made. A former member keeps their name.
- **The CSV gains the same two columns at the end**, so no older column moves.
  `actor_erased` is `true` or `false`, a null name is an empty cell, and a name
  that a spreadsheet would run as a formula gets a leading `'`.
- **Compatibility**: additive only. The roles that may read the log are
  unchanged: Owner and Admin. `packages/api-client` regenerated.

## 2026-12-29 - joining in one step (spec 002 US3, D80)

- **New optional fields on `InvitationAccept`**, for a person with no account:
  `password` (10 characters to 72 bytes) and `email`, which must be the invited
  address. With them and `full_name`, one signed-out call makes the account, joins the tenant and answers `accepted`.
- **New field on `InvitationAcceptResult`**: `session`, the body of
  `POST /auth/sign-in`, for that person only. Null in every other answer.
- **Changed**: signed out and without a password, an address with no account
  answers `account_required`, and nothing changes. **Removed**: the outcome
  `password_setup_sent` and the password email behind it. An account nobody has
  used answers `sign_in_required`, as every account that exists.
- **New published refusals**: `422 password_refused`, when the sign-in service
  does not take the password, and `422 invitation_email_mismatch`, which counts
  towards the 20 failures in an hour.
- **Compatibility**: not additive, because an outcome is gone. The only client is
  `apps/web`, changed in the same commit. `packages/api-client` regenerated.

## 2026-12-28 - a Field Supervisor's regions (ADR 0020, D78, D79)

- **A Field Supervisor may `POST` and `PATCH`** `locations`, `store-images` (and
  `/store-images/upload`), `promotions` and `market-share` inside a region
  assigned to them with `can_submit`. Their new record answers
  `review_state: "submitted"`; they edit only their own, once a correction is
  requested. New published refusal: `403 out_of_scope`.
- **Narrowed for a Field Supervisor only**: those four, and `/branches`, answer
  their regions' approved records and their own; `companies`, `products`,
  `features` and `prices` answer approved records; `headcount`, `messaging` and
  `reviews` answer `403 role_not_permitted`, as `campaigns` does. `promotions`
  no longer does.
- **Compatibility**: no field or parameter changed, and nothing changed for the
  other roles. `packages/api-client` regenerated.

## 2026-12-28 - members (spec 002 US4, T071)

- **Two new fields on `Member`**, in `GET /members` and
  `PATCH /members/{user_id}`: `email` (null only when the account has none) and
  `assignment_count` (the current assignments of a Field Supervisor, 0 for every
  other role). Both are always present.
- **New optional `expected_role`**, in the body of `PATCH` and the query of
  `DELETE /members/{user_id}`: when the member has another role by now, the
  answer is `409 conflict` and nothing changes. Without it nothing is checked.
- **Compatibility**: additive only. The roles that may read members are
  unchanged: Owner, Admin and Analyst. `packages/api-client` regenerated.

## 2026-12-27 - joining a tenant (spec 002 US3, T055)

- **`POST /invitations/accept` is built** and leaves
  `contracts/not_implemented.txt`. It was `stable` already and no longer
  answers `501`.
- **New optional field on `InvitationAccept`**: `full_name` (at most 200
  characters, trimmed). Saved when the person has no name yet, ignored
  otherwise.
- **Published refusals**: `400 invitation_invalid`, one identical body for every
  link that cannot be used; `422 name_required`; `429 rate_limited` with
  `Retry-After` after 20 such links in an hour from one visitor.
- **Compatibility**: additive only. `packages/api-client` regenerated.

## 2026-12-27 - invitations (spec 002 US2, T045)

- **Four operations are built** and leave `contracts/not_implemented.txt`:
  `GET /invitations`, `POST /invitations`, `POST /invitations/{id}/resend` and
  `DELETE /invitations/{id}`. They were `stable` already and no longer answer
  `501`. `POST /invitations/accept` is unchanged and still answers `501`.
- The list is newest first. A new or resent invitation is emailed after the
  answer; its `email_status` starts as `sending`.
- **New optional field on `InvitationCreate`**: `locale` (`en`, `ar`), the
  language of the email. Without it: the tenant's default.
- **New fields on `Invitation`**: `locale`, `email_status` (`sending`, `sent`,
  `failed`), `invited_by_name` (null when unknown), `skipped_regions` and
  `email_erased` (true: `email` is a placeholder, not an address).
- **Published refusals**: `403 forbidden` (also an Admin and an Owner
  invitation), `404 not_found`, `409` `invitation_exists`, `already_member` or
  `conflict`, `422` `planned_regions_invalid` or
  `assignment_target_not_yet_supported`, and `429 rate_limited` with
  `Retry-After` after 50 emails in an hour.
- `email` is trimmed before it is checked, and its pattern now refuses a NUL
  character, which the database cannot store.
- **Compatibility**: additive only. `packages/api-client` regenerated
  (104 operations, 97 schemas).

## 2026-12-27 - sign-in links and region names (spec 002 US1, T022, T029)

- **One new operation, promoted to `stable` in the same change:
  `POST /auth/confirm`** (spec 002 T022, R3). No session. Body:
  `token_hash` (a secret -- never logged, hidden from validation errors)
  and `type` (`email` for a sign-in link, `recovery` for a password link).
  Answers `200` with the same session body as `POST /auth/sign-in`; `401
  unauthenticated` with one identical body for a used, old or unknown
  link; `429 rate_limited` with `Retry-After` when the visitor's origin
  limit (100 failures an hour) is spent -- failures are counted per
  visitor, a success is given back. The outcome is recorded as a password
  sign-in is (`session.started` / `session.refused`). Added to
  `contracts/stable.txt`; it was never in `not_implemented.txt`.
- **Additive fields on `AssignmentOut`** (spec 002 T029, R15):
  `region_name_en` and `region_name_ar` -- required-but-nullable, present
  on every row and null only when the row names no region. They ride with
  the rows a role may already read (a Field Supervisor sees their own
  rows only, a Viewer is still refused), so "My area" can show names
  without opening `GET /regions` to that role. The `201` grant answer
  carries them too.
- **`redirect_to` is now optional on `POST /auth/magic-link`** (R3). The
  emails open our own `/auth/confirm` page, so the web sends none. One that
  is sent must still be on the allow-list.
- **Compatibility**: additive only. One new operation, one request field
  made optional and two new nullable response fields; no field removed, renamed or retyped, the
  envelope (`{items, next_cursor}`) unchanged. `packages/api-client`
  regenerated (104 operations, 97 schemas).

## 2026-12-24 - dashboard (spec 015 US14, T119)

- **Two new operations, promoted to `stable` in the same change**, because
  migration `0067` and its tests exist. Both are for the analysis readers; a
  Field Supervisor gets `403 role_not_permitted`.
  - `GET /market-summary?month=`: price changes of the month, competitor
    branches, running campaigns, one row for each tracked competitor, and the
    ten latest changes. `work` is sent to Owners, Admins and Analysts only; for
    a Viewer the key is absent.
  - `GET /price-changes?month=`: the records behind the price changes figure.
    Its `total` is that figure.
- `month` is the first day of a month; another day is a `422`.

## 2026-12-24 - campaigns and promotions (spec 015 US2, T038)

- **Ten new operations, promoted to `stable` in the same change**, because
  migration `0066`, its row-level security and their tests exist: `GET`, `POST`,
  `GET /{id}`, `PATCH /{id}` and `DELETE /{id}` on `/campaigns` and
  `/promotions`. Both are review dimensions like the others.
- **Reads are for the analysis readers.** A Field Supervisor gets
  `403 role_not_permitted` (D66).
- `granularity` with `period_start` returns every record whose dates touch the
  period. A record without an end date is in every period after its start. One
  parameter without the other is a `422`.
- `GET /campaigns?status=` takes `running`, `upcoming` or `ended`, judged on the
  tenant's own calendar day. A campaign still runs on its last day.
- The company of a campaign or promotion cannot be changed. A product, branch,
  region or campaign that a promotion names cannot be deleted until the
  promotion no longer names it (`409`).
- **Corrected**: `GET /prices` with a `period_start` that does not begin the
  period now answers `422 analysis_period_invalid`. It used to answer `500`.

## 2026-12-24 - branches and pictures (spec 015 US13, T111)

- **Two new operations, promoted to `stable` in the same change**, because
  migrations `0064` and `0065`, their row-level security and their tests exist:
  - `GET /branches`: a company's branches, each with its coordinates, our
    nearest approved branch and the metres to it; our own branches; and how
    many are not on the map. Editors also get branches that are not approved
    yet, marked by `review_state` and without a distance.
  - `POST /store-images/upload`: one JPEG, PNG or WebP of at most 10 MB for one
    branch or one product. EXIF data, GPS included, is removed before it is
    stored.
- **`/store-images`** gains `location_id`, `taken_on` and `src`, a signed
  address that opens the stored file for ten minutes, and the filter
  `location_id`.
- **Changed**: `product_id` and `url` are now nullable in a response, because a
  picture can belong to a branch and can be a stored file. A create still
  requires `url`, and exactly one of `product_id` and `location_id`. No screen
  read these routes, and no API version has been released to a customer.
- Deleting a picture, branch, product or company also removes the stored files.
- **Three new problem slugs**: `picture_subject_required` (422),
  `picture_type_unsupported` (415), `picture_too_large` (413).

## 2026-12-24 - products and prices (spec 015 US12, T099)

- **Two new operations, promoted to `stable` in the same change**, because
  migration `0063`, its row-level security and their tests exist:
  - `GET /product-prices`: a company's products, each with its current price,
    the one before it, the change and `awaiting_review`.
  - `GET /products/{id}/price-history`: a product's approved prices, newest
    first, each with its change and where it was seen.
- **Additive field**: `prices` accepts and returns `source_kind`
  (`store_visit`, `website`, `campaign`, `flyer`, `other`, or null).
- **Changed tie rule**: when a product has two prices with one start date,
  `GET /prices?in_force_on=` now picks the one recorded last. It used to pick
  the lower id, which was arbitrary. All three reads now agree.
- `POST /reviews/{dimension}/{id}/transition` **stays `draft`** for the reasons
  given on its entry below. The product pages call it for one step only,
  `draft` to `submitted`, which neither open point concerns.

## 2026-12-24 - revenue removed from the API (T122)

- **Five `stable` operations removed**: `GET` and `POST /revenue`, and `GET`,
  `PATCH` and `DELETE /revenue/{id}`, with their schemas. This is a breaking
  change, made on the product owner's instruction (D68, A35). No screen called
  them, and no API version has been released to a customer.
- `revenue` is no longer a dimension of the review routes, the review queue or
  automatic approval.
- The table `public.revenue` stays, with its row-level security, until after R2.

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
