-- pgTAP: the q_analysis queue and app.enqueue_analysis_recompute —
-- spec 010 T064's enqueue half, plan.md §2's lifetime scope.
--
-- The three assertions that matter are 2, 4 and 6: the key collapses PENDING
-- work only. plan.md §2 states the three separate failures that follow from
-- scoping it any wider, and each is a silent one -- the figure simply stops
-- updating, with nothing in any log to say so.

begin;
select plan(8);

select tests.create_user('own@qa.example') as owner \gset
select tests.create_tenant('qa-acme') as acme \gset
select tests.join(:'acme', :'owner', 'owner');

-- A snapshot must exist: the enqueue reads the canonical filter set from it,
-- because filter_hash is a one-way digest a worker could not reverse.
insert into public.analysis_snapshots
       (tenant_id, view_kind, filter_hash, filters, payload, record_counts, computed_ms)
values (:'acme', 'comparison', repeat('a', 64),
        '{"competitor_ids":[],"granularity":"month","period_start":"2026-01-01"}'::jsonb,
        '{}'::jsonb, '{}'::jsonb, 1);

-- Start from an empty queue. Every count below is absolute, and pgmq.q_analysis
-- is NOT rolled back by this transaction for rows other sessions committed: the
-- api and worker integration suites leave real messages behind, so running
-- `pnpm run db:test` after `uv run pytest` found 9 messages where this file
-- asserts 1. `db:verify` hid it because `db:reset` empties the queue first.
-- Test 5 below is the one assertion that pins the running-dedup semantics the
-- invalidation path depends on, so it failing silently on residue is worse than
-- it failing loudly.
select pgmq.purge_queue('analysis');

-- ---------------------------------------------------------------------------
-- 1-2. the first send lands; an identical one while it is PENDING does not
-- ---------------------------------------------------------------------------
select isnt(app.enqueue_analysis_recompute(:'acme', 'comparison', repeat('a', 64)),
            NULL,
            'the first enqueue sends a message');
select is(app.enqueue_analysis_recompute(:'acme', 'comparison', repeat('a', 64)),
          NULL,
          'an identical enqueue while the first is pending is collapsed -- a bulk '
          'approval does not become 500 messages');
select is((select count(*) from pgmq.q_analysis), 1::bigint,
          'and the queue holds exactly one message');

-- ---------------------------------------------------------------------------
-- 4. NOT while it is running. A read message has vt in the future, so it no
-- longer matches -- which is what lets app.analysis_compute re-enqueue ITSELF
-- when stale_gen moved under it. Collapsing that successor into its own
-- predecessor would discard the very approval the mechanism exists to catch.
-- ---------------------------------------------------------------------------
select is((select count(*) from pgmq.read('analysis', 30, 1)), 1::bigint,
          'the worker reads the message, making it invisible');
select isnt(app.enqueue_analysis_recompute(:'acme', 'comparison', repeat('a', 64)),
            NULL,
            'an enqueue while that message is RUNNING sends a second one (plan.md §2)');

-- ---------------------------------------------------------------------------
-- 6. NOT once it has succeeded. The message is deleted on success, so the next
-- approval enqueues again -- a snapshot read daily has one payload hash for
-- its whole life, and a succeeded job reserving the key would mean the second
-- and every later approval enqueued nothing.
-- ---------------------------------------------------------------------------
select pgmq.purge_queue('analysis');
select isnt(app.enqueue_analysis_recompute(:'acme', 'comparison', repeat('a', 64)),
            NULL,
            'after the queue drains, the next approval enqueues again');

-- ---------------------------------------------------------------------------
-- 7-8. the queue tables are not a client surface. They carry no RLS, so the
-- grant is the only thing between a Viewer and every tenant's filter sets.
-- The enqueue FUNCTION became one in migration 42: FR-030's computing answer
-- calls it as authenticated, and what makes that grantable is the in-function
-- caller guard — 208 holds that guard's regression. The pgmq schema itself
-- stays closed to every client role: pgmq.send runs inside the definer, so
-- the caller needs no pgmq privilege at all.
-- ---------------------------------------------------------------------------
select ok(not has_schema_privilege('authenticated', 'pgmq', 'usage'),
          'authenticated holds no USAGE on the pgmq schema');
select ok(has_function_privilege('authenticated',
            'app.enqueue_analysis_recompute(uuid,app.analysis_view_kind,text)', 'execute'),
          'and does hold EXECUTE on the enqueue function since migration 42 -- '
          'FR-030''s request-path computing answer calls it as authenticated, '
          'guarded by the role-keyed caller check that 208 proves');

select * from finish();
rollback;
