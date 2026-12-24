-- pgTAP test harness for the foundation feature (spec 001, task T003).
--
-- Hand-written rather than pulled from dbdev, to keep the harness free of a
-- third-party database dependency. See `p0-foundation-tables.md` §8.
--
-- ---------------------------------------------------------------------------
-- The one thing that matters most in this file
-- ---------------------------------------------------------------------------
-- `tests.authenticate_as` MUST leave the session running as the `authenticated`
-- role, not as the table owner. Row-level security is not applied to a table's
-- owner, so a suite that forgets the role switch passes every isolation
-- assertion without ever engaging a single policy — a green suite certifying
-- nothing. The role switch is therefore the last statement of that function,
-- and `030_isolation.sql` asserts `current_user = 'authenticated'` before it
-- tests anything else.
--
-- The three fixture builders are `security definer` and owned by the migration
-- role on purpose: they insert into `tenants` and `memberships`, whose `insert`
-- policies are `false` by design (FR-050, D39). A fixture must be able to
-- create what the product refuses to, and the table owner is not subject to
-- RLS, so `security definer` is what makes seeding possible at all. They are
-- the only functions in this schema allowed to bypass a policy.

-- `supabase test db` runs pg_prove over every file in this directory, this one
-- included, and a file that emits no TAP plan is a parse error that fails the
-- whole run (and pgTAP rejects an empty plan with "No tests run!"). This is a
-- setup file, not a test, so it declares a one-assertion plan and ends with a
-- smoke check that its fixtures installed — enough to make it a valid TAP file
-- that reports `ok`. The DDL is not wrapped in a transaction: it auto-commits so
-- the functions persist into the separate session each later test file opens;
-- plan(1)/finish() only track assertion counts and do not change that.
select plan(1);

create schema if not exists tests;

-- ---------------------------------------------------------------------------
-- tests.create_user(email) -> auth.users.id
-- ---------------------------------------------------------------------------
-- Creates the identity, not the profile: `app.tg_create_profile` fills
-- `public.profiles` from the `auth.users` insert, which is the path the product
-- itself uses, so the fixture exercises the trigger instead of working around
-- it. The explicit profile upsert below is a fallback for the window in which
-- migration 7 has not been applied yet; once it has, it is a no-op.
-- Idempotent: calling it twice for one address returns the same id.
create or replace function tests.create_user(p_email text) returns uuid
language plpgsql
security definer
set search_path = ''
as $fn$
declare
  v_id   uuid;
  v_name text := split_part(p_email, '@', 1);
begin
  select id into v_id from auth.users where email = p_email;
  if v_id is not null then
    return v_id;
  end if;

  v_id := gen_random_uuid();

  insert into auth.users (
    id, instance_id, aud, role, email, encrypted_password,
    email_confirmed_at, created_at, updated_at,
    raw_app_meta_data, raw_user_meta_data
  ) values (
    v_id,
    '00000000-0000-0000-0000-000000000000',
    'authenticated',
    'authenticated',
    p_email,
    -- Not a usable credential: tests never sign in through Auth, they set
    -- claims directly. A bcrypt-shaped string keeps GoTrue's column happy.
    '$2a$10$0000000000000000000000000000000000000000000000000000',
    now(), now(), now(),
    '{"provider":"email","providers":["email"]}'::jsonb,
    jsonb_build_object('full_name', v_name)
  );

  insert into public.profiles (user_id, full_name, locale)
  values (v_id, v_name, 'en')
  on conflict (user_id) do nothing;

  return v_id;
end
$fn$;

-- ---------------------------------------------------------------------------
-- tests.create_tenant(slug, status) -> tenants.id
-- ---------------------------------------------------------------------------
create or replace function tests.create_tenant(
  p_slug   text,
  p_status app.tenant_status default 'active'
) returns uuid
language plpgsql
security definer
set search_path = ''
as $fn$
declare v_id uuid;
begin
  insert into public.tenants (name, slug, country, base_currency, default_locale, status)
  values (p_slug, p_slug, 'SA', 'SAR', 'en', p_status)
  returning id into v_id;
  return v_id;
