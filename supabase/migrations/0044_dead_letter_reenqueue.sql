-- Migration 44 -- a dead-lettered snapshot is never recomputed again (FR-025).
--
-- app.invalidate_analysis_snapshots matches every consuming snapshot and bumps
-- its stale_gen, but enqueued a recompute only when the snapshot was not
-- ALREADY stale (`newly_stale`, the pre-update `s.stale_at is null`). A
-- dead-lettered snapshot is stale already, so the gate skipped it.
--
-- That would be a latency bug if anything else recovered the row. Nothing does:
--
--   * 0039's backstop filters `and s.compute_failed_at is null`, on purpose --
--     re-enqueueing every tick would hammer a computation known to fail.
--   * the read path enqueues only for an ABSENT or COMPUTING snapshot; a merely
--     stale one is served as-is (apps/api/src/api/routers/analysis.py).
--   * compute_failed_at is cleared only by a SUCCESSFUL compute, which requires
--     an enqueue that nothing performs.
--
-- So once a snapshot dead-lettered, no path in the system recomputed it again.
-- Every later approval bumped a counter nobody read and the figure was served
-- stale-with-an-error for good. That is not a missed 60-second target (FR-027,
-- SC-006) but an unbounded FR-025 breach -- the same failure class as ADR 0013,
-- where a counter could not defend a row nothing would act on.
--
-- THE FIX. The gate widens to `newly_stale or failed`, reading
-- compute_failed_at from the same pre-update row the matcher already selects,
-- so the common path adds no query and no scan. The bumped update then CLEARS
-- compute_failed_at and compute_error, which makes the new condition
-- self-limiting and restores the row to the backstop.
--
-- WHAT WAS REJECTED, and why it matters here. Dropping the gate entirely and
-- letting 0042's dedup absorb the duplicates is the obvious fix and it is
-- wrong: that dedup probe is an unindexed sequential scan of pgmq.q_analysis
-- (the queue table has indexes on msg_id and vt only, and the
-- `read_ct = 0 or vt <= now()` disjunction defeats the vt index), it runs once
-- per matched snapshot per approved record, and it runs inside the window where
-- `for update` is held on every matched row. A write to fx_rates crosses the
-- approved boundary unconditionally and matches tenant-wide dependencies, so a
-- 500-row rate import against ~200 snapshots is ~100,000 queue scans, measured
-- at ~1.4ms each on a 5,000-row queue: ~140 seconds of lock-held transaction
-- time where today it costs nothing. FR-027 requires the approving transaction
-- to stay short.
--
-- An index on the queue's message fields would make the probe cheap, and is
-- also declined: pgmq.q_analysis belongs to an extension that may recreate it.
--
-- Function bodies copied from 0038 (still the live definitions -- 0043 touched
-- this file only in comments) and changed only as described. The matcher, the
-- FR-025 precision clause, the coalesce on stale_at and the grants are
-- untouched. create or replace function takes no table lock.

create or replace function app.invalidate_analysis_snapshots(
  p_tenant_id uuid,
  p_dimension app.analysis_dimension,
  p_company_id uuid
) returns integer
language plpgsql volatile security definer set search_path = '' as $fn$
declare
  v_row   record;
  v_count integer := 0;
