# Phase 1 Data Model — Foundation: Tenancy, Roles, Regions and Assignment Scope

**Feature**: `001-foundation-tenancy-roles` · **Date**: 2026-12-03 · **Plan**: [plan.md](./plan.md)

The eight foundation tables are the design of record (**D35**) and their verbatim DDL lives in
`docs/design/p0-foundation-tables.md` and `docs/design/p0-core-schema.md`. **This document does not
restate that SQL.** It states the entities as the specification sees them, the rules each field
carries, the two tables and four triggers that are **new here**, the state transitions, and the
mapping from every functional requirement to the thing that enforces it.

---

## 1. House rules, applied to every tenant-owned table

Nine rules, from `p0-core-schema.md` §3, assumed everywhere below and never repeated per table:

1. `tenant_id uuid NOT NULL REFERENCES public.tenants(id) ON DELETE CASCADE`
2. `UNIQUE (tenant_id, id)`, present even where nothing references it yet
3. Every child reference includes the tenant: `FOREIGN KEY (tenant_id, parent_id) REFERENCES parent (tenant_id, id)`
4. `BEFORE UPDATE` trigger `app.tg_tenant_id_immutable()`
5. RLS enabled with **exactly four** policies — `<table>_select|insert|update|delete`, each `TO authenticated`, denying with `false` where no legitimate path exists
6. Explicit `GRANT` per table, by column where a column must never be read
7. A leading `(tenant_id, …)` index on every access path
8. `created_at`, and `updated_at` maintained by `app.tg_set_updated_at()` where rows are mutable
9. The table's pgTAP file lands in the same pull request

**Three tables are not tenant-owned, each for a stated reason**: `profiles` (belongs to a person,
who may belong to several tenants — D6), `platform_admins` (platform status is not a membership —
D36), `platform_audit_log` (its actions have no tenant — D37). **Three more are added by this
feature**: `security_events`, `auth_throttle` and `auth_throttle_pairs`, justified in plan
Complexity Tracking 1 and 2. The seven-name allow-list in the catalogue test is exactly these six
plus `tenants`.

## 2. Migration order

Fourteen forward-only migrations. The logical order is fixed; the CLI's timestamp prefix only has
to preserve it.

| # | Migration | Adds | Source |
|---|---|---|---|
| 1 | `foundation_schemas_extensions` | schemas `app`, `audit`; postgis, pg_trgm, pgtap, pg_cron; **the privilege baseline that revokes `anon`** | `p0-core-schema.md` §4 |
| 2 | `foundation_enums` | five enums (§3) | §5 |
| 3 | `foundation_trigger_functions` | `tg_tenant_id_immutable`, `tg_set_updated_at`, `tg_append_only`, `tg_columns_immutable` | §6 |
| 4 | `foundation_authz_helpers` | the nine helpers | §7 |
| 5 | `foundation_audit` | `audit_log`, `platform_audit_log`, `audit.write`, `audit.write_platform` | §8 |
| 6 | `foundation_tenants` | `tenants` | tables §1 |
| 7 | `foundation_profiles` | `profiles`, the `auth.users` profile trigger, **`erased_at` and `app.erase_person`** | tables §2 + RD-03 |
| 8 | `foundation_memberships` | `memberships`, change guard, **two new triggers** | tables §3 + RD-04 |
| 9 | `foundation_platform_admins` | `platform_admins`, **the mirror guard** | tables §4 + RD-04 |
| 10 | `foundation_invitations` | `invitations`, column grants, `app.accept_invitation` | tables §5 |
| 11 | `foundation_regions` | `regions`, **the cycle and depth trigger** | tables §6 + RD-08 |
| 12 | `foundation_user_assignments` | `user_assignments`, **the supervisor-role guard** | tables §7 + RD-04 |
| 13 | `foundation_security_events` | **`security_events`, `audit.write_security_event`** | RD-02 |
| 14 | `foundation_auth_throttle` | **`auth_throttle`, `auth_throttle_pairs`, `app.throttle_check_and_count`, the prune job** | RD-01, RD-07 |

