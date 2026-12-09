# HTTP API — Market Data Model (spec 004)

Manual CRUD for the market-data dimensions, plus companies and FX rates. Every route goes
web → api → Postgres and passes the shared pipeline from spec `001` (`current_user` →
`active_tenant` → `require_role`). Bodies are `application/json`; errors are RFC 9457
`application/problem+json` using the slug map in `../contracts` + spec `001` `problems.py`.

**Minimum role** uses the FR-008 set: **write = Owner/Admin/Analyst**, **read = any member**
(Viewer and Field Supervisor included). `X-Tenant-Id` is required on every route below.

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
