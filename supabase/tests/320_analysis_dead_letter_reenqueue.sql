-- pgTAP: a dead-lettered snapshot is recoverable -- migration 0044, FR-025.
--
-- Before 0044 a dead-lettered snapshot had NO recovery path. It is stale
-- already, so `newly_stale` was false and app.invalidate_analysis_snapshots
-- enqueued nothing; 0039's backstop filters `compute_failed_at is null` on
-- purpose; and the read path enqueues only for an absent or computing
-- snapshot. Every later approval bumped a counter nobody read and the figure
-- served stale-with-an-error for good.
--
-- The gate now also fires on `failed`, and the marking update clears
-- compute_failed_at and compute_error. The clear is not cosmetic: it is what
-- keeps the new condition self-limiting once a sent message is in flight, and
-- what returns the row to the backstop.
--
-- The two-approval case in section 4 is the one that would catch the clear being
-- dropped, and it has to read the queue between the approvals to do it: a single
-- bulk statement cannot make the first message invisible to deduplication, so a
-- bulk-only assertion passes with or without the clear. The gate-did-not-widen
-- case in section 6 is the one that would catch `failed` being loosened to
-- `stale_at is not null`. The worker-side guard is asserted in pytest, not here;
-- the closing comment explains why a pgTAP version of it cannot fail.

begin;
select plan(9);

select tests.create_user('own@dl.example') as owner \gset
select tests.create_tenant('dl-acme') as acme \gset
select tests.join(:'acme', :'owner', 'owner');
select tests.act_as_operator();

insert into public.companies (tenant_id, kind, name, method) values
  (:'acme', 'own', 'Us', 'manual'),
  (:'acme', 'competitor', 'A Co', 'manual');
update public.companies set review_state = 'approved' where tenant_id = :'acme';
select id as a from public.companies where name = 'A Co' and tenant_id = :'acme' \gset

insert into public.products (tenant_id, company_id, sku, name, method) values
  (:'acme', :'a', 'SA', 'PA', 'manual');
update public.products set review_state = 'approved' where tenant_id = :'acme';
select id as pa from public.products where sku = 'SA' and tenant_id = :'acme' \gset
insert into public.fx_rates (tenant_id, currency, rate_to_base, valid_from, method)
  values (:'acme', 'SAR', 1, '2026-01-01', 'manual');

select format('{"competitor_ids":["%s"],"granularity":"month","period_start":"2026-01-01"}', :'a') as f \gset

-- Register and publish: the first compute is cold and stays stale (0043), the
-- second publishes. Fixture, not subject.
select app.analysis_compute(:'acme', 'comparison', :'f'::jsonb) as snap \gset
select app.analysis_compute(:'acme', 'comparison', :'f'::jsonb);

-- ---------------------------------------------------------------------------
-- 1-3. A DEAD-LETTERED snapshot, exactly as the worker leaves one: stale, with
-- compute_failed_at and compute_error set and the payload intact. An approval
-- must now reach it.
-- ---------------------------------------------------------------------------
update public.analysis_snapshots
   set stale_at = pg_catalog.now(), compute_failed_at = pg_catalog.now(),
       compute_error = 'boom: attempts exhausted'
 where id = :'snap';
select pgmq.purge_queue('analysis');

insert into public.prices (tenant_id, product_id, amount, currency, effective_from, method)
  values (:'acme', :'pa', 50, 'SAR', '2026-01-10', 'manual');
update public.prices set review_state = 'approved' where product_id = :'pa';

select is((select count(*) from pgmq.q_analysis), 1::bigint,
          'an approval against a DEAD-LETTERED snapshot enqueues a recompute -- '
          'before 0044 nothing did, and the figure was stranded for good');
select is((select compute_failed_at from public.analysis_snapshots where id = :'snap'),
          NULL::timestamptz,
          'the marking clears compute_failed_at, which also returns the row to '
          'FR-029''s backstop -- it skips a snapshot that is still failed');
select is((select compute_error from public.analysis_snapshots where id = :'snap'),
          NULL::text,
          'and clears compute_error too: the API reads compute_error and never '
          'compute_failed_at, so leaving it would show a stale error on a figure '
          'no longer marked failed');

-- ---------------------------------------------------------------------------
-- 4. THE SELF-LIMITING PROPERTY -- the whole reason the marking clears the
-- failure, and the assertion that fails if the clear is ever dropped.
--
-- The clear only bites once the message already sent is INVISIBLE to
-- deduplication, because 0042 dedups against PENDING work only: a message being
-- retried carries read_ct > 0 and vt in the future and so matches neither
-- disjunct. A single bulk statement CANNOT produce that state -- all of its
-- trigger calls see the first message at read_ct = 0, where the dedup collapses
-- them regardless of the clear (test 5 below covers the bulk case for what it
-- is actually worth). So this drives two approvals with a read between them,
-- which is the shape a worker really produces.
-- ---------------------------------------------------------------------------
update public.analysis_snapshots
   set stale_at = pg_catalog.now(), compute_failed_at = pg_catalog.now(),
       compute_error = 'boom again'
 where id = :'snap';
select pgmq.purge_queue('analysis');

-- Approval 1: `failed` is true, so one message is sent -- and the marking
-- clears compute_failed_at, which is what must stop approval 2 re-sending.
insert into public.prices (tenant_id, product_id, amount, currency, effective_from, method)
  values (:'acme', :'pa', 61, 'SAR', '2026-01-21', 'manual');