**Helpers precede the tables they read** (migration 4 before 8). PL/pgSQL bodies are syntax-checked
at creation and resolved only at call time, which is what lets every table migration carry its own
policies. Every helper is therefore PL/pgSQL and **never `language sql`**, whose body *is* resolved
at creation and would fail.

Outside the migration chain, because each needs a value that must not enter version control:
`supabase/scripts/create_api_user.sql` (P0.9) and `supabase/scripts/bootstrap_platform_admin.sql`
(P0.10). Both are asserted afterwards by pgTAP — FR-051, FR-052.

## 3. Enums

| Enum | Values | Rule |
|---|---|---|
| `app.tenant_status` | `active`, `suspended` | — |
| `app.member_role` | `owner`, `admin`, `analyst`, `field_supervisor`, `viewer` | **Five values, not six.** Platform Super Admin is a `platform_admins` row (D36). Declaration order is for readability: Postgres orders enum values by declaration, so `role >= 'analyst'` compiles and silently changes meaning when a value is inserted. Authorization always uses `app.has_role(tenant, roles[])` with an explicit array — FR-025 |
| `app.assignment_scope` | `region`, `location` | `location` is accepted into the contract and refused until P2 — FR-038, D40 |
| `app.actor_type` | `user`, `service`, `system` | — |
| `app.approved_edit_policy` | `reopen_review`, `allow_with_audit` | Carried on `tenants`; consumed from spec `005` |

## 4. Entities

### 4.1 Tenant — `public.tenants`

One customer organisation. Owns every piece of business information in the product.

| Field | Rule |
|---|---|
| `id` | `uuid` from `gen_random_uuid()` — opaque and unguessable, so an identifier alone reveals nothing |
| `name`, `slug` | 1–200 characters; slug `^[a-z0-9][a-z0-9-]{1,62}$`, unique |
| `country`, `base_currency` | ISO-shaped: `^[A-Z]{2}$`, `^[A-Z]{3}$` |
| `default_locale` | `en` or `ar`, default `en` |
| `status` | `app.tenant_status`, default `active`. Immutable through the tenant API; moves only through `/platform/*` |
| `auto_approve_enabled`, `ai_confidence_threshold`, `approved_edit_policy`, `ai_external_allowed` | Carried now, consumed from spec `005`. The safe value is the default, not a choice someone must remember |

**Policies**: `select` — `app.has_membership(id) or app.is_platform_admin()`. **`has_membership`,
not `is_member`**, so a member of a suspended tenant can still read `status` and be shown the clear
message — FR-011. `update` — owner or admin, with `app.tg_columns_immutable('status','slug','created_by')`.
`insert`, `delete` — `false`: tenants are created only by the operator — FR-050.

### 4.2 Person — `public.profiles`

One human with one account. Not tenant-owned (D6).

| Field | Rule |
|---|---|
| `user_id` | PK, `references auth.users(id) on delete cascade` |
| `full_name` | 1–200 characters |
| `locale` | `en` or `ar` |
| `theme` | `dark` (default) or `light` — D47; the preference only, the themes are spec `003` |
| `last_tenant_id` | Nullable FK. **A UI default, never an authorization input** — carries a `comment on column` saying so, and `active_tenant()` never reads it (FR-007) |
| `erased_at` | **New (RD-03)**, nullable. Set by `app.erase_person`; never cleared |

Exactly one row per account, created by the `after insert on auth.users` trigger
`app.tg_create_profile()` with `on conflict do nothing` — never zero, never two (FR-022).

**Policies**: `select` — own row, or `app.shares_active_tenant(user_id)`, or platform admin.
`update` — own row only. `insert`, `delete` — `false`: rows arrive by trigger and leave by cascade.