begin
  -- Every consuming snapshot is matched, stale or not, and its stale_gen
  -- bumped. The predicate is NOT `and s.stale_at is null`: that loses any
  -- approval arriving while a recomputation is in flight, because the update
  -- matches zero rows for a snapshot already stale, so nothing is marked and
  -- nothing enqueued -- and the in-flight compute then clears stale_at on a
  -- payload it read BEFORE that approval. The snapshot reads fresh while
  -- missing an approved record, and FR-029's backstop sweeps only snapshots
  -- still marked stale, so nothing ever recovers it.
  --
  -- stale_at keeps its EARLIEST value via coalesce, because that is when the
  -- figure first went stale and what FR-026's stale state shows the reader.
  --
  -- newly_stale is read from the PRE-UPDATE row, inside `for update`, and not
  -- by comparing stale_at to now(): now() is the transaction timestamp, so a
  -- second invalidation in the same transaction would find stale_at = now()
  -- and look newly stale again -- one message per approved record, which is
  -- the 500-message storm this design exists to avoid.
  for v_row in
    with matched as (
      select s.id, s.view_kind, s.filter_hash, (s.stale_at is null) as newly_stale,
             -- Migration 44. A dead-lettered snapshot is stale ALREADY, so
             -- newly_stale is false and the gate below used to skip it -- and
             -- nothing else would ever enqueue it either: 0039's backstop
             -- excludes compute_failed_at is not null by design, and the read
             -- path enqueues only for an absent or computing snapshot. The
             -- figure was stranded permanently. Read from the PRE-UPDATE row,
             -- like newly_stale, because the bumped update below clears it.
             (s.compute_failed_at is not null) as failed
        from public.analysis_snapshots s
       where s.tenant_id = p_tenant_id
         and exists (
           select 1 from public.analysis_snapshot_deps d
            where d.tenant_id = s.tenant_id
              and d.snapshot_id = s.id
              and d.dimension = p_dimension
              -- FR-025's "leave snapshots that did not consume it untouched"
              -- is this clause. d.company_id is null matches a TENANT-WIDE
              -- dependency, which is how one fx_rates change restates every
              -- base-currency figure.
              and (d.company_id = p_company_id or d.company_id is null)
         )
       for update
    ), bumped as (
      update public.analysis_snapshots s
         set stale_at  = coalesce(s.stale_at, pg_catalog.now()),
             stale_gen = s.stale_gen + 1,
             -- Clearing these is what makes `failed` SELF-LIMITING, and that
             -- is not a nicety. MAX_ATTEMPTS bounds attempts per MESSAGE, not
             -- messages per snapshot: a flag that never clears would have
             -- every approval arriving during a retry's 120s invisibility
             -- window send another message (0042 dedups against PENDING work
             -- only, so a message in backoff is invisible to it), each
             -- re-stamping the flag that keeps the gate open. Approvals at one
             -- per 10s would sustain ~24 messages per 240s cycle, every one a
             -- failing compute of the same aggregate. Cleared here, a
             -- dead-letter episode costs exactly ONE message.
             --
             -- Both columns, not just compute_failed_at: the API never reads
             -- compute_failed_at at all -- py_core/repositories/analysis.py
             -- selects stale_at, computed_ms, compute_error -- and passes
             -- compute_error straight to the reader, so clearing one without
             -- the other leaves a stale error displayed on a figure no longer
             -- marked failed.
             --
             -- It also restores the row to 0039's backstop, which skips
             -- compute_failed_at is not null. So the snapshot regains BOTH
             -- recovery paths rather than depending solely on this enqueue.
             compute_failed_at = null,
             compute_error     = null
        from matched m
       where s.tenant_id = p_tenant_id and s.id = m.id
      returning s.id
    )
    select m.id, m.view_kind, m.filter_hash, m.newly_stale, m.failed,
           (select count(*) from bumped) as bumped_count
      from matched m
  loop
    v_count := v_count + 1;
    -- `or failed`: an invalidation is NEW INFORMATION -- an input moved -- so
    -- the recorded failure of a compute over the old inputs is no longer
    -- evidence about the next attempt. This is why the event path may retry
    -- what 0039's timer deliberately will not: the backstop refuses to hammer
    -- a computation known to fail when nothing has changed, and here something
    -- has. The clear above means this fires once per episode, not once per
    -- approved record.
    if v_row.newly_stale or v_row.failed then
      perform app.enqueue_analysis_recompute(
                p_tenant_id, v_row.view_kind, v_row.filter_hash);
    end if;
  end loop;

  return v_count;
end $fn$;

---------------------------------------------------------------------------
-- The tenant-wide sweep (T064a) carries the same defect and the same fix.
-- ------------------------------------------------------------------------

