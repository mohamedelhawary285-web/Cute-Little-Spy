# P0 Design — Schema Foundations and Authorization Primitives

**Version:** 1.0 · **Date:** 2026-12-02 · **Covers:** WP P0.3 (part), P0.4
**Status:** design only. P0 does not begin until action **A6** is given.
**Normative sources:** constitution §I (non-negotiable), §VI, §VIII, §X ·
`../architecture/multi-tenancy.md` · `../architecture/roles-and-permissions.md` ·
`../architecture/database.md` §1, §9, §10 · `../architecture/security.md` §4, §6

The eight tables themselves, their policies, the pgTAP suite and the findings this design produced
are in `p0-foundation-tables.md`. Scaffold, CI and gate evidence are in `p0-monorepo-and-ci.md`.

## 1. Scope

In P0: the identity, tenancy and access tables of `database.md` §1, the authorization helpers, the
audit write path, and the `api_user` connection role — each with RLS, four explicit policies,
composite unique keys, immutability triggers and pgTAP.

Deliberately **not** in P0: `review_state` and its enum, `app.transition_record`, `record_reviews`,
`record_history`, every market-data and field-operations table, storage buckets, `pgmq` queues and
all `v_*` views. They belong to P2 and depend on nothing added here being changed.

## 2. Migration order

Supabase CLI filenames carry a timestamp prefix; the logical order is what matters and is fixed:

| # | Migration | Adds |
|---|---|---|
| 1 | `foundation_schemas_extensions` | schemas `app`, `audit`; extensions; the privilege baseline (§4) |
| 2 | `foundation_enums` | five enums (§5) |
| 3 | `foundation_trigger_functions` | generic triggers: tenant immutability, `updated_at`, append-only, column immutability (§6) |
| 4 | `foundation_authz_helpers` | `app.current_uid`, `has_membership`, `is_member`, `has_role`, `is_platform_admin`, `shares_active_tenant`, `region_descendants`, `assigned_region_ids`, `in_assigned_scope` (§7) |
| 5 | `foundation_audit` | `audit_log`, `platform_audit_log`, `audit.write` (§8) |
| 6 | `foundation_tenants` | `tenants` (tables doc §1) |
| 7 | `foundation_profiles` | `profiles` + the `auth.users` trigger (tables doc §2) |
| 8 | `foundation_memberships` | `memberships`, last-owner protection, change guard (tables doc §3) |
| 9 | `foundation_platform_admins` | `platform_admins` (tables doc §4) |
| 10 | `foundation_invitations` | `invitations`, column-level grants, `app.accept_invitation` (tables doc §5) |
| 11 | `foundation_regions` | `regions`, cycle guard (tables doc §6) |
| 12 | `foundation_user_assignments` | `user_assignments` (tables doc §7) |

**Why the helpers come before the tables they read.** PL/pgSQL function bodies are only
syntax-checked at creation time, never resolved against the catalogue, so `app.is_member()` can be
created in migration 4 and still reference `public.memberships` created in migration 8. That
ordering is what lets every table migration carry its own RLS policies in the same file, as
`database.md` §10 requires. It is also why **every helper must be PL/pgSQL and never
`language sql`** — an SQL-language body *is* resolved at creation and would fail.

`api_user` is **not** a migration. It needs a password, so it is created by
`supabase/scripts/create_api_user.sql`, run once per project, and asserted by pgTAP (§9).

## 3. House rules, applied to every table in this design

1. `tenant_id uuid NOT NULL REFERENCES public.tenants(id) ON DELETE CASCADE` on every tenant-owned
   table. `tenants` itself, `profiles` and `platform_admins` are the only exceptions, and each is
   explained where it appears.
2. `UNIQUE (tenant_id, id)` on every tenant-owned table, so children can take composite foreign
   keys — present even when nothing references the table yet, because adding it later is a
   migration nobody remembers to write.
