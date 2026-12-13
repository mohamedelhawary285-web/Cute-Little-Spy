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
    where n.nspname = 'tests') >= 5,
  'the tests schema exposes its five fixture functions');
select * from finish();