create or replace function app.invalidate_analysis_snapshots_all(
  p_tenant_id uuid
) returns integer
language plpgsql volatile security definer set search_path = '' as $fn$
declare
  v_row   record;
  v_count integer := 0;
begin
  for v_row in
    with matched as (
      select s.id, s.view_kind, s.filter_hash, (s.stale_at is null) as newly_stale,
             -- Migration 44. A dead-lettered snapshot is stale ALREADY, so
             -- newly_stale is false and the gate below used to skip it -- and
             -- nothing else would ever enqueue it either: 0039's backstop
             -- excludes compute_failed_at is not null by design, and the read
             -- path enqueues only for an absent or computing snapshot. The
             -- figure was stranded permanently. Read from the PRE-UPDATE row,
             -- like newly_stale, because the bumped update below clears it.
             (s.compute_failed_at is not null) as failed
        from public.analysis_snapshots s
       where s.tenant_id = p_tenant_id
       for update
    ), bumped as (
      update public.analysis_snapshots s
         set stale_at  = coalesce(s.stale_at, pg_catalog.now()),
             stale_gen = s.stale_gen + 1,
             -- Clearing these is what makes `failed` SELF-LIMITING, and that
             -- is not a nicety. MAX_ATTEMPTS bounds attempts per MESSAGE, not
             -- messages per snapshot: a flag that never clears would have
             -- every approval arriving during a retry's 120s invisibility
             -- window send another message (0042 dedups against PENDING work
             -- only, so a message in backoff is invisible to it), each
             -- re-stamping the flag that keeps the gate open. Approvals at one
             -- per 10s would sustain ~24 messages per 240s cycle, every one a
             -- failing compute of the same aggregate. Cleared here, a
             -- dead-letter episode costs exactly ONE message.
             --
             -- Both columns, not just compute_failed_at: the API never reads
             -- compute_failed_at at all -- py_core/repositories/analysis.py
             -- selects stale_at, computed_ms, compute_error -- and passes
             -- compute_error straight to the reader, so clearing one without
             -- the other leaves a stale error displayed on a figure no longer
             -- marked failed.
             --
             -- It also restores the row to 0039's backstop, which skips
             -- compute_failed_at is not null. So the snapshot regains BOTH
             -- recovery paths rather than depending solely on this enqueue.
             compute_failed_at = null,
             compute_error     = null
        from matched m
       where s.tenant_id = p_tenant_id and s.id = m.id
      returning s.id
    )
    select m.id, m.view_kind, m.filter_hash, m.newly_stale, m.failed,
           (select count(*) from bumped) as bumped_count
      from matched m
  loop
    v_count := v_count + 1;
    -- `or failed`: an invalidation is NEW INFORMATION -- an input moved -- so
    -- the recorded failure of a compute over the old inputs is no longer
    -- evidence about the next attempt. This is why the event path may retry
    -- what 0039's timer deliberately will not: the backstop refuses to hammer
    -- a computation known to fail when nothing has changed, and here something
    -- has. The clear above means this fires once per episode, not once per
    -- approved record.
    if v_row.newly_stale or v_row.failed then
      perform app.enqueue_analysis_recompute(
                p_tenant_id, v_row.view_kind, v_row.filter_hash);
    end if;
  end loop;

  return v_count;
end $fn$;

comment on function app.invalidate_analysis_snapshots(uuid, app.analysis_dimension, uuid) is
  'Marks every snapshot consuming (dimension, company_id) stale and bumps its '
  'stale_gen. Enqueues a recompute when the snapshot was not already stale OR '
  'when it had dead-lettered (migration 44) - the latter had no recovery path '
  'at all, since 0039''s backstop skips a failed snapshot and the read path '
  'enqueues only for an absent or computing one. Clears compute_failed_at and '
  'compute_error when it marks, which keeps that condition self-limiting across '
  'the repeated trigger calls of a bulk approval and returns the row to the '
  'backstop.';
