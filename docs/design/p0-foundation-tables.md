# P0 Design — Foundation Tables, Policies and Tests

**Version:** 1.0 · **Date:** 2026-12-02 · **Covers:** WP P0.3
**Status:** design only. P0 does not begin until action **A6** is given.
**Reads with:** `p0-core-schema.md` (house rules §3, privilege baseline §4, enums §5, triggers §6,
helpers §7, audit §8, `api_user` §9) · `../architecture/database.md` §1 ·
`../architecture/roles-and-permissions.md` §2, §3 · `../architecture/invitations.md`

Every table below follows the nine house rules in `p0-core-schema.md` §3 without restating them:
`tenant_id` not null, composite unique key, immutability trigger, RLS with exactly four named
policies, explicit grants, leading tenant index, timestamps, pgTAP in the same pull request.

## 1. `tenants`

```sql
create table public.tenants (
  id                      uuid primary key default gen_random_uuid(),
  name                    text not null check (length(btrim(name)) between 1 and 200),
  slug                    text not null check (slug ~ '^[a-z0-9][a-z0-9-]{1,62}$'),
  country                 text not null check (country ~ '^[A-Z]{2}$'),
  default_locale          text not null default 'en' check (default_locale in ('en','ar')),
  base_currency           text not null check (base_currency ~ '^[A-Z]{3}$'),
  status                  app.tenant_status not null default 'active',
  auto_approve_enabled    boolean not null default false,
  ai_confidence_threshold numeric(3,2) not null default 0.90
                            check (ai_confidence_threshold between 0 and 1),
  approved_edit_policy    app.approved_edit_policy not null default 'reopen_review',
  ai_external_allowed     boolean not null default true,
  created_by              uuid null references auth.users(id) on delete set null,
  created_at              timestamptz not null default now(),
  updated_at              timestamptz not null default now(),
  constraint tenants_slug_unique unique (slug)
);
```

Policies: `select` — `app.has_membership(id) or app.is_platform_admin()`. **`has_membership`, not
`is_member`**, so a member of a suspended tenant can still read `status` and be shown the clear
message FB-001 requires. `update` — `app.has_role(id, array['owner','admin'])`, with
`app.tg_columns_immutable('status','slug','created_by')` so the lifecycle columns move only through
the platform path. `insert` and `delete` — `false`; tenants are created and deleted by `/platform/*`
through the service role, audited on every call.

`auto_approve_enabled` defaults to `false` and `approved_edit_policy` to `reopen_review`
(`data-lifecycle.md` §4, §5): the safe behaviour is the default, not a configuration choice somebody
has to remember to make.

## 2. `profiles`

```sql
create table public.profiles (
  user_id        uuid primary key references auth.users(id) on delete cascade,
  full_name      text not null check (length(btrim(full_name)) between 1 and 200),
  locale         text not null default 'en' check (locale in ('en','ar')),
  last_tenant_id uuid null references public.tenants(id) on delete set null,
  created_at     timestamptz not null default now(),
  updated_at     timestamptz not null default now()
);
```

Not tenant-owned: a profile belongs to a person, who may belong to several tenants (**D6**).

Policies: `select` — `user_id = app.current_uid() or app.shares_active_tenant(user_id) or
app.is_platform_admin()`, because the members screen shows colleagues' names. `update` — own row
only. `insert` and `delete` — `false`: rows are created by the trigger below and removed by the
cascade.

```sql
create or replace function app.tg_create_profile() returns trigger
language plpgsql security definer set search_path = '' as $fn$
begin
  insert into public.profiles (user_id, full_name, locale)
  values (new.id,
          coalesce(nullif(btrim(new.raw_user_meta_data ->> 'full_name'), ''),
                   split_part(new.email, '@', 1)),
          coalesce(nullif(new.raw_user_meta_data ->> 'locale', ''), 'en'))
  on conflict (user_id) do nothing;
  return new;
end $fn$;
create trigger create_profile after insert on auth.users
  for each row execute function app.tg_create_profile();
```

`last_tenant_id` carries a foreign key so it cannot dangle, plus a `comment on column` stating that
it is a UI default and never an authorization input (`multi-tenancy.md` §1). `active_tenant()` in
the API never reads it.

