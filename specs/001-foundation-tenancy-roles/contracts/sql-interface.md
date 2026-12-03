# SQL Contract — Helpers, Functions, Triggers and Privileges

**Feature**: `001-foundation-tenancy-roles` · **Date**: 2026-12-03

The database is an interface in this feature, not an implementation detail: every RLS policy calls
these helpers, the API calls these functions, and the migration order depends on their signatures
being fixed before the tables that use them exist. Verbatim bodies for the nine helpers and the
generic triggers are in `docs/design/p0-core-schema.md` §6 and §7; this document fixes the
**contract** — signature, meaning, and what may never change.

## 1. Rules every function here obeys

- **PL/pgSQL, never `language sql`.** An SQL body is resolved against the catalogue at creation
  time, which would break the migration order that lets each table carry its own policies.
- `security definer`, `set search_path = ''`, fully-qualified names. `security definer` is what stops
  a policy on `memberships` from recursing while it reads `memberships`.
- Read-only helpers are `stable`.
- `revoke all … from public`; `grant execute … to authenticated` explicitly, per function.
- A `null` argument returns `false` or the empty set — never an error, and never `true`.

## 2. Authorization helpers — the signatures policies depend on

| Signature | Returns | Meaning |
|---|---|---|
| `app.current_uid()` | `uuid` | `auth.uid()`, wrapped so policies have one name for it |
| `app.has_membership(p_tenant uuid)` | `boolean` | A membership exists, **whatever the tenant's status** |
| `app.is_member(p_tenant uuid)` | `boolean` | A membership exists **and** the tenant is active |
| `app.has_role(p_tenant uuid, p_roles app.member_role[])` | `boolean` | Membership, active tenant, and the role is in the array |
| `app.is_platform_admin()` | `boolean` | A `platform_admins` row exists for the caller |
| `app.shares_active_tenant(p_user uuid)` | `boolean` | Caller and that person share an active tenant |
| `app.region_descendants(p_tenant uuid, p_region uuid)` | `setof uuid` | That region and every region beneath it, within one tenant, **recursion capped at 8** |
| `app.assigned_region_ids(p_tenant uuid)` | `setof uuid` | The caller's live region scope, expanded through the tree. Empty for a supervisor with no live assignment |
| `app.in_assigned_scope(p_tenant uuid, p_location uuid)` | `boolean` | A live assignment covers that store. **Final signature, P0 body**: resolves direct store assignments only until spec `008` replaces the body under the same signature |

**`has_membership` and `is_member` are not interchangeable (D38).** The rule: **data policies use
`is_member`; only the `tenants` and `memberships` rows use `has_membership`.** Using
`has_membership` on a data table hands a suspended tenant's members their business data back.

**`in_assigned_scope` answers one question only** — "does the caller hold a live assignment covering
this store". Owner, Admin and Analyst are not scope-limited, so a policy combines the two
explicitly:

```sql
app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[])
  or app.in_assigned_scope(tenant_id, location_id)
```

rather than burying that rule inside the helper, where it would be invisible at the point of use.

**Never compare roles ordinally.** Postgres orders enum values by declaration, so `role >= 'analyst'`
compiles and means something that changes the day a value is inserted. `has_role` with an explicit
array is the only permitted form — FR-025, and a lint rule enforces it.

## 3. Write paths — the only ways to insert

| Signature | Security | Contract |
|---|---|---|
| `audit.write(p_tenant uuid, p_action text, p_entity_type text, p_entity_id uuid default null, p_metadata jsonb default '{}', p_actor_type app.actor_type default 'user', p_actor_id uuid default null, p_ip inet default null)` → `bigint` | definer, `grant execute … to authenticated` | The **only** insert path into `audit_log`. `p_action` must match `^[a-z][a-z_]*\.[a-z][a-z_]*$` **and** be a member of the registry in `packages/py-core/domain/audit_actions.py`. `p_ip` comes from the API; it is never derived in the database |
| `audit.write_platform(...)` | definer | The same, minus `p_tenant`, into `platform_audit_log` |
| `audit.write_security_event(p_actor uuid, p_target_tenant uuid, p_kind text, p_route text, p_method text, p_entity_type text default null, p_entity_id uuid default null, p_ip inet default null, p_request_id text default null)` → `bigint` | definer | **New (RD-02).** The only insert path into `security_events`. Called by the API **after the response is determined**, in its own transaction. `p_target_tenant` may name a tenant that does not exist, and that is the point |
| `app.accept_invitation(p_token_hash bytea)` → `uuid` | definer | Validates under `FOR UPDATE`, creates the membership and any pending assignments, sets `accepted_at`, writes the audit row — all in one transaction. **One identical `P0002` for every failure** |
| `app.erase_person(p_user uuid)` → `void` | definer, platform admin only | **New (RD-03).** Clears `profiles.full_name` to a placeholder, nulls `last_tenant_id`, sets `erased_at`, writes `person.erased` to `platform_audit_log`. **Touches no audit row**, so FR-040 keeps no exception |
| `app.throttle_check_and_count(p_scope text, p_key_hash bytea, p_limit int)` → `record(allowed boolean, delay_ms int, retry_after_s int)` | definer, `grant execute … to authenticated` | **New (RD-01).** Increments the current hour's counter and returns the decision plus the delay the API must await. The API awaits it **after** the transaction closes, so no database connection is held |