**Erasure (FR-043 – FR-045)**. `app.erase_person(p_user uuid)` sets `full_name` to a non-identifying
placeholder, nulls `last_tenant_id`, sets `erased_at`, and writes `person.erased` to
`platform_audit_log`. It touches **no audit row**, so FR-040 keeps no exception. The platform path
then replaces the address in `auth.users` with a unique non-routable value and bans the account; the
row itself is never deleted, which is what keeps two erased people distinguishable — see 4.8.

### 4.3 Membership — `public.memberships`

The fact that a person belongs to a tenant, with the single role they hold there. **The only
authority on membership and role** — FR-008.

| Field | Rule |
|---|---|
| `tenant_id`, `user_id` | `UNIQUE (tenant_id, user_id)` — one role per person per tenant (FR-013), and the FK target for `user_assignments` |
| `role` | `app.member_role`, exactly one (FR-023) |

`memberships_user_idx on (user_id, tenant_id)` serves `GET /me` and is the primary-key hit
`active_tenant()` performs on every request.

**Policies**: `select` — own row, or `app.has_role(tenant_id, ['owner','admin','analyst'])`, or
platform admin. `insert` — **`false`**: membership is created only by the security-definer
`app.accept_invitation`, because the accepting person is not yet a member and can satisfy no insert
policy (D39). `update`, `delete` — owner or admin, through the guards below.

**Triggers on this table**

| Trigger | Does | Requirement |
|---|---|---|
| `app.tg_membership_change_guard()` | An admin may not create, re-role or remove an owner; the **last** owner can be neither removed nor downgraded. Counts owners `FOR UPDATE`, so two simultaneous downgrades serialise instead of both reading "two owners" and both succeeding. Raises `42501` and `P0001` | FR-028, FR-030 |
| `app.tg_withdraw_assignments_on_role_change()` **(new, RD-04)** | AFTER UPDATE OF `role`: when the old role is `field_supervisor` and the new one is not, sets `revoked_at = now()` on every live assignment for that `(tenant_id, user_id)` and writes one `assignment.revoked` audit row per assignment with `reason: role_changed`. Restores nothing on a return to Field Supervisor | FR-036a |
| `app.tg_membership_no_platform_admin()` **(new, RD-04)** | BEFORE INSERT OR UPDATE: refuses if the person holds a `platform_admins` row. Raises `P0005`. Fires inside `app.accept_invitation` too, which is security-definer and so satisfies no policy | FR-024 |
| `app.tg_columns_immutable('tenant_id','user_id')` | A membership never changes which tenant or which person it is about | FR-001 |

### 4.4 Platform Administrator — `public.platform_admins`

One row per platform operator. **Deliberately not a membership** (D36), and confers no access to
customer business information — FR-027.

`select` — `app.is_platform_admin()`, self-referential and safe only because the helper is
security-definer. `insert`, `update`, `delete` — `false`; rows arrive through the service role, and
the **first** one through `bootstrap_platform_admin.sql`, which is why establishing it stores no
credential and no personal identifier in the change history — FR-051.

**New (RD-04)**: `app.tg_platform_admin_no_membership()` BEFORE INSERT refuses a user who holds any
membership — the mirror of 4.3's guard, so FR-024 holds from both directions.

### 4.5 Invitation — `public.invitations`

A pending offer of membership at a given role. **Defined here because it is the only origin of an
account (FR-014); its workflow is spec `002`.**

| Field | Rule |
|---|---|
| `email` | Lowercased and trimmed, shape-checked |
| `role` | `app.member_role` |
| `token_hash` | `bytea`, `octet_length = 32` — the cheapest guard against a raw token being written there by mistake. **Not granted to `authenticated` at column level**, because RLS cannot hide a column |
| `expires_at` | `> created_at` and `<= created_at + interval '7 days'` — the 7-day limit made structural |
| `accepted_at`, `revoked_at`, `superseded_by` | Lifecycle, never deletion. `superseded_by` takes a composite FK within the tenant |

`invitations_one_live_per_email` — a **partial unique index** on `(tenant_id, email)` where none of
the three lifecycle columns is set. This is "reject when a live invitation already exists" enforced
in the database rather than in a service that can race itself.