## 3. `memberships`

```sql
create table public.memberships (
  id         uuid primary key default gen_random_uuid(),
  tenant_id  uuid not null references public.tenants(id) on delete cascade,
  user_id    uuid not null references auth.users(id)    on delete cascade,
  role       app.member_role not null,
  created_by uuid null references auth.users(id) on delete set null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint memberships_tenant_id_key   unique (tenant_id, id),
  constraint memberships_tenant_user_key unique (tenant_id, user_id)
);
create index memberships_user_idx on public.memberships (user_id, tenant_id);
```

`memberships_tenant_user_key` is both the "one role per tenant" rule and the foreign-key target for
`user_assignments (tenant_id, user_id)`. `memberships_user_idx` serves `GET /me`, which lists a
person's tenants; the "primary-key hit per request" of `multi-tenancy.md` §3 is this index.

Policies: `select` — `user_id = app.current_uid() or app.has_role(tenant_id,
array['owner','admin','analyst']) or app.is_platform_admin()`, matching the permission matrix
(Analyst reads members, Viewer does not, everyone reads their own row). `insert` — **`false`**; see
§9.4. `update` and `delete` — owner or admin, through the guard below.

```sql
create or replace function app.tg_membership_change_guard() returns trigger
language plpgsql security definer set search_path = '' as $fn$
declare v_owners int;
begin
  -- an admin may not create, re-role or remove an owner; only an owner may
  if (old.role = 'owner' or coalesce(new.role, old.role) = 'owner')
     and auth.uid() is not null
     and not app.has_role(old.tenant_id, array['owner']::app.member_role[]) then
    raise exception 'only an owner may change an owner' using errcode = '42501';
  end if;
  -- the last owner can be neither removed nor downgraded
  if old.role = 'owner' and (tg_op = 'DELETE' or new.role <> 'owner') then
    select count(*) into v_owners from public.memberships
      where tenant_id = old.tenant_id and role = 'owner' for update;
    if v_owners <= 1 then
      raise exception 'a tenant must keep at least one owner' using errcode = 'P0001';
    end if;
  end if;
  return case tg_op when 'DELETE' then old else new end;
end $fn$;
```

The `for update` is what makes last-owner protection hold under concurrency: two simultaneous
downgrades serialise on the owner rows instead of both reading "two owners" and both succeeding. The
API maps `P0001` to problem type `last_owner_protected`.

**D51 (proposed):** **Six** integrity triggers beyond the design of record are recorded as decision
**D51**: on this table `app.tg_membership_change_guard`, `app.tg_withdraw_assignments_on_role_change`
and `app.tg_membership_no_platform_admin`; `app.tg_platform_admin_no_membership` on
`platform_admins` (§4); `app.tg_region_no_cycle` on `regions` (§6); and
`app.tg_assignment_role_guard` on `user_assignments` (§7). `app.tg_columns_immutable` is generic and
already carried by `p0-core-schema.md`, so it is not part of D51.

## 4. `platform_admins`

```sql
create table public.platform_admins (
  user_id    uuid primary key references auth.users(id) on delete cascade,
  created_by uuid null references auth.users(id) on delete set null,
  created_at timestamptz not null default now()
);
```

Policies: `select` — `app.is_platform_admin()`, which is self-referential and safe only because the
helper is `security definer`. `insert`, `update`, `delete` — `false`. Rows are added by the service
role, and the **first** row is environment-specific, so it comes from
`supabase/scripts/bootstrap_platform_admin.sql`, run once per project with the user id of the
product owner's account and recorded in the runbook. It is a Gate 0 item
(`p0-monorepo-and-ci.md` §11).

## 5. `invitations`