3. Every child reference includes `tenant_id`:
   `FOREIGN KEY (tenant_id, parent_id) REFERENCES parent (tenant_id, id)`.
4. `BEFORE UPDATE` trigger `app.tg_tenant_id_immutable()`.
5. `ENABLE ROW LEVEL SECURITY` and **exactly four policies**, one per command, named
   `<table>_select`, `<table>_insert`, `<table>_update`, `<table>_delete`, each `TO authenticated`.
   Where the role has no legitimate path the policy still exists and denies: `USING (false)` /
   `WITH CHECK (false)`. A uniform four makes "RLS is complete" a counting assertion rather than a
   reading exercise.
6. Explicit `GRANT` per table, by column where a column must never be read. No table relies on
   default privileges — §4 explains why that matters on Supabase.
7. A leading `(tenant_id, …)` index on every access path.
8. `created_at timestamptz NOT NULL DEFAULT now()`, and where rows are mutable an `updated_at`
   maintained by `app.tg_set_updated_at()`.
9. The migration's own pgTAP file lands in the same pull request.

`FORCE ROW LEVEL SECURITY` is deliberately **not** used. The API never connects as a table owner
(it is `api_user` → `authenticated`), the worker uses the service role which bypasses RLS in any
case, and forcing it would break the security-definer helpers that must read `memberships` and
insert audit rows. The protection that matters here comes from §9, not from `FORCE`.

## 4. Schemas, extensions and the privilege baseline

```sql
create schema if not exists app;
create schema if not exists audit;

create extension if not exists postgis  with schema extensions;  -- regions.geom, in P0
create extension if not exists pg_trgm  with schema extensions;
create extension if not exists pgtap    with schema extensions;  -- see tables doc §8
create extension if not exists pg_cron;                          -- invitation expiry, in P1
-- pgmq arrives in P2, with the first queue that uses it.

revoke all on schema app, audit from public;
grant usage on schema app to authenticated;        -- execute is granted per function
-- audit keeps no usage grant: audit.write is security definer, called from app functions.
```

**The Supabase privilege trap, and the baseline that closes it.** A Supabase project ships with
`ALTER DEFAULT PRIVILEGES … IN SCHEMA public GRANT ALL ON TABLES TO anon, authenticated,
service_role`. Left alone, **every new table is granted to `anon` the moment it is created**, and
RLS becomes the only thing between an anonymous request and the data. `multi-tenancy.md` §7
requires a test proving `anon` has no grants on any application table; this is how that test comes
to pass rather than fail:

```sql
alter default privileges in schema public revoke all on tables    from anon;
alter default privileges in schema public revoke all on sequences from anon;
alter default privileges in schema public revoke all on functions from anon, public;
revoke all on all tables    in schema public from anon;
revoke all on all sequences in schema public from anon;
revoke usage on schema public from anon;
```

Revoking `usage on schema public from anon` is safe here precisely because of decision **D10**: the
browser never queries Postgres, and Supabase JS is used for authentication only, which touches the
`auth` schema. For the same reason the **Data API should be switched off** — exposed schemas set to
none — in all three projects; see `p0-auth-and-contract.md` §2. That removes PostgREST as an attack
surface entirely instead of asking RLS to defend it.

## 5. Enums

```sql
create type app.tenant_status        as enum ('active','suspended');
create type app.member_role          as enum ('owner','admin','analyst','field_supervisor','viewer');
create type app.assignment_scope     as enum ('region','location');
create type app.actor_type           as enum ('user','service','system');
create type app.approved_edit_policy as enum ('reopen_review','allow_with_audit');
```

**`app.member_role` has five values, not six.** The six product roles are five membership roles plus
Platform Super Admin, which is a row in `platform_admins` and explicitly *not* a tenant membership
(`roles-and-permissions.md` §1, `multi-tenancy.md` §6). A sixth enum value would be one that can
never legally appear in `memberships.role`, and the first thing it would need is a CHECK constraint
forbidding it. See `p0-foundation-tables.md` §9.1.