`delete` is `false`: revocation is an `UPDATE`, so the trail survives.
`app.tg_columns_immutable('tenant_id','email','token_hash','role')`: a resend issues a new row.

`app.accept_invitation(p_token_hash bytea)` is security-definer and raises **one identical
`P0002`** for every failure — expired, revoked, superseded, already accepted, unknown, wrong address
— so the endpoint cannot be used to learn which tokens exist.

### 4.6 Region — `public.regions`

A named area within one tenant, optionally inside a parent region of the same tenant.

| Field | Rule |
|---|---|
| `name_en`, `name_ar` | **Both required**, 1–160 characters — the product is fully bilingual and a region name appears in both interfaces (FR-031) |
| `parent_region_id` | Composite self-reference `(tenant_id, parent_region_id) → (tenant_id, id)` `ON DELETE RESTRICT`, so a parent can never be in another tenant (FR-032) and a region with children is refused rather than orphaning somebody's scope |
| `country` | `^[A-Z]{2}$` |
| `geom` | Nullable `geometry(MultiPolygon, 4326)`, GiST-indexed; unused until P2 |

`UNIQUE (tenant_id, name_en)`; `regions_tenant_parent_idx on (tenant_id, parent_region_id)`.

**New (RD-08)**: `app.tg_region_no_cycle()` BEFORE INSERT OR UPDATE OF `parent_region_id` walks the
ancestor chain in a loop bounded at nine iterations and refuses, with distinguishable codes:

| Condition | Code | Problem |
|---|---|---|
| The chain returns to the row itself | `P0006` | `region_hierarchy_invalid`, `reason: cycle` |
| Depth would exceed **8** | `P0007` | `region_hierarchy_invalid`, `reason: depth_exceeded` |
| Parent in another tenant | caught by the composite FK | `region_hierarchy_invalid`, `reason: cross_tenant_parent` |

The cap matches `app.region_descendants`'s recursion cap exactly, so the tree can never be deeper
than the function that reads it will walk.

**Policies**: `select` — `app.is_member(tenant_id)` or platform admin; `insert`, `update`, `delete`
— owner or admin, per the matrix.

### 4.7 Assignment — `public.user_assignments`

The fact that a Field Supervisor is responsible for a region, including everything beneath it.

| Field | Rule |
|---|---|
| `(tenant_id, user_id)` | Composite FK to `memberships` `ON DELETE CASCADE` — removing a membership takes its scope with it |
| `scope_type` | `region` or `location` |
| `region_id` | Composite FK to `regions` `ON DELETE RESTRICT` |
| `location_id` | **`CHECK (location_id is null)` — P0 only.** `locations` is a P2 table, so its composite FK cannot exist yet, and a column with no composite FK is exactly how a dangling cross-tenant reference appears. The P2 migration adds the key and drops this CHECK in the same file (D40) |
| `can_submit` | Default `true`; consumed from spec `008` |
| `revoked_at` | **Revocation is a column, not a delete** — FR-036. `revoked_at is null` appears in the partial unique index, the access index and every helper that resolves scope |

`CHECK (num_nonnulls(region_id, location_id) = 1)` and a `scope_type`-matches-target CHECK.
`user_assignments_live_unique` is a partial unique index on
`(tenant_id, user_id, coalesce(region_id, location_id)) where revoked_at is null`.

**New (RD-04)**: `app.tg_assignment_role_guard()` BEFORE INSERT refuses an assignment whose member's
role is not `field_supervisor`, raising `P0008` → `assignment_role_invalid`. The permission matrix
narrows scope only in that role's column, so an assignment anywhere else is meaningless and is
refused rather than stored and ignored — FR-033.

**Policies**: `select` — own rows, or `app.has_role(tenant_id, ['owner','admin','analyst'])`, or
platform admin, so a supervisor can see their own scope; `insert`, `update`, `delete` — owner or
admin.

**Absence grants nothing.** Every scope-resolving helper returns the empty set for a supervisor with
no live assignment, and no policy treats an empty scope as unrestricted — FR-035.