```sql
create table public.invitations (
  id                  uuid primary key default gen_random_uuid(),
  tenant_id           uuid not null references public.tenants(id) on delete cascade,
  email               text not null check (email = lower(btrim(email))
                         and email ~ '^[^@\s]+@[^@\s]+\.[^@\s]+$'),
  role                app.member_role not null,
  token_hash          bytea not null,
  pending_assignments jsonb not null default '[]'::jsonb
                        check (jsonb_typeof(pending_assignments) = 'array'),
  invited_by          uuid null references auth.users(id) on delete set null,
  expires_at          timestamptz not null,
  accepted_at         timestamptz null,
  revoked_at          timestamptz null,
  superseded_by       uuid null,
  created_at          timestamptz not null default now(),
  updated_at          timestamptz not null default now(),
  constraint invitations_tenant_id_key  unique (tenant_id, id),
  constraint invitations_token_hash_key unique (token_hash),
  constraint invitations_superseded_fk  foreign key (tenant_id, superseded_by)
                                        references public.invitations (tenant_id, id),
  constraint invitations_window         check (expires_at > created_at
                                          and expires_at <= created_at + interval '7 days'),
  constraint invitations_hash_length    check (octet_length(token_hash) = 32)
);
create unique index invitations_one_live_per_email on public.invitations (tenant_id, email)
  where accepted_at is null and revoked_at is null and superseded_by is null;
```

Three constraints doing real work. The partial unique index **is** `invitations.md` §2's "reject
when a live pending invitation already exists", enforced in the database instead of in a service
that can race itself. `invitations_window` makes the 7-day limit (constitution §VI) structural.
`invitations_hash_length = 32` rejects anything that is not a SHA-256 digest, which is the cheapest
available guard against a raw token being written into that column by mistake.

**The raw token must never be readable.** RLS cannot hide a column, so column privileges do:

```sql
grant select (id, tenant_id, email, role, pending_assignments, invited_by, expires_at,
              accepted_at, revoked_at, superseded_by, created_at, updated_at)
  on public.invitations to authenticated;          -- token_hash is absent, deliberately
grant insert, update on public.invitations to authenticated;
```

Policies: `select`, `insert`, `update` — `app.has_role(tenant_id, array['owner','admin']) or
app.is_platform_admin()`. `delete` — `false`: `DELETE /invitations/{id}` is a revocation, which is an
`UPDATE` setting `revoked_at`, so the trail survives. Triggers:
`app.tg_columns_immutable('tenant_id','email','token_hash','role')`, so a resend issues a new row
rather than mutating an existing one.

Acceptance is a security-definer function, because the accepting user is not yet a member and can
satisfy no policy on `memberships` (§9.4):

```sql
create or replace function app.accept_invitation(p_token_hash bytea)
returns uuid language plpgsql security definer set search_path = '' as $fn$
declare v_inv public.invitations; v_uid uuid := auth.uid(); v_email text; a jsonb;
begin
  if v_uid is null then raise exception 'authentication required' using errcode = '28000'; end if;
  select * into v_inv from public.invitations
    where token_hash = p_token_hash for update;        -- row lock: a double submit serialises
  select lower(u.email) into v_email from auth.users u where u.id = v_uid;
  if v_inv.id is null or v_inv.accepted_at is not null or v_inv.revoked_at is not null
     or v_inv.superseded_by is not null or v_inv.expires_at <= now()
     or v_inv.email <> v_email then
    raise exception 'invitation is not usable' using errcode = 'P0002';   -- one generic error
  end if;
  insert into public.memberships (tenant_id, user_id, role, created_by)
    values (v_inv.tenant_id, v_uid, v_inv.role, v_inv.invited_by);
  for a in select * from jsonb_array_elements(v_inv.pending_assignments) loop
    insert into public.user_assignments (tenant_id, user_id, scope_type, region_id,
                                         can_submit, assigned_by)
      values (v_inv.tenant_id, v_uid, (a ->> 'scope_type')::app.assignment_scope,
              (a ->> 'region_id')::uuid, coalesce((a ->> 'can_submit')::boolean, true),
              v_inv.invited_by);
  end loop;
  update public.invitations set accepted_at = now() where id = v_inv.id;
  perform audit.write(v_inv.tenant_id, 'invitation.accepted', 'invitation', v_inv.id,
                      jsonb_build_object('role', v_inv.role));
  return v_inv.tenant_id;
end $fn$;
```

Every failure raises the **same** `P0002`, which the API renders as one problem type with one
message, so the endpoint cannot be used to learn which tokens exist (`security.md` T11). The
`email <> v_email` comparison is the rule that a signed-in user holding somebody else's token cannot
accept it. Creating the auth user when none exists stays in the API, as the single service-role
operation decision **D21** allows; this function never touches `auth.users`.

