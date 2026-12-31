# HTTP API — Market Data Model (spec 004)

Manual CRUD for the market-data dimensions, plus companies and FX rates. Every route goes
web → api → Postgres and passes the shared pipeline from spec `001` (`current_user` →
`active_tenant` → `require_role`). Bodies are `application/json`; errors are RFC 9457
`application/problem+json` using the slug map in `../contracts` + spec `001` `problems.py`.

**Minimum role** uses the FR-008 set: **write = Owner/Admin/Analyst**, **read = any member**
(Viewer included). A **Field Supervisor** (ADR 0020) reads what D78 lists, and gets
`role_not_permitted` 403 on `campaigns`, `headcount`, `messaging` and `reviews`. They may `POST` and
`PATCH` `locations`, `store-images`, `promotions` and `market-share` inside a region assigned to them
with `can_submit`: a create answers `review_state: "submitted"`; an edit needs their own record in
`correction_requested`; anything outside their regions is `out_of_scope` 403. `X-Tenant-Id` is required on every route below.

**Stability**: all routes start `draft` and become `stable` only after this spec's migrations + pgTAP
land (constitution Development Workflow). They extend — never re-freeze — the spec `001` OpenAPI.

## Dimensions

The eleven dimensions share one CRUD shape. `{dimension}` ∈ `products`, `features`, `prices`,
`market-share`, `revenue`, `reviews`, `messaging`, `headcount`, `locations`, `store-images`,
`fx-rates`. Request/response fields per dimension are in [`../data-model.md`](../data-model.md) §4.

| Method & path | Purpose | Min role | Notes |
|---|---|---|---|
| `GET /{dimension}` | List, tenant-scoped, filterable & paginated | member (read) | Returns only the caller's tenant's rows; cross-tenant ids are invisible (FR-002/003) |
| `GET /{dimension}/{id}` | Read one | member (read) | Unknown or other-tenant id → `not_found` 404, byte-identical |
| `POST /{dimension}` | Create | Owner/Admin/Analyst | Server forces `review_state='draft'`; `review_state` in the body is rejected (`review_state_not_writable` 422). Writes one `audit.write` row in-txn |
| `PATCH /{dimension}/{id}` | Edit | Owner/Admin/Analyst | `review_state` not editable here (spec `005`); audited |
| `DELETE /{dimension}/{id}` | Delete | Owner/Admin/Analyst | Audited |

Dimension-specific rules surfaced as problems:
- `market-share`: exactly one of `subject_company_id` / `subject_product_id` / `subject_region_id`
  MUST be set → else `market_share_subject_invalid` 422.
- `prices` / `revenue`: `currency` ISO 4217; `amount` decimal; original currency only (no base amount).
- `locations`: optional `{lat, long}` maps to `geom` as a WGS84 point built **longitude-first** — `ST_SetSRID(ST_MakePoint(long, lat), 4326)::geography` (PostGIS point order is `(x = longitude, y = latitude)`, the reverse of the JSON field order); omitted ⇒ null geom.
- any composite-FK violation (e.g. product in another tenant) → `cross_tenant_reference` 422.

### Filter parameters — PARTIAL discharge of T042 (`prices` and `locations` only)

T042 asks what `GET /{dimension}` accepts beyond `company_id`. This section discharges it for the
**two dimensions spec 010's drill-through actually reconciles against** (FR-011, SC-004 as amended
under C16). **Nothing here is designed**: every rule below is a transcription of the predicate
`supabase/migrations/0036_analysis_aggregates.sql` already applies, because a drill-through that
does not reproduce the figure's own predicate returns a different row set and the SC-004 identity
fails. The other nine dimensions, and `market_share.period` in particular, stay open under T042.

**The governing rule: a dimension applies only the predicates its own figure applied.** It is not
one shared parameter bag. `drill_through_target` emits the same six parameters for every figure,
sending `region_id` to `prices` and `period_start` to `locations` — neither of which that figure
filtered by. **Ignoring those is what makes the identity hold**, because the figure never applied
them either: the list is then exactly the row set the figure counted. *Honouring* the bag as sent
is the error — it would narrow the list below the figure and break SC-004 with no error raised.

**Corrected 13 Dec 2026.** An earlier version of this paragraph claimed that ignoring the extra
parameters would make the list *over*-return and that honouring and ignoring therefore both broke
the identity — which would have left the task unsatisfiable. It is wrong: "over-return" measures
the list against a caller's assumption that the filter was applied, not against the figure, and it
is the figure the identity is asserted over. The same version said the builder "and its tests are
reconciled to this section"; **the builder needed no reconciliation at all** and its three tests
are untouched, exactly as `tasks.md` T042 records. The uniform bag is already correct.

