-- pgTAP: invalidation — spec 010 T060, US12, FR-025/FR-027, SC-006.
--
-- The assertion this file exists for is 7: an approval landing between a
-- compute's read and its commit must leave the snapshot STALE and re-enqueued,
-- never published fresh. That window is the whole compute time -- seconds, not
-- milliseconds -- and getting it wrong is silent: the figure reads fresh while
-- missing an approved record, and FR-029's backstop sweeps only snapshots
-- STILL marked stale, so nothing ever recovers it.

begin;
select plan(14);

select tests.create_user('own@inv.example') as owner \gset
select tests.create_tenant('inv-acme') as acme \gset
select tests.join(:'acme', :'owner', 'owner');
select tests.act_as_operator();

insert into public.companies (tenant_id, kind, name, method) values
  (:'acme', 'own', 'Us', 'manual'),
  (:'acme', 'competitor', 'A Co', 'manual'),
  (:'acme', 'competitor', 'B Co', 'manual');
update public.companies set review_state = 'approved' where tenant_id = :'acme';
select id as us from public.companies where name = 'Us' \gset
select id as a  from public.companies where name = 'A Co' \gset
select id as b  from public.companies where name = 'B Co' \gset

insert into public.products (tenant_id, company_id, sku, name, method) values
  (:'acme', :'a', 'SA', 'PA', 'manual'), (:'acme', :'b', 'SB', 'PB', 'manual');
update public.products set review_state = 'approved' where tenant_id = :'acme';
select id as pa from public.products where sku = 'SA' \gset
select id as pb from public.products where sku = 'SB' \gset
insert into public.fx_rates (tenant_id, currency, rate_to_base, valid_from, method)
  values (:'acme', 'SAR', 1, '2026-01-01', 'manual');

-- Two snapshots: one consuming competitor A, one consuming only B.
select format('{"competitor_ids":["%s"],"granularity":"month","period_start":"2026-01-01"}', :'a') as fa \gset
select format('{"competitor_ids":["%s"],"granularity":"month","period_start":"2026-01-01"}', :'b') as fb \gset
select app.analysis_compute(:'acme', 'comparison', :'fa'::jsonb) as snap_a \gset
select app.analysis_compute(:'acme', 'comparison', :'fb'::jsonb) as snap_b \gset

-- A SECOND pass on each, because a cold compute no longer publishes (migration
-- 0043): it registers the rows an invalidation must join to, and those are
-- invisible outside its transaction, so it stores the figures and stays stale.
-- This file is about the PRECISION of invalidation, which needs snapshots that
-- are actually fresh to begin with -- so the warm pass that publishes them is
-- part of the fixture, not part of what is under test. The cold rule itself is
-- asserted in 209_cold_compute_registration.sql.
select app.analysis_compute(:'acme', 'comparison', :'fa'::jsonb);
select app.analysis_compute(:'acme', 'comparison', :'fb'::jsonb);
select pgmq.purge_queue('analysis');

-- ---------------------------------------------------------------------------
-- 1-3. a published (warm) compute lands fresh, with dependency rows, including our own
-- company's -- which app.analysis_dep_pairs cannot supply (no tenant argument)
-- and app.analysis_compute adds explicitly.
-- ---------------------------------------------------------------------------
select is((select stale_at from public.analysis_snapshots where id = :'snap_a'), NULL::timestamptz,
          'a completed compute over a COMMITTED registration leaves the snapshot '
          'fresh (the cold pass before it stays stale by design -- migration 0043)');
select ok((select count(*) > 0 from public.analysis_snapshot_deps
            where snapshot_id = :'snap_a' and company_id = :'a'),
          'the competitor''s dependency rows were registered');
select ok((select count(*) > 0 from public.analysis_snapshot_deps
            where snapshot_id = :'snap_a' and company_id = :'us'),
          'and OUR OWN company''s too -- without them a change to us would leave '
          'every comparison falsely fresh (FR-025)');

-- ---------------------------------------------------------------------------
-- 4-6. precision: approving an A price stales A's snapshot in the SAME
-- transaction and leaves B's untouched (FR-025's two halves).
-- ---------------------------------------------------------------------------
select pgmq.purge_queue('analysis');
insert into public.prices (tenant_id, product_id, amount, currency, effective_from, method)
  values (:'acme', :'pa', 50, 'SAR', '2026-01-10', 'manual');
update public.prices set review_state = 'approved' where product_id = :'pa';

select isnt((select stale_at from public.analysis_snapshots where id = :'snap_a'), NULL::timestamptz,
            'approving an A price marks A''s snapshot stale, in the approving transaction');
select is((select stale_at from public.analysis_snapshots where id = :'snap_b'), NULL::timestamptz,
          'and B''s snapshot -- which never consumed A -- stays fresh (FR-025)');
select is((select count(*) from pgmq.q_analysis), 1::bigint,
          'exactly one recompute message was enqueued');