## 6. `regions`

```sql
create table public.regions (
  id               uuid not null default gen_random_uuid(),
  tenant_id        uuid not null references public.tenants(id) on delete cascade,
  name_en          text not null check (length(btrim(name_en)) between 1 and 160),
  name_ar          text not null check (length(btrim(name_ar)) between 1 and 160),
  parent_region_id uuid null,
  country          text not null check (country ~ '^[A-Z]{2}$'),
  geom             extensions.geometry(MultiPolygon, 4326) null,
  created_by       uuid null references auth.users(id) on delete set null,
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now(),
  primary key (id),
  constraint regions_tenant_id_key unique (tenant_id, id),
  constraint regions_parent_fk foreign key (tenant_id, parent_region_id)
    references public.regions (tenant_id, id) on delete restrict,
  constraint regions_name_en_unique unique (tenant_id, name_en)
);
create index regions_tenant_parent_idx on public.regions (tenant_id, parent_region_id);
create index regions_geom_gist on public.regions using gist (geom);
```

The self-reference is composite, so a region cannot be parented into another tenant. A cycle would
still be possible, and `app.region_descendants` would loop, so a trigger walks the ancestor chain on
insert and update and rejects both a cycle and a depth over 8 — the same cap the recursive query
uses, applied in the one place that can create a deeper tree.

Policies: `select` — `app.is_member(tenant_id) or app.is_platform_admin()`; `insert`, `update`,
`delete` — `app.has_role(tenant_id, array['owner','admin'])`, per the matrix (Analyst reads, Admin
writes). `on delete restrict` on the parent reference means a region with children, or with
assignments, is refused rather than silently orphaning somebody's scope.

## 7. `user_assignments`

```sql
create table public.user_assignments (
  id          uuid primary key default gen_random_uuid(),
  tenant_id   uuid not null references public.tenants(id) on delete cascade,
  user_id     uuid not null,
  scope_type  app.assignment_scope not null,
  region_id   uuid null,
  location_id uuid null,
  can_submit  boolean not null default true,
  assigned_by uuid null references auth.users(id) on delete set null,
  created_at  timestamptz not null default now(),
  revoked_at  timestamptz null,
  constraint user_assignments_tenant_id_key unique (tenant_id, id),
  constraint user_assignments_member_fk foreign key (tenant_id, user_id)
    references public.memberships (tenant_id, user_id) on delete cascade,
  constraint user_assignments_region_fk foreign key (tenant_id, region_id)
    references public.regions (tenant_id, id) on delete restrict,
  constraint user_assignments_one_target check (num_nonnulls(region_id, location_id) = 1),
  constraint user_assignments_scope_matches check (
    (scope_type = 'region'   and region_id   is not null) or
    (scope_type = 'location' and location_id is not null)),
  -- P0 ONLY. Dropped by the P2 migration that adds the composite FK to locations. See §9.5.
  constraint user_assignments_location_deferred check (location_id is null)
);
create unique index user_assignments_live_unique on public.user_assignments
  (tenant_id, user_id, coalesce(region_id, location_id)) where revoked_at is null;
create index user_assignments_user_idx on public.user_assignments (tenant_id, user_id)
  where revoked_at is null;
```

`user_assignments_location_deferred` is the honest way to handle the ordering problem: `locations` is
a P2 table, so a composite foreign key for `location_id` cannot exist yet, and a column with no
foreign key is exactly how a dangling cross-tenant reference gets created. The CHECK makes
store-level assignment impossible until P2 adds the key and drops the CHECK in the same migration.
What that costs the plan is in §9.5.

Revocation is a column, not a delete, so scope history survives; `revoked_at is null` appears in the
index, the partial unique index and every helper that resolves scope.

Policies: `select` — `user_id = app.current_uid() or app.has_role(tenant_id,
array['owner','admin','analyst']) or app.is_platform_admin()`, so a supervisor can see their own
scope. `insert`, `update`, `delete` — `app.has_role(tenant_id, array['owner','admin'])`, which is the
matrix's Admin cell for assignments.

## 8. pgTAP suite

