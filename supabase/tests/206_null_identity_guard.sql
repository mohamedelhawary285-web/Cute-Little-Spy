-- pgTAP: a null identity is not a trusted execution (migration 40).
--
-- The defect this file locks down: three SECURITY DEFINER functions gated
-- their caller on the PRESENCE OF AN IDENTITY, and read the absent-identity
-- branch as "the trusted worker". It is not. It is "no identity was
-- supplied", and the application opens exactly that session for every request
-- without a verifiable token -- apps/api/src/api/main.py calls
-- `request_connection(user_id=user.user_id if user else None)`, which sets no
-- claims and still switches to the client role.
--
-- Inside a SECURITY DEFINER function the effective user is the definer's, so
-- RLS does not filter and the in-function guard is the only isolation. The
-- guards of 0027 (analysis_touch_read), 0037 (analysis_compute) and 0009
-- (audit.write) each said "when there is an end user, the arguments stop
-- being theirs to choose" -- and then exempted every session with no end
-- user, which is the session the API opens for an anonymous request.
--
-- Verified against the built schema before the fix: as `authenticated` with
-- no claims, analysis_compute RETURNED a snapshot id and wrote the row,
-- analysis_touch_read returned normally, and audit.write WROTE A ROW into
-- another tenant's audit trail attributing it to any user the caller named.
--
-- The rule the fix installs: trust is a property of the ROLE, not of the
-- absence of an identity. A role holding BYPASSRLS -- the owner, the service
-- role -- can already do what RLS would have prevented, so it needs no
-- in-function guard. Every other role is a client and must prove membership
-- in the tenant it names.

begin;
select plan(15);

-- ---------------------------------------------------------------------------
-- Fixtures. Owners are seeded before any role switch, per 000_setup.sql's
-- note on app.tg_membership_change_guard.
-- ---------------------------------------------------------------------------
select tests.create_user('own@ni-a.example')   as owner_a   \gset
select tests.create_user('outs@ni-b.example')  as outsider  \gset

select tests.create_tenant('ni-acme')  as acme  \gset
select tests.create_tenant('ni-other') as other \gset

select tests.join(:'acme',  :'owner_a',  'owner');
select tests.join(:'other', :'outsider', 'owner');

-- The filter set the compute is called with: the same shape 201 and 203 use.
select '{"competitor_ids":[],"granularity":"month","period_start":"2026-01-01"}'::jsonb
       as ni_filters \gset

-- ---------------------------------------------------------------------------
-- 1-3. The trusted execution: the migration role, which holds BYPASSRLS.
-- ---------------------------------------------------------------------------
select is(app.effective_role(), current_user::text,
          'with no role set, the effective role is the session user''s own role');
select ok(app.is_trusted_execution(),
          'the migration role is a trusted execution: it holds BYPASSRLS');
select lives_ok(
  format($$select app.analysis_compute(%L, 'comparison', %L::jsonb)$$, :'acme', :'ni_filters'),
  'a trusted execution computes a snapshot for any tenant');

-- ---------------------------------------------------------------------------
-- 4-6. A member with a real identity: the guard runs and the membership
-- decides. Nothing about the ordinary path changes.
-- ---------------------------------------------------------------------------
select tests.authenticate_as('own@ni-a.example');
select is(app.effective_role(), 'authenticated',
          'a client session assumes the client role');
select ok(not app.is_trusted_execution(),
          'the client role is not a trusted execution: it does not hold BYPASSRLS');
select lives_ok(
  format($$select app.analysis_compute(%L, 'comparison', %L::jsonb)$$, :'acme', :'ni_filters'),
  'a member still computes for their own tenant');

-- ---------------------------------------------------------------------------
-- 7. The regression this file must not break: a member of one tenant naming
-- another tenant is still refused.
-- ---------------------------------------------------------------------------
select throws_ok(
  format($$select app.analysis_compute(%L, 'comparison', %L::jsonb)$$, :'other', :'ni_filters'),
  '42501'::char(5), NULL::text,
  'a member of one tenant is still refused for another tenant');

-- ---------------------------------------------------------------------------
-- 8-14. The defect. The client role with NO identity -- the session the API
-- opens for an unauthenticated request -- is a client with no membership, and
-- is refused rather than exempted.
-- ---------------------------------------------------------------------------
select tests.assume_authenticated_without_identity();
select is(auth.uid()::text, NULL,
          'the fixture leaves the session with no identity at all');
select is(app.effective_role(), 'authenticated',
          'and it is still the client role');
select ok(not app.is_trusted_execution(),
          'which is not a trusted execution');

select throws_ok(
  format($$select app.analysis_compute(%L, 'comparison', %L::jsonb)$$, :'acme', :'ni_filters'),
  '42501'::char(5), NULL::text,
  'a client session with no identity cannot compute a snapshot');

select throws_ok(
  format($$select app.analysis_touch_read(%L, gen_random_uuid())$$, :'acme'),
  '42501'::char(5), NULL::text,
  'a client session with no identity cannot stamp a read');

select throws_ok(
  format($$select audit.write(%L, 'forged.action', 'forged_entity')$$, :'other'),
  '42501'::char(5), NULL::text,
  'a client session with no identity cannot write into another tenant''s audit trail');

-- And the refusals leave nothing behind: the guard runs BEFORE any read or
-- write, so no snapshot and no audit row was created on the way out.
select tests.act_as_operator();
select is((select count(*) from public.analysis_snapshots where tenant_id = :'other'),
          0::bigint,
          'the refused compute wrote no snapshot for the tenant it named');
select is((select count(*) from public.audit_log
            where tenant_id = :'other' and action = 'forged.action'),
          0::bigint,
          'the refused audit write left no row in the trail');

select * from finish();
rollback;