`memberships` has `insert` denied to `authenticated` outright, so `app.accept_invitation` is the only
route in — which is why it must be security-definer: the accepting person is not yet a member and can
satisfy no insert policy (D39).

## 4. Trigger functions

Generic, from `p0-core-schema.md` §6:

| Function | Attached as |
|---|---|
| `app.tg_tenant_id_immutable()` | `BEFORE UPDATE` on every tenant-owned table |
| `app.tg_set_updated_at()` | `BEFORE UPDATE` where `updated_at` exists |
| `app.tg_append_only()` | `BEFORE UPDATE OR DELETE` on `audit_log`, `platform_audit_log`, `security_events` |
| `app.tg_columns_immutable('col', …)` | `BEFORE UPDATE`, variadic through `tg_argv` |
| `app.tg_create_profile()` | `AFTER INSERT ON auth.users`, `on conflict do nothing` |

Specific:

| Function | Table / timing | Enforces | Error |
|---|---|---|---|
| `app.tg_membership_change_guard()` | `memberships`, BEFORE UPDATE OR DELETE | Only an owner may touch an owner; the last owner can be neither removed nor downgraded, counted `FOR UPDATE` so two simultaneous requests serialise | `42501`, `P0001` |
| `app.tg_withdraw_assignments_on_role_change()` **new** | `memberships`, AFTER UPDATE OF `role` | Leaving `field_supervisor` revokes every live assignment and audits each one | — |
| `app.tg_membership_no_platform_admin()` **new** | `memberships`, BEFORE INSERT OR UPDATE | A platform admin can hold no membership | `P0005` |
| `app.tg_platform_admin_no_membership()` **new** | `platform_admins`, BEFORE INSERT | The mirror of the above | `P0005` |
| `app.tg_region_no_cycle()` **new** | `regions`, BEFORE INSERT OR UPDATE OF `parent_region_id` | No cycle; depth at most 8. Loop bounded at nine iterations | `P0006`, `P0007` |
| `app.tg_assignment_role_guard()` **new** | `user_assignments`, BEFORE INSERT | The member's role must be `field_supervisor` | `P0008` |

## 5. Error codes → problem slugs

The API maps `SQLSTATE` to a problem slug; nothing else does, and no database message reaches a
response body.

| Code | Slug | HTTP |
|---|---|---|
| `28000` | `unauthenticated` | 401 |
| `42501` | `forbidden` | 403 |
| `P0001` | `last_owner_protected` | 409 |
| `P0002` | `invitation_invalid` | 400 |
| `P0005` | `platform_admin_conflict` | 409 |
| `P0006` | `region_hierarchy_invalid`, `reason: cycle` | 422 |
| `P0007` | `region_hierarchy_invalid`, `reason: depth_exceeded` | 422 |
| `P0008` | `assignment_role_invalid` | 422 |
| `23503` on a composite parent FK | `region_hierarchy_invalid`, `reason: cross_tenant_parent` | 422 |
| `23503` on a region delete | `region_in_use` | 409 |
| `23505` | `conflict`, or the slug of the constraint when one is mapped | 409 |
| anything else | `internal_error`, body carrying none of it | 500 |

## 6. Privileges and the connection role

```sql
-- supabase/scripts/create_api_user.sql — once per project, password supplied at runtime
create role api_user with login noinherit password :'api_user_password';
grant authenticated to api_user;        -- the only role it may assume
alter role api_user set statement_timeout = '15s';
alter role api_user set idle_in_transaction_session_timeout = '30s';
alter role api_user set search_path = '';
```

`noinherit` is the point: `api_user` holds no privilege at all until a request runs
`set local role authenticated`. It is never granted `service_role`, `postgres` or `anon`, and never
`BYPASSRLS` (D18) — FR-052. pgTAP asserts all four negatives, because an over-granted role works
perfectly until the day it matters.

Per request, inside one transaction:

```sql
set local role authenticated;
select set_config('request.jwt.claims',
                  json_build_object('sub', $1, 'role', 'authenticated')::text, true);
```

**The claims blob carries identity only — no tenant, no role, no membership** (D19). Two Supavisor
transaction-mode consequences belong in the scaffold rather than in a later debugging session:
asyncpg's prepared-statement cache must be disabled (`statement_cache_size=0`), and every `set` must
be `set local` or `set_config(..., true)` so it dies with the transaction instead of leaking to the
next borrower of a pooled connection.

**The privilege baseline, in migration 1.** A Supabase project ships with default privileges that
grant every new table to `anon`, so the first migration revokes them, revokes what already exists,
and revokes `usage` on `public` — which is safe precisely because the browser never queries
Postgres (D10) and the Data API is off (D41). `FORCE ROW LEVEL SECURITY` is deliberately not used:
the API never connects as a table owner, and forcing it would break the security-definer helpers
that must read `memberships` and insert audit rows.

**The service role** stays confined to the worker, `/platform/*`, and the one function that creates
an invited auth user on acceptance. Every service-role write is audited. The `/auth/*` proxy of
RD-01 uses the **publishable** key, not the secret one, so it does not widen that confinement.