Files in `supabase/tests/`, run by `supabase test db` in the `db` job. `000_setup.sql` creates a
`tests` schema with four helpers — `tests.create_user(email)`, `tests.create_tenant(slug, status)`,
`tests.join(tenant, user, role)` and `tests.authenticate_as(email)` (which sets
`request.jwt.claims` and `role authenticated`) — hand-written rather than pulled from dbdev, to keep
the harness free of a third-party database dependency.

| File | Asserts |
|---|---|
| `010_grants` | `anon` has zero privileges on every table in `public` and no `usage` on the schema; `authenticated` has no `insert`/`update`/`delete` on either audit table; **`authenticated` has no `select` on `invitations.token_hash`** |
| `015_connection_role` | `api_user` exists with `noinherit`, is a member of `authenticated` and nothing else, and has no `rolbypassrls`; no application role has `rolsuper` |
| `020_rls_coverage` | generated over `pg_class`: every table in `public` has RLS enabled and **exactly four** policies, named by the house convention, each `to authenticated` |
| `030_isolation` | table-driven over all eight tables × five roles: a member of tenant A cannot select, insert, update or delete a tenant-B row |
| `035_non_member` | a user with no membership sees nothing anywhere; `anon` sees nothing anywhere |
| `040_suspended_tenant` | a member of a suspended tenant reads no business data, **but can still read `tenants.status`** for that tenant |
| `050_tenant_immutability` | `update … set tenant_id = <other>` fails on every tenant-owned table |
| `060_composite_fk` | a region parented into another tenant fails; an assignment pointing at another tenant's region fails; an invitation superseded by another tenant's invitation fails |
| `070_helpers` | `is_member` vs `has_membership` on active and suspended tenants; `has_role` for each of the five roles; `region_descendants` depth cap and tenant confinement; the cycle trigger; `in_assigned_scope` true only for live assignments |
| `080_last_owner` | the last owner can be neither deleted nor downgraded; an admin cannot re-role or remove an owner; with two owners both operations succeed |
| `090_audit_append_only` | `update` and `delete` on `audit_log` fail for owner, admin and the table owner; `audit.write` inserts; the action regex rejects a malformed action |
| `100_invitations` | the one-live-per-email partial index; the 7-day window; the 32-byte hash check; `accept_invitation` rejects expired, revoked, superseded, accepted, unknown and wrong-email tokens **with an identical error**; two concurrent accepts create exactly one membership |
| `110_profiles` | a colleague in a shared active tenant can read `full_name`; a stranger cannot; the `auth.users` trigger creates exactly one profile |

`010_grants` and `020_rls_coverage` are written as catalogue queries rather than per-table
assertions, so a table added in P2 without policies, or with an `anon` grant, fails the suite the day
it is written — without anyone having to remember to extend the test.

**On shipping `pgtap` to production.** The extension is created by migration 1, so it exists in all
three environments. It adds no grants to `anon` or `authenticated` and exposes no data, and the
alternative — creating it outside the migration chain — means production's schema is no longer the
one CI proved. If the product owner prefers it absent from production, the one supportable variation
is a final production-only migration that drops it, recorded as a decision.

## 9. Deviations and findings

Each of these needs a one-line correction in the named document, or an entry in
`../open-items.md`. None reverses a decision; several make one implementable.

1. **`memberships.role` is a five-value enum, not six.** `database.md` §1 says "6-value enum", but
   Platform Super Admin is not a membership (`roles-and-permissions.md` §1). Correct `database.md`
   to "5-value enum; Platform Super Admin is a `platform_admins` row".
2. **`audit_log` is split in two.** Principle I forbids a nullable `tenant_id` on a tenant-owned
   table, and platform actions such as disabling a user or changing AI configuration have no tenant.
   `database.md` §1 and `security.md` §6 should name `audit_log` **and** `platform_audit_log`.
3. **A third membership helper is needed: `app.has_membership(tenant)`.** `multi-tenancy.md` §4
   lists `app.is_member`, which folds in `tenants.status = 'active'`. With only that helper a
   suspended tenant's member cannot read `tenants.status`, so the API cannot distinguish 403 (not a
   member) from 423 (suspended) — and FB-001 requires a clear suspension message. Add it to the
   helper list, with the rule that *data* policies use `is_member` and only the tenant and
   membership rows use `has_membership`.