end
$fn$;

-- ---------------------------------------------------------------------------
-- tests.join(tenant, user, role) -> memberships.id
-- ---------------------------------------------------------------------------
-- `app.tg_membership_change_guard` refuses the creation of an owner by anyone
-- who is not already one — but its condition is guarded by
-- `auth.uid() is not null`, so a fixture running with no claims set may seed
-- the first owner. Seed owners BEFORE calling `tests.authenticate_as`.
create or replace function tests.join(
  p_tenant uuid,
  p_user   uuid,
  p_role   app.member_role default 'viewer'
) returns uuid
language plpgsql
security definer
set search_path = ''
as $fn$
declare v_id uuid;
begin
  insert into public.memberships (tenant_id, user_id, role, created_by)
  values (p_tenant, p_user, p_role, p_user)
  returning id into v_id;
  return v_id;
end
$fn$;

-- ---------------------------------------------------------------------------
-- tests.authenticate_as(email) -> void
-- ---------------------------------------------------------------------------
-- Makes the session act as that person for the remainder of the transaction:
-- the JWT claims the helpers read, then the role switch that engages RLS.
--
-- `security invoker`, deliberately. A `security definer` function restores the
-- role it was entered with when it returns, which would silently undo the one
-- thing this function exists to do.
--
-- `reset role` first, so a test can hand over from one person to the next: the
-- `authenticated` role cannot read `auth.users` and cannot `set role`, so
-- without it a second call would fail. It returns the session to the role
-- pgTAP was started with, which is the migration role.
--
-- `sub` carries the user's UUID, never their email: `app.current_uid()` reads
-- it as a uuid, and an email there fails the cast at the first policy check.
create or replace function tests.authenticate_as(p_email text) returns void
language plpgsql
security invoker
set search_path = ''
as $fn$
declare v_id uuid;
begin
  execute 'reset role';

  select id into v_id from auth.users where email = p_email;
  if v_id is null then
    raise exception
      'tests.authenticate_as(%): no auth.users row. Call tests.create_user first.', p_email
      using errcode = 'P0003';
  end if;

  perform set_config(
    'request.jwt.claims',
    json_build_object(
      'sub',   v_id::text,
      'email', p_email,
      'role',  'authenticated',
      'aal',   'aal1'
    )::text,
    true   -- transaction-local: pgTAP wraps each file in one transaction
  );

  -- Equivalent to `set local role authenticated`, and the reason any of the
  -- isolation assertions mean anything.
  perform set_config('role', 'authenticated', true);
end
$fn$;

-- ---------------------------------------------------------------------------
-- tests.act_as_operator() -> void
-- ---------------------------------------------------------------------------
-- The complement of `authenticate_as`: hands the session back to the migration
-- role AND clears the claims, so `auth.uid()` is null again.
--
-- Clearing the claims is the point, and `reset role` alone does not do it. The
-- guards that distinguish an end user from a system context key on
-- `auth.uid()`, not on the current role, so a test that only reset the role
-- would still be carrying the last person's identity and would exercise the
-- end-user branch while appearing to test the operator one.
create or replace function tests.act_as_operator() returns void
language plpgsql
security invoker
set search_path = ''
as $fn$
begin
  execute 'reset role';
  perform set_config('request.jwt.claims', '{}', true);
  perform set_config('request.jwt.claim.sub', '', true);
end
$fn$;

