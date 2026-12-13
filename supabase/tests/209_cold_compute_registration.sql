-- pgTAP: the cold-compute registration race -- migration 0043, FR-025.
--
-- 201 test 7 already covers an approval that lands mid-compute AND CAN SEE the
-- snapshot: its trigger fires inside app.analysis_compute's own transaction, so
-- the bump to stale_gen happens and the stale_gen test catches it. The race
-- this file exists for is the one that trigger CANNOT express -- a real
-- approval runs in a DIFFERENT transaction, and on a cold request the snapshot
-- and dependency rows it would have to join to are still uncommitted. It
-- matches nothing, bumps nothing, and the compute then clears stale_at on an
-- unmoved counter: a payload predating the approval, published as fresh, which
-- FR-029's backstop can never recover because it sweeps only stale rows.
--
-- Two sessions cannot be driven from one pgTAP transaction, so the race itself
-- is not reproducible here. What IS asserted is the rule that closes it, which
-- is the whole of migration 0043: a compute publishes only when the
-- registration it depends on was already committed and gained no new
-- dependency row. Hold that rule and the window cannot open; break it and the
-- window is back, whatever a concurrency test would have shown.

begin;
select plan(8);

select tests.create_user('own@cold.example') as owner \gset
select tests.create_tenant('cold-acme') as acme \gset
select tests.join(:'acme', :'owner', 'owner');
select tests.act_as_operator();

insert into public.companies (tenant_id, kind, name, method) values
  (:'acme', 'own', 'Us', 'manual'),
  (:'acme', 'competitor', 'A Co', 'manual');
update public.companies set review_state = 'approved' where tenant_id = :'acme';
select id as us from public.companies where name = 'Us' and tenant_id = :'acme' \gset
select id as a  from public.companies where name = 'A Co' and tenant_id = :'acme' \gset

insert into public.products (tenant_id, company_id, sku, name, method) values
  (:'acme', :'a', 'SA', 'PA', 'manual');
update public.products set review_state = 'approved' where tenant_id = :'acme';
insert into public.fx_rates (tenant_id, currency, rate_to_base, valid_from, method)
  values (:'acme', 'SAR', 1, '2026-01-01', 'manual');

select format('{"competitor_ids":["%s"],"granularity":"month","period_start":"2026-01-01"}', :'a') as f \gset

-- ---------------------------------------------------------------------------
-- 1-3. THE COLD PATH. No snapshot exists, so this compute registers the very
-- rows a concurrent invalidation would need to find. Its own stale_gen test is
-- therefore worthless, and it must NOT publish.
-- ---------------------------------------------------------------------------
select pgmq.purge_queue('analysis');
select app.analysis_compute(:'acme', 'comparison', :'f'::jsonb) as snap \gset

select isnt((select stale_at from public.analysis_snapshots where id = :'snap'), NULL::timestamptz,
            'a COLD compute leaves the snapshot STALE -- its registration is '
            'invisible outside this transaction, so stale_gen cannot defend it '
            'and a fresh publish would be a figure nothing could recover');
select ok((select payload <> '{}'::jsonb and record_counts <> '{}'::jsonb
             from public.analysis_snapshots where id = :'snap'),
          'but the figures ARE stored -- the answer is real, only the label is '
          'honest: state stale, not a withheld or empty payload');
select is((select count(*) from pgmq.q_analysis), 1::bigint,
          'and exactly one recompute is enqueued, so the warm pass follows '
          'inside FR-027''s 60-second target rather than waiting for the backstop');

-- ---------------------------------------------------------------------------
-- 4-5. THE WARM PATH, unchanged. The row and every dependency are committed
-- now, so an invalidation can find them, stale_gen means something, and the
-- compute publishes. This is the common case and it must not regress.
-- ---------------------------------------------------------------------------
select pgmq.purge_queue('analysis');
select app.analysis_compute(:'acme', 'comparison', :'f'::jsonb) as snap2 \gset

select is((select stale_at from public.analysis_snapshots where id = :'snap2'), NULL::timestamptz,
          'the WARM compute publishes: registration already committed, no new '
          'dependency row, so the stale_gen test is meaningful and governs');
select is((select count(*) from pgmq.q_analysis), 0::bigint,
          'and it does NOT re-enqueue -- a published snapshot needs no further pass, '
          'so the cold path costs one extra compute and not an endless loop');

-- ---------------------------------------------------------------------------
-- 6-7. THE OTHER HALF, which a snapshot-only gate would miss. A NEW dependency
-- row has the same visibility problem as a new snapshot row, and it is
-- reachable on an already-warm snapshot: the own-company rows appear the first
-- time a tenant has an own company. Forced deterministically here by removing
-- one row so the next compute must re-create it.
-- ---------------------------------------------------------------------------
select pgmq.purge_queue('analysis');
delete from public.analysis_snapshot_deps
 where snapshot_id = :'snap2' and dimension = 'location';

select app.analysis_compute(:'acme', 'comparison', :'f'::jsonb) as snap3 \gset

select isnt((select stale_at from public.analysis_snapshots where id = :'snap3'), NULL::timestamptz,
            'a compute that creates a NEW DEPENDENCY row does not publish either, '
            'even on a warm snapshot -- an invalidation cannot join through a row '
            'that has not committed, so gating on a new snapshot alone is not enough');
select is((select count(*) from pgmq.q_analysis), 1::bigint,
          'and it re-enqueues, so the restored dependency is published by the next pass');

-- ---------------------------------------------------------------------------
-- 8. the gate is per snapshot, not global: a second filter set being cold must
-- not drag the first one back to stale.
-- ---------------------------------------------------------------------------
select app.analysis_compute(:'acme', 'comparison', :'f'::jsonb);
update public.analysis_snapshots set stale_at = null, stale_gen = 0 where id = :'snap2';
select format('{"competitor_ids":["%s"],"granularity":"month","period_start":"2026-03-01"}', :'a') as f2 \gset
select app.analysis_compute(:'acme', 'comparison', :'f2'::jsonb);

select is((select stale_at from public.analysis_snapshots where id = :'snap2'), NULL::timestamptz,
          'a cold compute of a DIFFERENT filter set leaves the published snapshot '
          'alone -- the gate is scoped to the snapshot being computed');

select * from finish();
rollback;
