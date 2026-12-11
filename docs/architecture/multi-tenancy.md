# Multi-Tenancy Architecture

**Version:** 1.2 · **Date:** 2026-12-11 · Authoritative for tenancy and authorization.
Decisions: D6, D10, D12, D18, D19, D24, **D36, D38, D41, D54**. Constitution Principles I and VI.

**v1.2 (11 Dec)** changes one thing: §4 layer 1 names **`proxy.ts`** instead of `middleware.ts`
(**D54**, ADR 0012, constitution 1.5.0), and states that the prohibition binds whichever filename
exists. The authorization substance is unchanged — three independent layers, none assuming another
has checked. This file was missed by ADR 0012's first propagation pass and caught by the review;
the omission mattered because this is the authoritative document for authorization and it named a
file that does not exist under Next.js 16.

**v1.1 (2 Dec)** adds the `app.has_membership` helper the P0 design found missing (**D38**), the
full helper list, and three test rows that were specified in `design/p0-foundation-tables.md` §8
but not reflected here.

## 1. Model

A **tenant** is one customer company. One user account can belong to several tenants, with a
**different role in each**. Business data belongs to exactly one tenant and is never shared.

- The UI shows **one active tenant at a time**, chosen in a company switcher.
- `profiles.last_tenant_id` is a **convenience default only**. It is never consulted when deciding
  whether an action is allowed.
- `memberships (tenant_id, user_id, role)` is the single source of truth for membership and role.
- `user_assignments` narrows a Field Supervisor to regions and/or stores (see
  `roles-and-permissions.md`).

## 2. How the active tenant is chosen and validated

1. The client sends the active tenant in the `X-Tenant-Id` header on every API call.
2. The API resolves the caller from the Supabase JWT (identity only — `sub`, `email`, `aal`).
3. The API reads `memberships` **from the database** for that `(user_id, tenant_id)` pair and
   rejects the request with 403 when no row exists, or 423 when `tenants.status = 'suspended'`.
4. The resolved role — not anything the client sent — is what authorization uses.
5. The database session is then scoped so RLS applies to every statement (see §4).

A missing or unknown `X-Tenant-Id` is an error; the API never falls back to "the user's only
tenant" or to `last_tenant_id`, because both turn a UI convenience into an access decision.

## 3. Why membership is not read from the JWT

Supabase access tokens are refreshed on an interval (one hour by default). Anything embedded in
them is therefore **stale by up to that interval**. Decision D19 removes the custom access-token
hook entirely. The consequences, and why each matters:

| Concern | With membership claims in the JWT | With database lookup (chosen) |
|---|---|---|
| **Stale claims** | A role downgraded from Admin to Viewer keeps Admin rights until refresh | Effective on the next request |
| **Revocation** | Removing a member leaves a usable token | Membership row is gone; request fails |
| **Tenant suspension** | Not reflected until refresh | Checked per request |
| **Token size** | Grows with the number of tenants and assignments; large headers for multi-tenant users | Constant size |
| **Assignment changes** | Field Supervisor scope changes are delayed | Immediate |
| **Cost** | None | One indexed lookup per request |

**D52 (proposed):** In P0 and P1 there is **no cache on the authorization path**: `active_tenant()` reads `memberships` from the database on every request, invalidated on membership, assignment or tenant-status writes, and is never used for approval or platform-admin checks. `profiles.last_tenant_id` is never consulted as an authorization input (FR-007, FR-008, FR-012). The 30-second cache described in the paragraph below is therefore **not used** in P0 or P1; a
later phase may opt into it.

The lookup is a primary-key hit on `memberships (user_id, tenant_id)` plus, for Field
Supervisors, one read of `user_assignments`. An optional in-process cache of at most **30 seconds**
per `(user_id, tenant_id)` is permitted; it MUST be invalidated on any write to `memberships`,
`user_assignments` or `tenants.status`, and MUST NOT be used for approval or platform-admin checks,
which always read the database.

## 4. Enforcement layers

Authorization is enforced three times, independently. No layer may be skipped because another
one "already checked".

1. **Next.js** — server components, route handlers and Server Actions verify the session and the
   role before rendering or acting. **`proxy.ts`** (Next.js 16's rename of `middleware.ts` —
   **D54**) only refreshes the session and routes locales; it is **never** an authorization
   boundary, and running on the Node.js runtime does not make it one. The prohibition binds
   whichever of the two filenames exists.
2. **FastAPI** — dependencies `current_user()`, `active_tenant()`, `require_role(...)` and
   `require_scope(...)` run before the handler. Assignment scope is enforced here, not only in the
   UI.
3. **Postgres RLS** — every tenant-owned table has RLS enabled with explicit policies. The API
   runs user requests as the least-privilege `api_user` role, which may only assume
   `authenticated` (D18); it never connects as `postgres` and never uses the service role for a
   user-facing read or write.