-- ---------------------------------------------------------------------------
-- tests.assume_authenticated_without_identity() -> void
-- ---------------------------------------------------------------------------
-- The client role with NO identity: the role switch that engages RLS, and no
-- claims at all, so auth.uid() is null.
--
-- This is the state apps/api opens for every request without a verifiable
-- token (main.py: `request_connection(user_id=user.user_id if user else
-- None)`), and the state the caller guards of 0037, 0027 and 0009 used to
-- read as "the trusted worker". Migration 40 keys those guards on the ROLE, so
-- this session is a client with no membership and is refused.
--
-- `reset role` first, so a test can hand over from a person to this state.
--
-- `security invoker`, deliberately: a `security definer` function restores the
-- role it was entered with when it returns, which would silently undo the one
-- thing this function exists to do.
create or replace function tests.assume_authenticated_without_identity() returns void
language plpgsql
security invoker
set search_path = ''
as $fn$
begin
  execute 'reset role';

  -- The claims are CLEARED, not replaced: an empty `request.jwt.claims` has no
  -- `sub` for auth.uid() to read, and the same for the legacy
  -- `request.jwt.claim.sub`.
  perform set_config('request.jwt.claims', '', true);
  perform set_config('request.jwt.claim.sub', '', true);

  -- The role switch that engages RLS, with no identity behind it.
  perform set_config('role', 'authenticated', true);
end
$fn$;

-- ---------------------------------------------------------------------------
-- Catalogue-driven sweeps (spec 001 T037, T038, T039)
-- ---------------------------------------------------------------------------
-- Every table in `public` carrying `tenant_id`, read from the catalogue rather
-- than listed, so a table added later joins every sweep on the day it lands.
create or replace function tests.tenant_tables() returns setof text
language sql stable security invoker set search_path = '' as $fn$
  select c.relname::text
    from pg_catalog.pg_class c
    join pg_catalog.pg_namespace n on n.oid = c.relnamespace
   where n.nspname = 'public' and c.relkind = 'r'
     and exists (select 1 from pg_catalog.pg_attribute a
                  where a.attrelid = c.oid and a.attname = 'tenant_id'
                    and not a.attisdropped)
   order by 1
$fn$;

-- One real row in EVERY tenant-owned table for `p_tenant`, so a negative
-- result in a sweep is a row that exists and is withheld, never a row that
-- was never there (the fault that once made 030 prove nothing). The sweeps
-- assert coverage first: a new table this builder does not populate fails
-- them rather than passing vacuously. Runs as the migration role, before any
-- role switch, so RLS does not apply to the inserts themselves.
create or replace function tests.populate_tenant(p_tenant uuid) returns void
language plpgsql security definer set search_path = '' as $fn$
declare
  v_tag  text := replace(p_tenant::text, '-', '');
  v_sup  uuid;
  v_reg  uuid;
  v_co   uuid;
  v_prod uuid;
  v_snap uuid;