**Never compare roles ordinally.** Postgres orders enum values by declaration, so
`role >= 'analyst'` compiles and means something — something that silently changes the day a role is
inserted. Authorization uses `app.has_role(tenant, roles[])` with an explicit array, always. The
declaration order above is for readability only.

## 6. Generic trigger functions

```sql
create or replace function app.tg_tenant_id_immutable() returns trigger
language plpgsql security invoker set search_path = '' as $fn$
begin
  if new.tenant_id is distinct from old.tenant_id then
    raise exception 'tenant_id is immutable (table %.%)', tg_table_schema, tg_table_name
      using errcode = '42501';
  end if;
  return new;
end $fn$;

create or replace function app.tg_set_updated_at() returns trigger
language plpgsql security invoker set search_path = '' as $fn$
begin new.updated_at := now(); return new; end $fn$;

create or replace function app.tg_append_only() returns trigger
language plpgsql security invoker set search_path = '' as $fn$
begin
  raise exception '%.% is append-only', tg_table_schema, tg_table_name using errcode = '42501';
end $fn$;

create or replace function app.tg_columns_immutable() returns trigger
language plpgsql security invoker set search_path = '' as $fn$
declare col text; old_v jsonb := to_jsonb(old); new_v jsonb := to_jsonb(new);
begin
  foreach col in array tg_argv loop
    if old_v -> col is distinct from new_v -> col then
      raise exception 'column %.% is immutable', tg_table_name, col using errcode = '42501';
    end if;
  end loop;
  return new;
end $fn$;
```

`app.tg_columns_immutable()` is the generic form used for `memberships.user_id`,
`invitations.email` and `invitations.token_hash`, so each of those rules is one trigger declaration
rather than one bespoke function.

## 7. Authorization helpers

Every helper: PL/pgSQL (§2), `stable`, `security definer`, `set search_path = ''` with
fully-qualified names, `revoke all … from public`, `grant execute … to authenticated`.
`security definer` is what stops a policy on `memberships` from recursing while it reads
`memberships` (`multi-tenancy.md` §4).