RLS policies call security-definer helpers with a fixed `search_path`:

```
app.current_uid()                      -- auth.uid()
app.has_membership(tenant_id)          -- membership exists, WHATEVER the tenant's status
app.is_member(tenant_id)               -- membership exists AND tenant active
app.has_role(tenant_id, roles[])       -- role check (tenant must be active)
app.shares_active_tenant(user_id)      -- the caller shares an active tenant with that person
app.region_descendants(tenant_id, region_id)
app.assigned_region_ids(tenant_id)
app.in_assigned_scope(tenant_id, location_id)
app.is_platform_admin()
```

**`has_membership` and `is_member` are not interchangeable (D38).** `is_member` folds in
`tenants.status = 'active'`. With only that helper, a member of a *suspended* tenant could not read
`tenants.status`, so the API could not tell 403 (not a member) from 423 (tenant suspended) — and
FB-001 requires a clear suspension message. The rule: **data policies use `is_member`; only the
`tenants` and `memberships` rows use `has_membership`.** Using `has_membership` on a data table
would hand a suspended tenant's members their business data back.

Every helper is PL/pgSQL, `stable`, `security definer`, with `set search_path = ''` and
fully-qualified names, `revoke all … from public` and `grant execute … to authenticated`.
`security definer` is what stops a policy on `memberships` from recursing while it reads
`memberships`. They are PL/pgSQL rather than `language sql` deliberately: an SQL-language body is
resolved against the catalogue at creation time, which would break the migration order that lets
every table carry its own policies in its own file (`design/p0-core-schema.md` §2).

## 5. Preventing cross-tenant references

A foreign key on `id` alone allows a row in tenant A to point at a row in tenant B. Every
tenant-owned child therefore references its parent **with the tenant included**:

```sql
-- parent exposes a tenant-qualified unique key
ALTER TABLE companies  ADD CONSTRAINT companies_tenant_id_key  UNIQUE (tenant_id, id);
ALTER TABLE locations  ADD CONSTRAINT locations_tenant_id_key  UNIQUE (tenant_id, id);

-- child carries tenant_id and references the composite key
ALTER TABLE products
  ADD CONSTRAINT products_company_fk
  FOREIGN KEY (tenant_id, company_id) REFERENCES companies (tenant_id, id) ON DELETE CASCADE;
```

This pattern is mandatory for: `products`, `product_features`, `prices`, `market_shares`,
`revenues`, `reviews`, `messaging`, `headcounts`, `locations`, `store_images`, `campaigns`,
`sales_estimates`, `field_visits`, `observations`, `uploads`, `project_companies`,
`project_members`, `user_assignments`, `ai_conversations`, `reports`. A migration that adds a
tenant-owned table without it fails review.

`tenant_id` is `NOT NULL` everywhere and never updatable: a trigger rejects any `UPDATE` that
changes it, so a row cannot be moved between tenants.

## 6. The platform admin exception

A Platform Super Admin is not a tenant member and gets **no business data access by default**.
Platform endpoints use the service role, operate on tenant metadata (lifecycle, members, usage,
jobs) and are audited on every call. Reading a tenant's business data is a break-glass action that
requires an explicit, time-boxed grant recorded in `audit_log`; it is not part of the MVP UI.

## 7. Required tests

Every item is a merge blocker.

| Test | Layer |
|---|---|
| For every tenant-owned table: a member of tenant A attempting SELECT/INSERT/UPDATE/DELETE on a tenant-B row fails | pgTAP |
| `anon` has no grants on any application table, **and no `usage` on schema `public`** — asserted over the whole `pg_class` catalogue, not table by table | pgTAP |
| `api_user` exists with `noinherit`, is a member of `authenticated` **and nothing else**, and holds no `rolbypassrls`; no application role holds `rolsuper` | pgTAP |
| Every table in `public` has RLS enabled and **exactly four** policies, named by convention, each `TO authenticated` — a catalogue-driven count, so a table added later without policies fails the day it is written | pgTAP |
| A member of a suspended tenant reads no business data, **but can still read `tenants.status`** for that tenant, so the API can return 423 rather than 403 | pgTAP |
| Composite-FK violation: inserting a child whose parent belongs to another tenant fails | pgTAP |
| `tenant_id` cannot be updated | pgTAP |
| Role downgrade takes effect on the next request (no stale-claim window beyond the cache TTL) | pytest |
| Membership removal immediately denies access | pytest |
| `X-Tenant-Id` for a tenant the caller does not belong to returns 403 | pytest |
| A forged or absent `X-Tenant-Id` never resolves to a default tenant | pytest |
| Field Supervisor outside assigned scope is denied at the API and by RLS | pytest + pgTAP |
| Every API endpoint, called with a tenant-A token against tenant-B ids, returns 403/404 | pytest, generated over the route table |