4. **Membership creation on acceptance cannot run under the caller's RLS.** `invitations.md` §3 says
   "membership creation itself runs as the caller through normal RLS", but the accepting user is not
   yet a member and satisfies no insert policy. The resolution keeps the service role out: a
   security-definer `app.accept_invitation(token_hash)` invoked by the caller (§5), with
   `memberships` `insert` denied to `authenticated` outright. Amend `invitations.md` §3 to say so.
5. **Store-level assignments cannot ship in P1.** `user_assignments.location_id` needs a composite
   foreign key to `locations`, which is created in P2.1 (27 Dec onward), while assignment
   administration is P1.3 and P1.6 (13–24 Dec). P1 therefore delivers **region** assignments only,
   and `app.in_assigned_scope` resolves direct store assignments only until its P2 replacement. This
   needs to be visible in the P1 work packages and in the Gate 1 checklist. It is a sequencing
   consequence of hybrid delivery, not a scope cut.
6. **`anon` is granted new tables by default on Supabase.** The privilege baseline
   (`p0-core-schema.md` §4) must be in migration 1 and the `010_grants` assertion must exist from day
   one, or `multi-tenancy.md` §7's "`anon` has no grants" test passes only by accident. Worth a line
   in `security.md` §1 as the control behind threat T1.
7. **Two environment-specific bootstrap steps are missing from the P0 work packages:** creating
   `api_user` (`p0-core-schema.md` §9) and the first `platform_admins` row (§4). Both need a password
   or a real user id, so neither can be a migration. Add them to P0 and to the Gate 0 checklist.
8. **`GET /fx-rates` is listed under "Identity, tenancy, members" in `api-contracts.md`** and marked
   `S`, but `fx_rates` is a P2 table, so it cannot be frozen at Gate 0. Keep it `draft` until P2.3
   and move its row to the market-data block.

## 10. Disposition of the findings in §9

Closed by the consistency pass of 2 December (plan v2.3.1, open-items v1.2). Each row names the
document that now carries the correction, so a reviewer can check it rather than trust this table.

| # | Finding | Status | Where it now lives |
|---|---|---|---|
| 9.1 | Five-value role enum, not six | **Closed** | `../architecture/database.md` §1 · `../architecture/roles-and-permissions.md` §1 · registry **D36** |
| 9.2 | `audit_log` split into two tables | **Closed** | `../architecture/database.md` §1 · `../architecture/security.md` §6 · registry **D37** |
| 9.3 | `app.has_membership(tenant)` is needed | **Closed** | `../architecture/multi-tenancy.md` §4, with the "data policies use `is_member`" rule · registry **D38** |
| 9.4 | Membership creation on acceptance cannot run under the caller's RLS | **Closed** | `../architecture/invitations.md` §2 and §3, with the two-call split spelled out · registry **D39** |
| 9.5 | Store-level assignments cannot ship in P1 | **Closed — documents and decision both** | `../architecture/roles-and-permissions.md` §3 · `../implementation-plan.md` P1.3 · `../roadmap.md` Gate 1 · registry **D40 / C10**, **approved 2026-12-02 (A19)** |
| 9.6 | `anon` is granted new tables by default on Supabase | **Closed** | `../architecture/database.md` §10 · `../architecture/security.md` §1 (T1, T1b) · `../architecture/multi-tenancy.md` §7 |
| 9.7 | Two environment-specific bootstrap steps missing from P0 | **Closed** | `../implementation-plan.md` work packages **P0.9** and **P0.10** · `../roadmap.md` §3 Gate 0 exit |
| 9.8 | `GET /fx-rates` wrongly marked `S` in the identity block | **Closed** | `../architecture/api-contracts.md` §1.1 and the market-data block — now `D` until P2.3 |

**On shipping `pgtap` to production** (§8): recorded as **D43**, **Accepted — approved by the
product owner on 2026-12-02 under action A18**, in the plain form: installed by migration in every
environment, production included, with **no production-only drop migration**. `../architecture/database.md` now names the extension list and points here for the
reasoning and the one supportable variation.