```sql
create or replace function app.current_uid() returns uuid
language plpgsql stable security definer set search_path = '' as $fn$
begin return auth.uid(); end $fn$;

-- membership exists, WHATEVER the tenant's status (tables doc §9.3 explains why this exists)
create or replace function app.has_membership(p_tenant uuid) returns boolean
language plpgsql stable security definer set search_path = '' as $fn$
begin
  if p_tenant is null then return false; end if;
  return exists (select 1 from public.memberships m
                  where m.tenant_id = p_tenant and m.user_id = auth.uid());
end $fn$;

-- membership exists AND the tenant is active — the helper every data policy uses
create or replace function app.is_member(p_tenant uuid) returns boolean
language plpgsql stable security definer set search_path = '' as $fn$
begin
  if p_tenant is null then return false; end if;
  return exists (select 1 from public.memberships m
                   join public.tenants t on t.id = m.tenant_id
                  where m.tenant_id = p_tenant
                    and m.user_id   = auth.uid()
                    and t.status    = 'active');
end $fn$;

create or replace function app.has_role(p_tenant uuid, p_roles app.member_role[])
returns boolean language plpgsql stable security definer set search_path = '' as $fn$
begin
  if p_tenant is null or p_roles is null then return false; end if;
  return exists (select 1 from public.memberships m
                   join public.tenants t on t.id = m.tenant_id
                  where m.tenant_id = p_tenant
                    and m.user_id   = auth.uid()
                    and t.status    = 'active'
                    and m.role      = any (p_roles));
end $fn$;

create or replace function app.is_platform_admin() returns boolean
language plpgsql stable security definer set search_path = '' as $fn$
begin
  return exists (select 1 from public.platform_admins p where p.user_id = auth.uid());
end $fn$;

-- a person's name is visible to people who share an active tenant with them (tables doc §2)
create or replace function app.shares_active_tenant(p_user uuid) returns boolean
language plpgsql stable security definer set search_path = '' as $fn$
begin
  return exists (select 1
                   from public.memberships mine
                   join public.memberships theirs on theirs.tenant_id = mine.tenant_id
                   join public.tenants t on t.id = mine.tenant_id
                  where mine.user_id = auth.uid() and theirs.user_id = p_user
                    and t.status = 'active');
end $fn$;

-- a region and everything beneath it, within one tenant, depth-capped
create or replace function app.region_descendants(p_tenant uuid, p_region uuid)
returns setof uuid language plpgsql stable security definer set search_path = '' as $fn$
begin
  return query
    with recursive r as (
      select id, 1 as depth from public.regions
        where tenant_id = p_tenant and id = p_region
      union all
      select c.id, r.depth + 1 from public.regions c
        join r on c.parent_region_id = r.id
       where c.tenant_id = p_tenant and r.depth < 8)
    select id from r;
end $fn$;

-- the caller's live (un-revoked) region scope in one tenant, expanded through the tree
create or replace function app.assigned_region_ids(p_tenant uuid)
returns setof uuid language plpgsql stable security definer set search_path = '' as $fn$
begin
  return query
    select distinct d.id
      from public.user_assignments a
      cross join lateral app.region_descendants(p_tenant, a.region_id) as d(id)
     where a.tenant_id = p_tenant and a.user_id = auth.uid()
       and a.revoked_at is null and a.region_id is not null;
end $fn$;

-- FINAL SIGNATURE, P0 BODY. Replaced (create or replace, same signature) in P2 once
-- public.locations exists and a store can be resolved to its region. Tables doc §9.5.
create or replace function app.in_assigned_scope(p_tenant uuid, p_location uuid)
returns boolean language plpgsql stable security definer set search_path = '' as $fn$
begin
  if p_tenant is null or p_location is null then return false; end if;
  return exists (select 1 from public.user_assignments a
                  where a.tenant_id = p_tenant and a.user_id = auth.uid()
                    and a.revoked_at is null and a.location_id = p_location);
end $fn$;
```

A note on what these helpers do **not** decide. `in_assigned_scope` answers only "does the caller
hold a live assignment covering this store". Admin and Owner are not scope-limited, so policies
combine the two —
`app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[])
or app.in_assigned_scope(tenant_id, location_id)` — rather than burying that rule inside the helper,
where it would be invisible at the point of use.

## 8. Audit

Two tables, because Principle I ("every tenant-owned table MUST have a non-null `tenant_id`") is
non-negotiable and some platform actions have no tenant — disabling a user, changing AI provider
configuration. One table with a nullable `tenant_id` would violate it. See
`p0-foundation-tables.md` §9.2.

```sql
create table public.audit_log (
  id          bigint generated always as identity primary key,
  tenant_id   uuid        not null references public.tenants(id) on delete cascade,
  actor_id    uuid        null references auth.users(id) on delete restrict,
  actor_type  app.actor_type not null default 'user',
  action      text        not null check (action ~ '^[a-z][a-z_]*\.[a-z][a-z_]*$'),
  entity_type text        not null,
  entity_id   uuid        null,
  metadata    jsonb       not null default '{}'::jsonb,
  ip          inet        null,
  created_at  timestamptz not null default now()
);
create index audit_log_tenant_created_idx on public.audit_log (tenant_id, created_at desc);
create index audit_log_tenant_entity_idx  on public.audit_log (tenant_id, entity_type, entity_id);

create table public.platform_audit_log (  -- no tenant: platform-wide actions only
  id          bigint generated always as identity primary key,
  actor_id    uuid null references auth.users(id) on delete restrict,
  actor_type  app.actor_type not null default 'user',
  action      text not null check (action ~ '^[a-z][a-z_]*\.[a-z][a-z_]*$'),
  entity_type text not null,
  entity_id   uuid null,
  metadata    jsonb not null default '{}'::jsonb,
  ip          inet null,
  created_at  timestamptz not null default now()
);
```

