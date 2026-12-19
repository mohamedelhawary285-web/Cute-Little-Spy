-- pgTAP: a system transition needs a TRUSTED execution (migration 0041).
--
-- app.transition_record classified its caller with `v_system := v_actor is
-- null` and used that to switch off the membership check, the whole role
-- matrix AND the no-self-approval ban. "No identity" was read as "the
-- trusted worker"; it is not, because the API opens an `authenticated`
-- session with no claims for every request without a verifiable token
-- (apps/api/src/api/main.py calls `request_connection(user_id=... if user
-- else None)`, which sets no claims and still assumes the client role).
--
-- Measured against the built schema before the fix, as `authenticated` with
-- no claims: the caller REACHED THE MATRIX -- an illegal transition answered
-- "draft -> approved is not a legal transition", which read a record's review
-- state out of the error message and told an absent record from one that
-- exists -- and a legal one ran the whole path, caught only by
-- audit.write's own guard, downstream, with an error that named the audit
-- trail rather than the refusal.
--
-- The fix keys the discriminator on the ROLE, as migration 0040 did for
-- app.analysis_compute, app.analysis_touch_read and audit.write: a role
-- holding BYPASSRLS (the owner, the service role, the worker) is the system
-- actor; a client session with no identity is a client with NO membership and
-- is refused before the matrix.
--
-- The error code is the discriminator this file asserts on, because the
-- matrix answers P0011 and the membership check answers 42501: a call that
-- is refused with 42501 did not reach the matrix.

begin;
select plan(14);

-- ---------------------------------------------------------------------------
-- Fixtures. Owners are seeded before any role switch, per 000_setup.sql's
-- note on app.tg_membership_change_guard.
-- ---------------------------------------------------------------------------
select tests.create_user('own@ts-a.example')  as owner_a    \gset
select tests.create_user('anl@ts-a.example')  as analyst_a \gset

select tests.create_tenant('ts-acme') as acme \gset

select tests.join(:'acme', :'owner_a',   'owner');
select tests.join(:'acme', :'analyst_a', 'analyst');

-- Draft records, created by the owner (the trusted path). A tenant may have
-- only one company of kind 'own' (companies_own_unique_per_tenant), so these
-- are competitors: the review lifecycle does not distinguish them.
insert into public.companies (tenant_id, kind, name, method)
values (:'acme'::uuid, 'competitor', 'System Co',    'manual')
returning id::text as co_sys \gset
insert into public.companies (tenant_id, kind, name, method)
values (:'acme'::uuid, 'competitor', 'Client Co',    'manual')
returning id::text as co_cli \gset
insert into public.companies (tenant_id, kind, name, method)
values (:'acme'::uuid, 'competitor', 'Anonymous Co', 'manual')
returning id::text as co_anon \gset

-- ---------------------------------------------------------------------------
-- 1-4. The trusted path: no end user, and still the system actor. This is
-- the worker's enqueue path (FR-011) and the auto-approval path, and the fix
-- must not touch it.
-- ---------------------------------------------------------------------------
select lives_ok(
  format($$select app.transition_record('companies', %L, 'submitted')$$, :'co_sys'),
  'a trusted execution with no end user still transitions');
select is((select actor_type::text from public.record_reviews
            where entity_id = :'co_sys'::uuid),
          'system',
          'and the transition is attributed to a system actor');
select is((select actor_id::text from public.record_reviews
            where entity_id = :'co_sys'::uuid),
          NULL,
          'with a null actor_id, as a system-attributed auto-approval is');
select is((select review_state::text from public.companies
            where id = :'co_sys'::uuid),
          'submitted',
          'and the record moved');

-- ---------------------------------------------------------------------------
-- 5-7. A client with an identity is NOT a system actor, and is unaffected.
-- ---------------------------------------------------------------------------
select tests.authenticate_as('anl@ts-a.example');
select lives_ok(
  format($$select app.transition_record('companies', %L, 'submitted')$$, :'co_cli'),
  'a client with an identity still transitions');
select is((select actor_type::text from public.record_reviews
            where entity_id = :'co_cli'::uuid),
          'user',
          'and is attributed to a user, not to the system');
select is((select actor_id::text from public.record_reviews
            where entity_id = :'co_cli'::uuid),
          :'analyst_a'::text,
          'with the caller as the actor');

-- ---------------------------------------------------------------------------
-- 8-14. The defect. The client role with NO identity -- the session the API
-- opens for an unauthenticated request -- is a client with no membership, so
-- it is refused before the matrix.
-- ---------------------------------------------------------------------------
select tests.assume_authenticated_without_identity();
select is(auth.uid()::text, NULL,
          'the session has no identity at all');

-- The illegal transition. Before the fix this answered P0011 from the
-- MATRIX, which is how the caller read the record's review state; now it is
-- the membership refusal -- and since 0056 that refusal is the ABSENT-row one
-- (P0002), the same answer the 0047 edit path gives a no-identity session,
-- naming neither the tenant nor the record.
select throws_ok(
  format($$select app.transition_record('companies', %L, 'approved')$$, :'co_anon'),
  'P0002'::char(5), 'transition_record: no such record'::text,
  'a client session with no identity is refused before the matrix');

-- The legal transition: the whole path the fix used to wave through.
select throws_ok(
  format($$select app.transition_record('companies', %L, 'submitted')$$, :'co_anon'),
  'P0002'::char(5), 'transition_record: no such record'::text,
  'and cannot submit a record either');

-- Back to the migration role to READ what happened. Under the client role
-- with no identity these three counts would be 0 because RLS hides the
-- rows, not because the transition wrote nothing -- which is why they are
-- read from here and not from there.
select tests.act_as_operator();

select is((select review_state::text from public.companies
            where id = :'co_anon'::uuid),
          'draft',
          'the record did not move');
select is((select count(*) from public.record_reviews
            where entity_id = :'co_anon'::uuid),
          0::bigint,
          'and no review entry was written');
select is((select count(*) from public.audit_log
            where entity_id = :'co_anon'::uuid
              and action like 'review.%'),
          0::bigint,
          'and no review audit row was written');

-- ---------------------------------------------------------------------------
-- 14. The trusted path still works after all of that: the fix did not close
-- the system path, it moved the discriminator.
-- ---------------------------------------------------------------------------
select lives_ok(
  format($$select app.transition_record('companies', %L, 'submitted')$$, :'co_anon'),
  'the trusted path is unaffected by the refusal of an identity-less client');

select * from finish();
rollback;