-- ---------------------------------------------------------------------------
-- 7. THE RACE. A test-only trigger on the dependency insert fires INSIDE
-- app.analysis_compute -- after it has captured stale_gen, before it reads the
-- aggregates -- which is precisely the window a concurrent approval occupies.
-- ---------------------------------------------------------------------------
create or replace function tests.simulate_mid_compute_approval() returns trigger
language plpgsql security definer set search_path = '' as $fn$
begin
  update public.analysis_snapshots
     set stale_gen = stale_gen + 1,
         stale_at  = coalesce(stale_at, pg_catalog.now())
   where id = new.snapshot_id;
  return new;
end $fn$;

select pgmq.purge_queue('analysis');
-- A COLD compute, deliberately: a recompute of an existing snapshot inserts no
-- dependency rows (they are already there, and the insert carries
-- `on conflict do nothing`), so the trigger would never fire and the test
-- would pass for the wrong reason -- which is exactly what happened on the
-- first run. A new filter set means fresh dependency rows, and so a trigger
-- that fires in the window between the stale_gen capture and the aggregate
-- read.
select format('{"competitor_ids":["%s"],"granularity":"month","period_start":"2026-02-01"}', :'a') as fr \gset
create trigger tg_simulate_race
  after insert on public.analysis_snapshot_deps
  for each row execute function tests.simulate_mid_compute_approval();
select app.analysis_compute(:'acme', 'comparison', :'fr'::jsonb) as snap_r \gset
drop trigger tg_simulate_race on public.analysis_snapshot_deps;

select isnt((select stale_at from public.analysis_snapshots where id = :'snap_r'), NULL::timestamptz,
            'an approval between the read and the commit leaves the snapshot STALE -- '
            'it is NOT published fresh on a payload that predates the approval');
select ok((select computed_at is not null and payload <> '{}'::jsonb
             from public.analysis_snapshots where id = :'snap_r'),
          'the newer payload IS stored -- it is newer than what was there -- the '
          'snapshot simply stays stale');
select ok((select count(*) > 0 from pgmq.q_analysis),
          'and the compute re-enqueued itself, so the next pass picks up the approval');

-- ---------------------------------------------------------------------------
-- 10-11. a bulk approval: 500 rows, one transaction. stale_gen counts every
-- one; stale_at holds the EARLIEST; exactly one message is sent.
-- ---------------------------------------------------------------------------
update public.analysis_snapshots set stale_at = null, stale_gen = 0 where id = :'snap_a';
select pgmq.purge_queue('analysis');
insert into public.prices (tenant_id, product_id, amount, currency, effective_from, method)
  select :'acme', :'pa', 10 + g, 'SAR', '2026-01-20', 'manual'
    from generate_series(1, 500) g;
update public.prices set review_state = 'approved'
  where product_id = :'pa' and review_state = 'draft';

select is((select stale_gen from public.analysis_snapshots where id = :'snap_a'),
          500::bigint,
          'stale_gen counts all 500 invalidations -- every one is recorded, which is '
          'what closes the lost-update window');
select is((select count(*) from pgmq.q_analysis), 1::bigint,
          'but only ONE message is enqueued: newly_stale is read from the pre-update '
          'row, so a bulk approval is not a 500-message storm');

-- ---------------------------------------------------------------------------
-- 12-13. tenant-wide invalidation: fx_rates, and the two tenants settings
-- that move every figure while moving no filter_hash. Three snapshots exist by
-- now -- A's, B's, and the February one the race case created -- and ALL of
-- them must go stale, including B's, which no per-company invalidation would
-- ever have touched.
-- ---------------------------------------------------------------------------
update public.analysis_snapshots set stale_at = null, stale_gen = 0 where tenant_id = :'acme';
insert into public.fx_rates (tenant_id, currency, rate_to_base, valid_from, method)
  values (:'acme', 'USD', 3.75, '2026-01-01', 'manual');
select is((select count(*) from public.analysis_snapshots
            where tenant_id = :'acme' and stale_at is not null),
          3::bigint,
          'an fx_rates write stales EVERY snapshot of the tenant -- a retroactive rate '
          'restates every converted figure');

update public.analysis_snapshots set stale_at = null, stale_gen = 0 where tenant_id = :'acme';
update public.tenants set timezone = 'Asia/Dubai' where id = :'acme';
select is((select count(*) from public.analysis_snapshots
            where tenant_id = :'acme' and stale_at is not null),
          3::bigint,
          'and so does a timezone change, though it moves no filter_hash -- it re-cuts '
          'every period boundary');

-- ---------------------------------------------------------------------------
-- 14. the RI-cascade guard: deleting the tenant does not fire the trigger.
-- Without the guard a tenant delete would mark its own doomed snapshots stale
-- on the way out and enqueue work for a tenant that no longer exists.
-- ---------------------------------------------------------------------------
select lives_ok(
  format($$delete from public.tenants where id = %L$$, :'acme'),
  'a tenant holding snapshots deletes cleanly -- the cascade does not fire the '
  'invalidation trigger (T066)');

select * from finish();
rollback;