Append-only is enforced three ways: no `UPDATE`/`DELETE` grant to anyone, deny policies for those
commands, and `app.tg_append_only()` as a `BEFORE UPDATE OR DELETE` trigger, so that even the table
owner or the service role cannot rewrite history.

```sql
grant select on public.audit_log to authenticated;          -- insert is NOT granted
revoke insert, update, delete on public.audit_log from authenticated;
grant select on public.platform_audit_log to authenticated; -- RLS limits it to platform admins

create policy audit_log_select on public.audit_log for select to authenticated using (
  app.has_role(tenant_id, array['owner','admin']::app.member_role[]) or app.is_platform_admin());
create policy audit_log_insert on public.audit_log for insert to authenticated with check (false);
create policy audit_log_update on public.audit_log for update to authenticated using (false);
create policy audit_log_delete on public.audit_log for delete to authenticated using (false);
```

`audit.write()` is the only insert path (`database.md` §1). It is `security definer`, owned by the
table owner, and therefore not subject to the deny policy above:

```sql
create or replace function audit.write(
  p_tenant uuid, p_action text, p_entity_type text, p_entity_id uuid default null,
  p_metadata jsonb default '{}'::jsonb, p_actor_type app.actor_type default 'user',
  p_actor_id uuid default null, p_ip inet default null) returns bigint
language plpgsql security definer set search_path = '' as $fn$
declare v_id bigint;
begin
  insert into public.audit_log (tenant_id, actor_id, actor_type, action,
                                entity_type, entity_id, metadata, ip)
  values (p_tenant, coalesce(p_actor_id, auth.uid()), p_actor_type, p_action,
          p_entity_type, p_entity_id, p_metadata, p_ip)
  returning id into v_id;
  return v_id;
end $fn$;
-- audit.write_platform(...) is the same, minus p_tenant, writing platform_audit_log.
grant execute on function audit.write(uuid,text,text,uuid,jsonb,app.actor_type,uuid,inet)
  to authenticated;
```

Action strings are a closed set, declared once in `packages/py-core/domain/audit_actions.py`
(`tenant.suspended`, `membership.role_changed`, `invitation.created`, `assignment.revoked`, …), with
a pytest assertion that every string reaching `audit.write` is a member of it. The regex CHECK above
catches the shape; the registry catches the typo. `p_ip` is passed in by the API from the request
and never derived in the database.

## 9. `api_user` and connection privileges

```sql
-- supabase/scripts/create_api_user.sql — run once per project, password supplied at runtime
create role api_user with login noinherit password :'api_user_password';
grant authenticated to api_user;        -- the only role it may assume
alter role api_user set statement_timeout = '15s';
alter role api_user set idle_in_transaction_session_timeout = '30s';
alter role api_user set search_path = '';
```

`noinherit` is the point of the whole arrangement: `api_user` holds no privileges at all until a
request runs `set local role authenticated`. It is never granted `service_role`, `postgres` or
`anon`, and never `BYPASSRLS` (**D18**). pgTAP asserts all four of those negatives, because the
failure mode is silent — an over-granted role works perfectly until the day it matters.

Per request, inside one transaction (`backend.md` §2):

```sql
set local role authenticated;
select set_config('request.jwt.claims',
                  json_build_object('sub', $1, 'role', 'authenticated')::text, true);
```

The claims blob carries identity only: no tenant, no role, no membership (**D19**). Two consequences
of running through Supavisor in transaction mode belong in the scaffold rather than in a later
debugging session: asyncpg's prepared-statement cache must be disabled (`statement_cache_size=0`),
and every `set` must be `set local` or `set_config(..., true)` so it dies with the transaction
instead of leaking to the next borrower of a pooled connection.