-- Scoped to THIS row, not to `review_state = 'draft'`. If both approvals matched
-- every draft they would collapse into one statement and this test would quietly
-- degenerate into test 1, asserting nothing about the clear.
update public.prices set review_state = 'approved'
 where product_id = :'pa' and amount = 61 and review_state = 'draft';

-- The worker picks it up: read_ct becomes 1 and vt moves into the future, so
-- the message is now invisible to the dedup predicate. Called for the side
-- effect only.
select is((select count(*) from pgmq.read('analysis', 30, 1)), 1::bigint,
          'the queued recompute is read, which hides it from deduplication');

-- Approval 2, against a snapshot that is still stale. With the clear it is no
-- longer `failed`, so nothing is sent. Without it, `failed` is still true and
-- the invisible message cannot suppress a duplicate.
insert into public.prices (tenant_id, product_id, amount, currency, effective_from, method)
  values (:'acme', :'pa', 62, 'SAR', '2026-01-22', 'manual');
update public.prices set review_state = 'approved'
 where product_id = :'pa' and amount = 62 and review_state = 'draft';

select is((select count(*) from pgmq.q_analysis), 1::bigint,
          'a second approval arriving while the first recompute is in flight adds '
          'NOTHING: the marking cleared the failure, so `failed` is self-limiting '
          'and a dead-letter episode costs exactly one message however many '
          'approvals follow it');

-- ---------------------------------------------------------------------------
-- 5. The bulk case, for what it is genuinely worth: 500 records in one
-- transaction send one message. This is 0042's in-transaction dedup collapsing
-- the burst -- every call sees the first message at read_ct = 0 -- and it
-- passes with or without the clear. It is kept because it pins the no-storm
-- property against a careless rewrite of the gate, NOT because it guards the
-- clear; test 4 does that.
-- ---------------------------------------------------------------------------
update public.analysis_snapshots
   set stale_at = pg_catalog.now(), compute_failed_at = pg_catalog.now(),
       compute_error = 'boom in bulk'
 where id = :'snap';
select pgmq.purge_queue('analysis');

insert into public.prices (tenant_id, product_id, amount, currency, effective_from, method)
  select :'acme', :'pa', 100 + g, 'SAR', '2026-01-20', 'manual'
    from generate_series(1, 500) g;
update public.prices set review_state = 'approved'
 where product_id = :'pa' and review_state = 'draft';

select is((select count(*) from pgmq.q_analysis), 1::bigint,
          'a 500-record bulk approval over a dead-lettered snapshot sends exactly '
          'ONE message, so recovery never becomes a storm');

-- ---------------------------------------------------------------------------
-- 6. THE GATE DID NOT WIDEN. A snapshot that is stale but never FAILED must
-- still enqueue nothing -- that is `newly_stale` doing its job, and it is the
-- assertion that fails if `failed` is ever loosened to `stale_at is not null`.
-- ---------------------------------------------------------------------------
update public.analysis_snapshots
   set stale_at = pg_catalog.now(), compute_failed_at = null, compute_error = null
 where id = :'snap';
select pgmq.purge_queue('analysis');

insert into public.prices (tenant_id, product_id, amount, currency, effective_from, method)
  values (:'acme', :'pa', 777, 'SAR', '2026-02-10', 'manual');
update public.prices set review_state = 'approved'
 where product_id = :'pa' and review_state = 'draft';

select is((select count(*) from pgmq.q_analysis), 0::bigint,
          'an already-stale snapshot that never failed still enqueues nothing: a '
          'recompute is already owed, and re-sending per approved record is the '
          'message storm newly_stale exists to prevent');

-- ---------------------------------------------------------------------------
-- 7. The tenant-wide sweep carries the same fix.
-- ---------------------------------------------------------------------------
update public.analysis_snapshots
   set stale_at = pg_catalog.now(), compute_failed_at = pg_catalog.now(),
       compute_error = 'boom tenant-wide'
 where id = :'snap';
select pgmq.purge_queue('analysis');
select app.invalidate_analysis_snapshots_all(:'acme');

select is((select count(*) from pgmq.q_analysis), 1::bigint,
          'invalidate_analysis_snapshots_all reaches a dead-lettered snapshot too '
          '-- the tenant-wide path had the identical gate');

-- ---------------------------------------------------------------------------
-- 8. The backstop can see it again, which is the second recovery path the clear
-- restores. Asserted through the sweep's own predicate.
-- ---------------------------------------------------------------------------
select ok((select count(*) > 0 from public.analysis_snapshots s
            join public.tenants t on t.id = s.tenant_id
           where s.id = :'snap' and t.status = 'active'
             and s.stale_at is not null and s.compute_failed_at is null),
          'and the snapshot now satisfies 0039''s backstop predicate, so a lost '
          'message is no longer the difference between recovery and never');

-- The sibling change -- the worker's dead-letter annotation must not stamp a
-- PUBLISHED figure, because two live messages for one payload is deliberate
-- (205) and so a late failure can arrive after a sibling published -- is NOT
-- asserted here, deliberately. A pgTAP version of it can only set stale_at to
-- null and then run the guarded update itself, which asserts that NULL IS NOT
-- NULL is false: a property of SQL, true whether or not the worker carries the
-- guard at all. The discriminating coverage is
-- apps/worker/tests/integration/test_compute_analysis_worker.py
--   ::test_a_late_dead_letter_does_not_stamp_a_PUBLISHED_figure,
-- which publishes for real, sends a straggler, exhausts its attempts, drives
-- handle_once, and fails with a timestamp where None is required if the guard
-- is removed.

select * from finish();
rollback;
