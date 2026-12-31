# HTTP Contract — Foundation Surface

**Feature**: `001-foundation-tenancy-roles` · OpenAPI 3.1 at `/openapi.json` · **Date**: 2026-12-03

Inventory, stability and minimum roles follow `docs/architecture/api-contracts.md` §Identity,
tenancy, members, extended by the three `/auth/*` operations of research **RD-01** and the five
problem slugs of **RD-08**. `S` = `x-contract-status: stable`, frozen. Minimum role uses the matrix
in `docs/architecture/roles-and-permissions.md` §2.

## 1. Conventions, frozen at Gate 0

| Concern | Rule |
|---|---|
| Field naming | `snake_case` in JSON, matching the database, so no translation layer exists to disagree with itself |
| Time | ISO-8601 with an explicit `Z`; the database stores UTC |
| Money | A decimal **string** plus a sibling `currency`, never a JSON number |
| Pagination | `{"items": [...], "next_cursor": "…"}`; `limit` ≤ 200, default 50; the cursor is an opaque base64 of (sort key, id) |
| Identifiers | Opaque UUIDs. A wrong guess is indistinguishable from a record the caller may not reach |
| Headers in | `Authorization: Bearer <jwt>` and **`X-Tenant-Id` required on every tenant route**; `X-Request-Id` accepted; `Accept-Language` chooses message language and is **never** an authorization input; `Idempotency-Key` accepted and ignored until P2 |
| Headers out | `X-Request-Id` echoed; `Retry-After` on 429 |
| Enums | Wire values are the database enum values verbatim — `owner`, `admin`, `analyst`, `field_supervisor`, `viewer`; `region`, `location`; `active`, `suspended` |
| Errors | RFC 9457 `application/problem+json`, `type` = `/problems/<slug>` |

**`X-Tenant-Id` is never inferred.** A tenant route without it is `tenant_header_missing` 400. The
API does not fall back to a sole membership, to `last_tenant_id`, or to any other convenience —
FR-007.

## 2. Operations

### 2.1 Health — no authentication

| Operation | | Notes |
|---|---|---|
| `GET /healthz` | S | Liveness. Static |
| `GET /readyz` | S | Database reachable; the queue joins in P2 |

### 2.2 Authentication — no authentication, no `X-Tenant-Id` (**new, RD-01**)

| Operation | | Behaviour |
|---|---|---|
| `POST /auth/sign-in` | S | `{email, password}` → `{access_token, refresh_token, expires_in, token_type, user: {id}}` for the browser to install with `setSession`. Consults both throttle counters first. The request body is excluded from logging explicitly |
| `POST /auth/magic-link` | S | `{email, redirect_to?}` → `204`. `redirect_to` is optional since spec `002` (R3). If sent, it must be on the published allow-list or the response is `redirect_not_allowed` 400 — FR-020 |
| `POST /auth/password-reset` | S | `{email}` → `204`, always, whether or not the address exists |

All three return `rate_limited` 429 with `Retry-After` once a cap is reached, with **one body** that
never reveals whether the address belongs to an account — FR-021c. `POST /auth/sign-in` returns
`unauthenticated` 401 with one body for a wrong password and for an unknown address alike. A
successful sign-in writes `session.started` with `metadata.aal`; a refusal writes `session.refused`
with a reason and no address.

### 2.3 Identity and tenant

| Operation | Min role | | Notes |
|---|---|---|---|
| `GET /me` | any | S | Profile plus every membership **with the tenant's status**, so the client can render the suspension message. One of two authenticated routes that need no `X-Tenant-Id` |
| `PATCH /me` | any | S | `full_name`, `locale`, `theme`, `last_tenant_id` |
| `GET /tenant` | Viewer | S | Settings |
| `PATCH /tenant` | Admin | S | `status` and `slug` are read-only here by design — FR-050 |

### 2.4 Members

| Operation | Min role | | Notes |
|---|---|---|---|
| `GET /members` | Analyst | S | Paginated. Viewer gets `forbidden` 403 |
| `PATCH /members/{user_id}` | Admin | S | `{role}`. `last_owner_protected` 409 on the last owner; `forbidden` 403 when an admin targets an owner; `platform_admin_conflict` 409 for a platform admin. Withdraws region scope when the role leaves `field_supervisor` — FR-036a |
| `DELETE /members/{user_id}` | Admin | S | Same guards. Scope goes with the membership |
| `POST /members/transfer-ownership` | Owner | S | `{to_user_id}`. Promote then demote in one transaction, so the tenant has an owner at every instant — FR-029 |

### 2.5 Regions

| Operation | Min role | | Notes |
|---|---|---|---|
| `GET /regions` | Analyst | S | The tree for the acting tenant; `?parent_region_id=` to page one level |
| `POST /regions` | Admin | S | `{name_en, name_ar, parent_region_id?, country}` — **both names required** (FR-031) |
| `PATCH /regions/{id}` | Admin | S | `region_hierarchy_invalid` 422 with `reason` for a cycle, a depth over eight, or a parent in another tenant |
| `DELETE /regions/{id}` | Admin | S | `region_in_use` 409 when the region has children or live assignments |

### 2.6 Assignments