### 4.8 Audit Entry — `public.audit_log` and `public.platform_audit_log`

Two tables, because Principle I forbids a nullable `tenant_id` on a tenant-owned table and operator
actions have no tenant (D37) — FR-041.

| Field | Rule |
|---|---|
| `id` | `bigint generated always as identity` |
| `tenant_id` | `NOT NULL` on `audit_log`; the column does not exist on `platform_audit_log` |
| `actor_id` | **`references auth.users(id) ON DELETE RESTRICT`** — changed from `SET NULL` by RD-03. An indirect reference only: the row never copies a name or an address (FR-043), and a delete that would collapse two erased actors into one `NULL` now fails loudly (FR-045) |
| `actor_type` | `user`, `service` or `system` |
| `action` | `^[a-z][a-z_]*\.[a-z][a-z_]*$`, and a member of the closed registry in `packages/py-core/domain/audit_actions.py`. The regex catches the shape, the registry catches the typo |
| `entity_type`, `entity_id`, `metadata`, `ip`, `created_at` | `ip` is passed in by the API from the request, never derived in the database |

**Append-only, enforced three ways** — no `UPDATE`/`DELETE` grant to anyone, deny policies for both
commands, and `app.tg_append_only()` as a `BEFORE UPDATE OR DELETE` trigger — so neither the table
owner nor the service role can rewrite history (FR-040).

`audit.write(...)` and `audit.write_platform(...)` are the only insert paths, security-definer and
owned by the table owner, and therefore not subject to the deny policy. `select` on `audit_log` —
owner, admin or platform admin, own tenant only (FR-042). Indexes
`(tenant_id, created_at desc)` and `(tenant_id, entity_type, entity_id)`.

**Session events.** Sign-in writes `session.started` to `platform_audit_log` with the authentication
strength (`aal`) in `metadata` — FR-019 — and carries no address. A refused sign-in writes
`session.refused` with the reason and a key-hash prefix, never the address.

### 4.9 Security Event — `public.security_events` **(new, RD-02)**

An operator-side record that an attempt to cross a tenant boundary or exceed an assigned scope was
refused. **Deliberately not part of any tenant's audit trail** — FR-048.

| Field | Rule |
|---|---|
| `id` | `bigint generated always as identity` |
| `actor_id` | Nullable `references auth.users(id) ON DELETE RESTRICT` — null when the caller was unauthenticated |
| `target_tenant_id` | `uuid`, nullable, **no foreign key, and deliberately not named `tenant_id`**. A probe at an identifier that was never issued must still be recorded (FR-047 with FR-010), which a foreign key would prevent |
| `kind` | `cross_tenant_read`, `cross_tenant_write`, `out_of_scope`, `not_a_member`, `role_refused` |
| `route`, `method`, `entity_type`, `entity_id` | What was attempted — FR-047 |
| `ip`, `request_id`, `created_at` | — |

**Policies**: `select` — `app.is_platform_admin()` **only**; `insert`, `update`, `delete` —
`false`. No grant beyond `select` to `authenticated`, and `app.tg_append_only()` on update and
delete, so the same three-way append-only guarantee as the audit tables holds here.

`audit.write_security_event(...)` is the only insert path. The API calls it **after the response is
determined**, in its own short transaction, never inside the caller's (which may be rolled back) —
so recording a refusal cannot change the refusal, and adds no latency that would make a refused
call distinguishable by timing (FR-049).

Thresholds, alert routing and retention are spec `014`. This feature guarantees only that the signal
exists and is complete at the moment of refusal.

### 4.10 Sign-in throttle — `public.auth_throttle` **(new, RD-01, RD-07)**

Not an entity the product talks about; a counter the sign-in path consults.

