-- pgTAP: the enqueue guard of migration 42 — FR-030's request-path caller.
--
-- The defect this file locks down: 0034 granted
-- app.enqueue_analysis_recompute to service_role only, on the assumption no
-- client role reaches it, while spec 010's _serve calls it as `authenticated`
-- to register the recompute behind the computing answer (FR-030). Forced by
-- holding the 5-second inline bound, the route 500'd with "permission denied
-- for function enqueue_analysis_recompute" instead of answering computing --
-- and no test had ever seen it, because nothing in the suite trips the bound.
--
-- The rule migration 42 installs is migration 40's: trust is the ROLE. The
-- grant to `authenticated` is safe only because the function now refuses a
-- caller without an analysis role in the tenant it names -- without the
-- guard, the grant would let any member of any tenant enqueue work for
-- another tenant and probe its snapshots' existence through the message id.

begin;
select plan(9);

-- ---------------------------------------------------------------------------
-- Fixtures. Owners are seeded before any role switch, per 000_setup.sql's
-- note on app.tg_membership_change_guard.
-- ---------------------------------------------------------------------------
select tests.create_user('own@eq-a.example') as owner_a \gset
select tests.create_user('outs@eq-b.example') as outsider \gset
select tests.create_user('fs@eq-a.example') as supervisor \gset

select tests.create_tenant('eq-acme')  as acme  \gset
select tests.create_tenant('eq-other') as other \gset

select tests.join(:'acme',   :'owner_a',   'owner');
select tests.join(:'other',  :'outsider',  'owner');
select tests.join(:'acme',   :'supervisor', 'field_supervisor');

-- A snapshot row for the question being enqueued: the function reads the
-- canonical filter set from it, the same shape 205 seeds.
insert into public.analysis_snapshots
       (tenant_id, view_kind, filter_hash, filters, payload, record_counts, computed_ms)
values (:'acme', 'comparison', repeat('e', 64),
        '{"competitor_ids":[],"granularity":"month","period_start":"2026-01-01"}'::jsonb,
        '{}'::jsonb, '{}'::jsonb, 1);

-- ---------------------------------------------------------------------------
-- 1. The trusted execution: the migration role, which holds BYPASSRLS.
-- ---------------------------------------------------------------------------
select lives_ok(
  format($$select app.enqueue_analysis_recompute(%L, 'comparison', %L)$$, :'acme', repeat('e', 64)),
  'a trusted execution enqueues for any tenant, as before');

-- Drained so the member's own send below is observable, not collapsed into
-- the pending message above (205 proves the collapse itself).
select pgmq.purge_queue('analysis');

-- ---------------------------------------------------------------------------
-- 2-3. A member with an analysis role: the ordinary request path. The call
-- sends, and the queue carries the message for THAT tenant only -- the count
-- is read as the operator, because the queue is no client surface.
-- ---------------------------------------------------------------------------
select tests.authenticate_as('own@eq-a.example');
select lives_ok(
  format($$select app.enqueue_analysis_recompute(%L, 'comparison', %L)$$, :'acme', repeat('e', 64)),
  'a member enqueues the recompute behind their own computing answer');
select tests.act_as_operator();
select is((select count(*) from pgmq.q_analysis
            where message ->> 'tenant_id' = :'acme'::text),
          1::bigint,
          'and the message names that tenant');

-- ---------------------------------------------------------------------------
-- 4-5. The regressions the guard exists for: a member of one tenant cannot
-- enqueue for another, and a Field Supervisor — a member, but outside the
-- analysis roles — is refused exactly as the routes refuse them.
-- ---------------------------------------------------------------------------
select tests.authenticate_as('own@eq-a.example');
select throws_ok(
  format($$select app.enqueue_analysis_recompute(%L, 'comparison', %L)$$, :'other', repeat('e', 64)),
  '42501'::char(5), NULL::text,
  'a member of one tenant cannot enqueue for another');

select tests.authenticate_as('fs@eq-a.example');
select throws_ok(
  format($$select app.enqueue_analysis_recompute(%L, 'comparison', %L)$$, :'acme', repeat('e', 64)),
  '42501'::char(5), NULL::text,
  'a Field Supervisor is outside the analysis roles and is refused');

-- ---------------------------------------------------------------------------
-- 6. Migration 40's rule, not its absence-of-identity mistake: the session
-- the API opens for an unauthenticated request is a client with no membership.
-- ---------------------------------------------------------------------------
select tests.assume_authenticated_without_identity();
select throws_ok(
  format($$select app.enqueue_analysis_recompute(%L, 'comparison', %L)$$, :'acme', repeat('e', 64)),
  '42501'::char(5), NULL::text,
  'a client session with no identity enqueues nothing');

-- ---------------------------------------------------------------------------
-- 7-9. The grant shape itself: the guarded function is a client surface now,
-- anon never was, and the worker keeps its own path.
-- ---------------------------------------------------------------------------
select tests.act_as_operator();
select ok(has_function_privilege('authenticated',
          'app.enqueue_analysis_recompute(uuid,app.analysis_view_kind,text)', 'execute'),
          'authenticated holds EXECUTE — the computing answer needs it');
select ok(not has_function_privilege('anon',
          'app.enqueue_analysis_recompute(uuid,app.analysis_view_kind,text)', 'execute'),
          'anon does not');
select ok(has_function_privilege('service_role',
          'app.enqueue_analysis_recompute(uuid,app.analysis_view_kind,text)', 'execute'),
          'service_role keeps the worker''s own re-enqueue path');

select * from finish();
rollback;