"Does NOT accept" below therefore means **declared nowhere on the route, and so ignored** — not
rejected. A `region_id` sent to `/prices` yields the same rows as one sent without it, which
`test_level_2_prices_drillthrough_equals_that_companys_own_record_count` asserts directly rather
than leaving to inference. Rejecting the parameter instead would make the uniform bag a 422 and
break every drill-through the builder emits.

| Dimension | Accepts | Resolves to | Does NOT accept |
|---|---|---|---|
| `prices` | `company_id`, `period_start`, `granularity` | `effective_from` containment in `app.analysis_period_bounds(tenant_id, granularity, period_start)` (`0036:165-172`) | `region_id` — the price count applies no region predicate |
| `locations` | `company_id`, `region_id` | `region_id` **plus its descendants** via `app.region_descendants` (`0036:195-204`); null region means tenant-wide | `period_start` / `granularity` — the presence count applies no period predicate |

**Read source: the `v_approved_*` views, never the base table — for the drill-through, i.e. a
request WITHOUT `review_state`.** (Amended 14 Dec 2026: the opt-in editing mode below reads the base
table by design, and an explicit `review_state=approved` there need NOT return the drill-through's
rows — it includes an archived company's approved prices, for one. Only the parameter-less request
carries the SC-004 identity.) FR-011 requires "the list of
**approved** records that produced it ... read with the caller's own permissions, never widened".
The views are `security_invoker = true` (`0031_review_views.sql`), so RLS stays in the path. A
`review_state=approved` parameter over a base table would **not** be equivalent and must not be
minted: `v_approved_prices` (`0031:69-73`) also joins `products`→`companies` on
`c.archived_at is null`, so an archived competitor's approved prices sit outside the figure, while
`v_approved_locations` (`0035:104-106`) has no archive join. Only the view the aggregate itself
reads reproduces the count.

**`prices` counts through `v_prices_base_currency`**, which drops an approved price having no FX
rate at its own effective date — its FX lookup is a `CROSS JOIN LATERAL ... LIMIT 1`, and a
zero-row subquery there eliminates the outer row rather than yielding a null rate.
The identity is therefore **`total == records`, exactly**, because the route and the figure read
that same view: a price the route omits is a price the figure did not count either.
`unconvertible_prices` counts what the view dropped and is **not** part of `total`.

That is the function's definition, not an inference: `app.analysis_unconvertible_prices`
(`0036:32-56`) is `select id from approved except select id from converted` — the set difference
between `v_approved_prices` and `v_prices_base_currency` over the same period. It counts exactly
the rows this route cannot return, so it is **disjoint** from `total` by construction. It is also
**tenant-wide for the period and carries no company filter**, which is a second reason it cannot
enter a per-company identity: it is an envelope field (contract §3), not a figure.

**Corrected 13 Dec 2026**, and measured rather than reasoned. This paragraph previously concluded
`total == records + unconvertible_prices`, which contradicted its own first sentence: a row the
view drops cannot also be in the list the view feeds. Inserting an approved price in a currency
with no `fx_rates` row moves `v_approved_prices` from 8 to 9 and leaves `v_prices_base_currency`
at 8 — so the dropped row reaches neither `total` nor `records`. The `+ unconvertible_prices`
form would hold only for a route reading `v_approved_prices`, which this one deliberately does
not. A review raised the mismatch against the test; the test was right and this text was wrong.

`product_category_id` and `project_id` appear nowhere in `0036` and are accepted by neither
dimension here. Pagination parameters remain unnamed and unimplemented (T042).

### Filter parameters — the other nine dimensions (T042, discharged 14 Dec 2026)

**Decision (user, 14 Dec 2026): parent ids only, no period window.** Each list accepts exactly the
parent ids its rows carry, plus the cursor pagination of spec 001 http-api §1 (`limit` ≤ 200,
opaque `cursor`, response `{items, next_cursor}`), ordered newest first by `(created_at, id)`.
A parameter not in a dimension's row is **not declared, and so ignored** — the same rule as the
`prices`/`locations` table above. A period window for these dimensions is an explicit later,
additive change, not an omission.

| Dimension | Accepts | Resolves to |
|---|---|---|
| `products` | `company_id` | `products.company_id = $1` |
| `features`, `revenue`, `reviews`, `messaging`, `store-images` | `product_id`, `company_id` | `product_id = $1`; `company_id` through the row's product (`products.company_id`) |
| `headcount` | `company_id` | `headcount.company_id = $1` |
| `market-share` | `company_id`, `product_id`, `region_id` | the matching `subject_*_id`, exact (no region descendants: a share names one subject) |
| `fx-rates` | `currency` | `fx_rates.currency = $1` |