| Operation | Min role | | Notes |
|---|---|---|---|
| `GET /assignments` | Admin, or own rows | S | `?user_id=`, `?include_revoked=`. A Field Supervisor may read their own |
| `POST /assignments` | Admin | S | `{user_id, scope_type, region_id?, location_id?, can_submit?}`. **`scope_type: "location"` → `assignment_target_not_yet_supported` 422**, naming the later phase; the request shape is final and does not change when the behaviour is enabled — FR-038. `assignment_role_invalid` 422 for a member who is not a Field Supervisor |
| `DELETE /assignments/{id}` | Admin | S | A revocation, not a deletion. Effective on the subject's next action |

### 2.7 Audit

| Operation | Min role | | Notes |
|---|---|---|---|
| `GET /audit-log` | Admin | S | Own tenant only. Filters `action`, `entity_type`, `entity_id`, `from`, `to`; `?format=csv` streams UTF-8 with a BOM — FR-042 |

`security_events` has **no tenant-facing operation at all**, in any form. A tenant administrator can
never learn that a probe was aimed at their tenant — FR-048.

### 2.8 Invitations — shape frozen here, behaviour in spec `002`

| Operation | Min role | | Notes |
|---|---|---|---|
| `GET /invitations` · `POST /invitations` · `POST /invitations/{id}/resend` · `DELETE /invitations/{id}` | Admin | S | `DELETE` is a revocation |
| `POST /invitations/accept` | — | S | One call, also for a person with no account (D80) |

These five return **`501 Not Implemented`** until spec `002`. The table, its policies and
`app.accept_invitation` ship here, so freezing the shape is legitimate. A unit test asserts that
every `stable` operation is either implemented or named in `contracts/not_implemented.txt`, so the
gap is declared rather than discovered.

### 2.9 Draft, deliberately

`GET /fx-rates`, `PUT /fx-rates` (the table is P2.1) and every `/platform/*` route (the service-role
path and per-call audit are P3.4). Neither is frozen from a skeleton.

## 3. Minimum-role matrix for this surface

| Area | Platform Super Admin | Owner | Admin | Analyst | Field Supervisor | Viewer |
|---|---|---|---|---|---|---|
| `/me` | own | own | own | own | own | own |
| Tenant settings | — (lifecycle only) | R U | R U | R | — | R |
| Members | across tenants, metadata only | R C U D + transfer | R C U D, **not owners** | R | — | — |
| Regions | — | R C U D | R C U D | R | — | — |
| Assignments | — | R C U D | R C U D | R | **own rows only** | — |
| Audit log | — | R | R | — | — | — |
| `security_events` | **R** | — | — | — | — | — |

Every decision names its permitted roles explicitly. **No decision compares roles as greater or
lesser** — FR-025. A Platform Super Admin reading tenant business data is refused by virtue of that
status alone — FR-027.

## 4. Problem catalogue — frozen

The frontend branches on these slugs, so the set is part of the contract.

| Slug | HTTP | Raised when |
|---|---|---|
| `unauthenticated` | 401 | Missing, expired or unverifiable token |
| `tenant_header_missing` | 400 | A tenant route without `X-Tenant-Id`. **Never** resolved to a default |
| `tenant_not_member` | 403 | No membership in that tenant — **and the identical response for a tenant that does not exist** (FR-010) |
| `tenant_suspended` | 423 | Membership exists, `tenants.status = 'suspended'` |
| `forbidden` | 403 | Role gate refused |
| `out_of_scope` | 403 | A Field Supervisor outside their assigned scope |
| `not_found` | 404 | Unknown id, **and any id belonging to another tenant** — one path, no existence leak |
| `validation_failed` | 422 | Body or query failed schema validation; carries `errors[]` |
| `conflict` | 409 | Generic uniqueness or state conflict |
| `last_owner_protected` | 409 | From the membership guard (`P0001`) |
| `invitation_invalid` | 400 | Every invitation failure, one identical body (`P0002`) |
| `rate_limited` | 429 | Either throttle cap, with `Retry-After` |
| `redirect_not_allowed` | 400 | A post-sign-in destination outside the published list — FR-020 |
| `payload_too_large` | 413 | Body or upload limit |
| `internal_error` | 500 | Never a stack trace, never a database message |
| **`region_hierarchy_invalid`** | 422 | **New.** `reason`: `cycle` \| `depth_exceeded` \| `cross_tenant_parent` |
| **`region_in_use`** | 409 | **New.** Region with children or live assignments |
| **`assignment_target_not_yet_supported`** | 422 | **New.** Store-level scope, with the phase named — FR-038 |
| **`assignment_role_invalid`** | 422 | **New.** Assignment for a member who is not a Field Supervisor |
| **`platform_admin_conflict`** | 409 | **New.** Platform-admin status and a membership cannot coexist — FR-024 |
| `self_approval_forbidden`, `invalid_transition` | 409 | **Reserved**, implemented in spec `005` |

Every problem body: `type`, `title`, `status`, `detail`, `instance` (the request id), plus `errors`
for validation and `reason` where the table names one. `detail` is localised through
`Accept-Language` and **never** names another tenant, an email address, a token or a database
message.

## 5. What the contract tests assert

| Test | Asserts |
|---|---|
| Snapshot | The generated document equals `contracts/openapi.foundation.json` |
| Tagging | Every route carries `x-contract-status`; the `stable` set equals `contracts/stable.txt` |
| Not-implemented | Every `stable` operation is implemented or named in `contracts/not_implemented.txt` |
| Problem shape | Every error response uses the problem schema, and every slug in §4 appears in the document |
| Schemathesis | No 5xx, and responses match the schema, over the implemented operations |
| Client drift | Regenerating `packages/api-client` produces no diff |