begin
  v_sup := tests.create_user('fs-' || v_tag || '@populate.example');
  insert into public.memberships (tenant_id, user_id, role, created_by)
    values (p_tenant, v_sup, 'field_supervisor', v_sup);

  insert into public.regions (tenant_id, name_en, name_ar, country)
    values (p_tenant, 'Populated', 'معبأة', 'SA') returning id into v_reg;
  insert into public.user_assignments (tenant_id, user_id, scope_type, region_id)
    values (p_tenant, v_sup, 'region', v_reg);
  insert into public.invitations (tenant_id, email, role, token_hash, expires_at)
    values (p_tenant, 'inv-' || v_tag || '@populate.example', 'viewer',
            sha256(('populate-' || v_tag)::bytea), now() + interval '1 day');
  insert into public.audit_log (tenant_id, actor_type, action, entity_type)
    values (p_tenant, 'system', 'tenant.suspended', 'tenant');

  insert into public.companies (tenant_id, kind, name, country, method)
    values (p_tenant, 'competitor', 'Populated Co', 'SA', 'manual') returning id into v_co;
  -- A category, so product_categories (0059) also holds a real row for the
  -- tenant: the trigger creates it from this text. Without it the coverage
  -- assertion in 030_isolation fails for a table the sweep does know.
  insert into public.products (tenant_id, company_id, sku, name, category, method)
    values (p_tenant, v_co, 'POP-1', 'Populated', 'Populated category', 'manual')
    returning id into v_prod;
  insert into public.features (tenant_id, product_id, name, method)
    values (p_tenant, v_prod, 'Populated feature', 'manual');
  insert into public.prices (tenant_id, product_id, amount, currency, effective_from, method)
    values (p_tenant, v_prod, 1, 'SAR', current_date, 'manual');
  insert into public.fx_rates (tenant_id, currency, rate_to_base, valid_from, method)
    values (p_tenant, 'USD', 3.75, current_date, 'manual');
  insert into public.headcount (tenant_id, company_id, count, as_of, method)
    values (p_tenant, v_co, 1, current_date, 'manual');
  insert into public.locations (tenant_id, region_id, company_id, name, country, method)
    values (p_tenant, v_reg, v_co, 'Populated store', 'SA', 'manual');
  insert into public.market_share (tenant_id, value, period, subject_company_id, method)
    values (p_tenant, 0.1, '2026-12', v_co, 'manual');
  insert into public.messaging (tenant_id, product_id, channel, content, method)
    values (p_tenant, v_prod, 'web', 'Populated', 'manual');
  insert into public.revenue (tenant_id, product_id, amount, currency, period, method)
    values (p_tenant, v_prod, 1, 'SAR', '2026-12', 'manual');
  -- spec 015 T026: a sales estimate, so the catalogue sweeps (030, 035, 040,
  -- 050, 130) cover the twelfth reviewable table too -- they fail on a table
  -- this builder does not populate rather than passing vacuously.
  insert into public.sales_estimates
    (tenant_id, company_id, product_id, period, value, currency, basis, method)
    values (p_tenant, v_co, v_prod, '2026-12', 1, 'SAR', 'estimated', 'manual');
  insert into public.reviews (tenant_id, product_id, rating, method)
    values (p_tenant, v_prod, 3, 'manual');
  insert into public.store_images (tenant_id, product_id, url, method)
    values (p_tenant, v_prod, 'https://example.com/p.png', 'manual');

  insert into public.record_reviews (tenant_id, entity_type, entity_id, to_state)
    values (p_tenant, 'companies', v_co, 'submitted');
  insert into public.record_history (tenant_id, entity_type, entity_id, version_no, before, after)
    values (p_tenant, 'companies', v_co, 1, '{}', '{}');

  insert into public.analysis_snapshots (tenant_id, view_kind, filter_hash, filters,
                                         payload, record_counts, computed_ms)
    values (p_tenant, 'comparison', repeat('a', 64), '{}', '{}', '{}', 0)
    returning id into v_snap;
  insert into public.analysis_snapshot_deps (tenant_id, snapshot_id, dimension)
    values (p_tenant, v_snap, 'price');
end
$fn$;

-- The outcome of one statement as the CURRENT role: `rows:N` when it ran, or
-- `denied:<SQLSTATE>` when it raised. Security invoker, so it runs with the
-- caller's RLS and grants; the subtransaction keeps one refusal from aborting
-- the sweep that is collecting them.
create or replace function tests.dml_outcome(p_sql text, p_arg uuid) returns text
language plpgsql security invoker set search_path = '' as $fn$
declare v_n bigint;
begin
  if p_sql ilike 'select%' then
    execute p_sql into v_n using p_arg;
  else
    execute p_sql using p_arg;
    get diagnostics v_n = row_count;
  end if;
  -- coalesce: a NULL here would make every comparison against the result
  -- NULL, and a caller's `not (...)` test would silently skip a failure.
  return 'rows:' || coalesce(v_n, 0);
exception when others then
  return 'denied:' || sqlstate;
end
$fn$;