These read the **base tables** under RLS: writers see every state, and a Viewer sees approved rows
only because migration 0032 narrows the base-table policy — the API adds no state filter of its own.
**Exception — `fx-rates`:** review-exempt operational config (`../data-model.md` §4.12), excluded
from 0032, so every member including a Viewer reads every rate, `draft` included. A draft rate
returned to a Viewer is the policy, not a leak.

### Reading drafts of `prices` and `locations` — the opt-in `review_state` parameter (C18)

**Decision (user, 14 Dec 2026), the additive option C18 recommended.** `GET /prices`,
`GET /prices/{id}`, `GET /locations` and `GET /locations/{id}` **without** `review_state` are
unchanged: they read the `v_approved_*` views and remain the drill-through surface whose count
equals the figure (SC-004). With `review_state` they become the **editing surface** and read the
base table under RLS instead:

- `review_state=<state>` — one of the seven `app.review_state` values; rows in that state.
- `review_state=any` — every state the caller's own policy lets it see.

A Viewer asking for `draft` therefore gets an empty list (0032), never a widened one, and an
unknown value is `validation_failed` 422. The period/region predicates of the table above still
apply in editing mode, so a filter means the same thing in both modes.

## Companies

| Method & path | Purpose | Min role | Notes |
|---|---|---|---|
| `GET /companies` | List companies (own + competitors) | member (read) | |
| `GET /companies/{id}` | Read one | member (read) | |
| `POST /companies` | Create | Owner/Admin/Analyst | A second `kind='own'` → `own_company_exists` 409 |
| `PATCH /companies/{id}` | Edit | Owner/Admin/Analyst | `kind` change own↔competitor audited; own-uniqueness still enforced |
| `DELETE /companies/{id}` | Delete | Owner/Admin/Analyst | Blocked if products reference it (FK restrict) → `company_in_use` 409 |

## FX rates

`fx-rates` follows the dimension CRUD shape. It carries the review/provenance block like every
dimension but is typically `method='manual'`. The `v_prices_base_currency` view that consumes it is
spec `005`+ and exposes no endpoint here.

**Every FX write names the base it expects** — POST, PATCH and DELETE alike. `POST /fx-rates` and
`PATCH /fx-rates/{id}` MUST carry `expected_base_currency` in the JSON body; `DELETE /fx-rates/{id}`
has no body and MUST carry the `X-Expected-Base-Currency` header instead. The service takes the
tenant-level advisory lock, re-reads `tenants.base_currency` on a fresh snapshot inside the
transaction, and compares: a supplied value that differs from the current base → `base_currency_moved`
409; no supplied value → `expected_base_currency_required` 422. The caller re-reads the new base and
recomputes; the write is never silently re-anchored or converted (`../data-model.md` §4.12).

**Enforced in the database, not only here (migration `0055`, user decision 14 Dec 2026).**
`tg_fx_rates_zz_expected_base` binds every client write path: the API passes the body field or
header through as the transaction-local setting `app.expected_base_currency`; a direct PostgREST
write sends the `X-Expected-Base-Currency` header, which the trigger reads from `request.headers`.
`P0023` → `base_currency_moved` 409, `P0024` → `expected_base_currency_required` 422. A base
change takes the same per-tenant lock, so the two serialize. The table owner and the tenant-delete
cascade are exempt; a caller without a write role still gets RLS's own refusal.

## New problem slugs (extend spec 001 §4)

| Slug | HTTP | When |
|---|---|---|
| `review_state_not_writable` | 422 | client tried to set `review_state` |
| `market_share_subject_invalid` | 422 | zero or multiple `market_share` subjects set |
| `own_company_exists` | 409 | second `kind='own'` company for the tenant |
| `cross_tenant_reference` | 422 | a composite FK would cross tenants |
| `company_in_use` | 409 | delete a company that still has products |
| `duplicate_sku` | 409 | second product with the same `sku` under one company |
| `duplicate_fx_rate` | 409 | second `fx_rates` row for the same `(tenant_id, currency, valid_from)` â€” uniqueness is tenant-scoped |
| `base_currency_moved` | 409 | an FX write (`POST`/`PATCH`/`DELETE` on `fx-rates`) supplied an expected base currency that differs from the tenant's current `tenants.base_currency` |
| `expected_base_currency_required` | 422 | an FX write (`POST`/`PATCH`/`DELETE` on `fx-rates`) supplied no expected base currency |

`detail` text is localisable via `Accept-Language` and never names another tenant, an address, a token
or a raw database message (spec `001` `problems.py` rules carry over).