| Field | Rule |
|---|---|
| `scope` | `email` or `origin` — independent caps, so one source cannot cycle through many addresses while each stays under its own limit. **Per origin: 100 failed attempts per hour** (FR-021b) |
| `key_hash` | `bytea`, SHA-256 of the lowercased address or of the origin. **The table holds no address and no IP in the clear**, so it is not itself an enumeration oracle |
| `window_start` | Hour bucket; `UNIQUE (scope, key_hash, window_start)` |
| `failure_count`, `last_failure_at` | — |

`app.throttle_check_and_count(p_scope, p_key_hash, p_limit)` is security-definer, granted to
`authenticated`, and returns the decision plus the delay the API should await. Windows expire by
themselves and `pg_cron` prunes hourly, so a refusal clears with no administrator, no support
request and no password reset (FR-021a). No grant to `anon`; `select` is denied to `authenticated`
so a client can never read the counters.

### 4.11 Distinct-address counter — `public.auth_throttle_pairs` **(new, FR-021d)**

| Field | Rule |
|---|---|
| `origin_hash`, `email_hash` | Both `bytea` SHA-256. `UNIQUE (origin_hash, email_hash, window_start)`, so one row per (origin, address) pair per hour |
| `window_start` | Hour bucket, pruned by the same hourly job |

**Why a second table rather than a column.** FR-021d caps the number of **distinct** addresses one
origin tries per hour at 20. That is a cardinality question, and a counter cannot answer it: the
pairs have to be stored to be counted. The insert is `on conflict do nothing`, so the row count for
an origin and window **is** the distinct-address count, and the cap fires at the twenty-first
address — far earlier than the hundred-attempt cap, and far above the dozen attempts a shared
office connection produces on a bad morning. Same privileges as `auth_throttle`: no grant to
`anon`, no `select` for `authenticated`, written only through the security-definer path.

## 5. Relationships

```
auth.users ──1:1── profiles                      (trigger-created, cascade-deleted)
     │
     ├──1:N── memberships ──N:1── tenants        (UNIQUE (tenant_id, user_id))
     │             │
     │             └──1:N── user_assignments ──N:1── regions
     │                                                  └──self, within tenant, ≤ 8 deep
     ├──0:1── platform_admins                    (mutually exclusive with any membership)
     ├──0:N── audit_log         (actor, ON DELETE RESTRICT)
     ├──0:N── platform_audit_log(actor, ON DELETE RESTRICT)
     └──0:N── security_events   (actor, ON DELETE RESTRICT)

tenants ──1:N── invitations ──self, within tenant (superseded_by)
tenants ──1:N── regions, user_assignments, audit_log   (all ON DELETE CASCADE)
security_events ──×── tenants                    (target_tenant_id: no FK, by design)
auth_throttle   ──×── anything                   (standalone counter)
```

## 6. State transitions

**Tenant status** — `active ⇄ suspended`, operator only, through `/platform/*`, audited in
`platform_audit_log`. `status` is immutable through the tenant API. A member of a suspended tenant
reads `tenants.status` through `has_membership` and no business data through `is_member`.

**Membership role** — any value to any other, subject to four rules: only an owner may touch an
owner (FR-030); the last owner can be neither removed nor downgraded, under concurrency too
(FR-028); a transfer of ownership promotes the recipient **before** the predecessor is demoted, so
the tenant has an owner at every instant (FR-029); and leaving `field_supervisor` revokes every live
assignment (FR-036a). A return to `field_supervisor` grants nothing back.

**Invitation** — `live → accepted | revoked | superseded | expired`. One live invitation per address
per tenant. Terminal in every direction; a resend creates a new row. Acceptance is one call, also
for a person with no account (D80), and is idempotent by construction — row lock, `accepted_at`, and the
unique `(tenant_id, user_id)` membership key — which is why `Idempotency-Key` can be accepted and
ignored until P2.

**Assignment** — `live → revoked`, never deleted. Revocation takes effect on the next action
(FR-036) and is reached three ways: directly by an administrator, by cascade when the membership is
removed, and by the role-change trigger.

**Person** — `active → erased`, one way. `erased_at` is never cleared. Every audit row naming them
survives unmodified and still shows that a distinct individual acted (FR-044, FR-045).