-- The tenant-owned tables on which the CURRENT role can do `p_op` to a row of
-- `p_tenant`. An empty array is the pass. Refused means the statement either
-- raised 42501 (no grant, or the policy's WITH CHECK) or reached zero rows (the
-- policy's USING); any other outcome -- a row counted, written or removed, or a
-- trigger error that proves the row was reached -- names the table.
--   select: `count(*) where tenant_id = p_tenant` must be 0 or denied
--   insert: a row filed under p_tenant must be denied (42501 only; RLS WITH
--           CHECK runs before NOT NULL, so anything else got past the policy)
--   update: a column the role may update (else tenant_id) on p_tenant's rows
--   delete: p_tenant's rows
create or replace function tests.cross_tenant_offenders(p_tenant uuid, p_op text)
returns text[]
language plpgsql security invoker set search_path = '' as $fn$
declare
  t     text;
  v_oid oid;
  v_sql text;
  v_col text;
  v_out text;
  v_bad text[] := '{}';
begin
  for t in select * from tests.tenant_tables() loop
    -- Resolved through the catalogue, not by casting the name to regclass:
    -- that cast needs USAGE on `public`, which `anon` rightly lacks.
    select c.oid into v_oid from pg_catalog.pg_class c
      join pg_catalog.pg_namespace n on n.oid = c.relnamespace
     where n.nspname = 'public' and c.relname = t;
    if p_op = 'select' then
      v_sql := format('select count(*) from public.%I where tenant_id = $1', t);
    elsif p_op = 'insert' then
      v_sql := format('insert into public.%I (tenant_id%s) values ($1%s)', t,
        case when exists (select 1 from pg_catalog.pg_attribute
                           where attrelid = v_oid
                             and attname = 'method' and not attisdropped)
             then ', method' else '' end,
        case when exists (select 1 from pg_catalog.pg_attribute
                           where attrelid = v_oid
                             and attname = 'method' and not attisdropped)
             then ', ''manual''' else '' end);
    elsif p_op = 'update' then
      select a.attname into v_col
        from pg_catalog.pg_attribute a
       where a.attrelid = v_oid and a.attnum > 0
         and not a.attisdropped and a.attname <> 'tenant_id'
         and pg_catalog.has_column_privilege(a.attrelid, a.attnum, 'UPDATE')
       order by a.attnum limit 1;
      v_col := coalesce(v_col, 'tenant_id');
      v_sql := format('update public.%I set %I = %I where tenant_id = $1', t, v_col, v_col);
    elsif p_op = 'delete' then
      v_sql := format('delete from public.%I where tenant_id = $1', t);
    else
      raise exception 'unknown op %', p_op;
    end if;

    v_out := tests.dml_outcome(v_sql, p_tenant);
    if not (v_out = 'denied:42501' or (p_op <> 'insert' and v_out = 'rows:0')) then
      v_bad := v_bad || (t || ' -> ' || v_out);
    end if;
  end loop;
  return v_bad;
end
$fn$;

-- The tenant-owned tables holding NO row for `p_tenant`, read as the caller.
-- Run as the setup role to prove a fixture is complete before a sweep trusts it.
create or replace function tests.tables_without_rows(p_tenant uuid) returns text[]
language plpgsql security invoker set search_path = '' as $fn$
declare t text; v_n bigint; v_missing text[] := '{}';
begin
  for t in select * from tests.tenant_tables() loop
    execute format('select count(*) from public.%I where tenant_id = $1', t)
      into v_n using p_tenant;
    if v_n = 0 then v_missing := v_missing || t; end if;
  end loop;
  return v_missing;
end
$fn$;

-- ---------------------------------------------------------------------------
-- Grants
-- ---------------------------------------------------------------------------
-- `authenticated` needs `authenticate_as` to hand over to the next person
-- mid-test. It does not need the three fixture builders, which run before any
-- role switch, but granting the schema uniformly keeps the harness simple and
-- the builders are unreachable from the product: nothing outside
-- `supabase/tests/` references the `tests` schema, and `020_rls_coverage.sql`
-- asserts that no table lives in it.
grant usage on schema tests to authenticated;
grant execute on all functions in schema tests to authenticated;

select ok(
  (select count(*) from pg_proc p
     join pg_namespace n on n.oid = p.pronamespace
    where n.nspname = 'tests') >= 10,
  'the tests schema exposes its ten fixture functions');
select * from finish();