## 7. Requirement → enforcement

| FR | Enforced by |
|---|---|
| FR-001 | `tenant_id NOT NULL` + `app.tg_tenant_id_immutable()` on every tenant-owned table |
| FR-002 | RLS policies **and** `active_tenant()` / `require_role()` / `require_scope()` — independently |
| FR-003, FR-003a, FR-049 | One shared refusal path (RD-06); byte-identical bodies plus a 10% median-latency bound over 200 paired samples; the security-event write is off the response path |
| FR-004 | Privilege baseline revoking `anon` in `public`; Data API disabled (D41) |
| FR-005 | pgTAP `020_rls_coverage`, generated over `pg_class`, plus the six-name untenanted allow-list |
| FR-006 | Composite foreign keys everywhere (house rule 3) |
| FR-007 | `X-Tenant-Id` required; `last_tenant_id` carries a comment and is never read by `active_tenant()` |
| FR-008, FR-009, FR-012 | Database read per request, no cache (RD-05) |
| FR-010, FR-011 | `has_membership` beside `is_member` (D38); four distinct problem slugs |
| FR-013 | `UNIQUE (tenant_id, user_id)` + one `X-Tenant-Id` per request |
| FR-014, FR-015 | Public sign-ups and anonymous sign-ins disabled; `invitations` the only origin |
| FR-016 – FR-018, FR-017a, FR-020 | Supabase Auth configuration, `p0-auth-and-contract.md` §2. **FR-017's breach half is production-only and blocking at Gate 3 / R1** — EC-02, action A23 |
| FR-019 | `session.started` in `platform_audit_log` with `metadata.aal` |
| FR-021, FR-021a–c | `auth_throttle` + `app.throttle_check_and_count` behind the `/auth/*` proxy (RD-01) |
| FR-021d | `auth_throttle_pairs`, counted per origin and window (§4.11) |
| FR-022 | `app.tg_create_profile()` with `on conflict do nothing` |
| FR-023, FR-026 | Five-value enum; the matrix in `packages/py-core/domain/roles.py`, tested cell by cell |
| FR-024 | `app.tg_membership_no_platform_admin()` and its mirror |
| FR-025 | `app.has_role(tenant, roles[])` only; a lint rule bans ordinal role comparison |
| FR-027 | No platform-admin branch in any business-data policy |
| FR-028, FR-030 | `app.tg_membership_change_guard()` with `FOR UPDATE` |
| FR-029 | `POST /members/transfer-ownership`, promote-then-demote in one transaction |
| FR-031, FR-032 | Both name columns required; composite parent FK + `app.tg_region_no_cycle()` |
| FR-033 | `app.tg_assignment_role_guard()` |
| FR-034 | `app.region_descendants` + `app.assigned_region_ids` |
| FR-035 | Empty scope returns the empty set; no policy reads absence as permission |
| FR-036, FR-036a | `revoked_at` + `app.tg_withdraw_assignments_on_role_change()` |
| FR-037 | `require_scope()` **and** RLS `USING`/`WITH CHECK` |
| FR-038 | `CHECK (location_id is null)` + `assignment_target_not_yet_supported` 422, contract shape final |
| FR-039, FR-042 | `audit.write` in the same transaction as every change; `GET /audit-log` with CSV |
| FR-040 | No grant, deny policies, `app.tg_append_only()` |
| FR-041 | Two audit tables |
| FR-043 – FR-045, FR-045a | Indirect `actor_id` with `ON DELETE RESTRICT`; `app.erase_person` touches no audit row; the account is retained and disabled, never deleted |
| FR-046, FR-046a – FR-048 | `security_events` + `audit.write_security_event` from the four refusal points, which are the complete set of refusal events — the data store refuses by returning nothing and reports none |
| FR-050, FR-051 | `tenants` insert `false`; `bootstrap_platform_admin.sql` |
| FR-052 | `api_user` with `noinherit`, member of `authenticated` only, no `BYPASSRLS`; asserted by pgTAP |
