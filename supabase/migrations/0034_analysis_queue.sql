-- Migration 34 — spec 010: the q_analysis queue and its enqueue entry point.
-- Unblocks T017c's re-enqueue, T064's invalidation messages and T067's worker.
--
-- pgmq 1.5.1 ships with this Postgres image, so this adds no infrastructure in
-- the sense Principle VII cares about: no new service, no new deployable, no
-- new thing to operate. `database.md` §7 already reserves the pg_cron slot and
-- `plan.md` names pgmq as the queue.
--
-- THERE IS NO SEPARATE JOBS LEDGER, and that is deliberate rather than an
-- omission. No spec in this repository designs a `jobs` table, and the two
-- things FR-028 needs from one are already elsewhere: the attempt count is
-- pgmq's own `read_ct`, and the failure a reader must see lives on the figure
-- itself -- `analysis_snapshots.compute_failed_at` and `compute_error`, added
-- in 0025. Adding a ledger to restate either would be the second source of
-- truth that spec 010's FR-017 exists to avoid.

create extension if not exists pgmq;

-- The queue `plan.md` §2 names. pgmq.create is idempotent in effect but raises
-- if the queue exists, so it is guarded -- this migration must be safe to run
-- against a database where an earlier attempt partially applied.
do $do$
begin
  if not exists (select 1 from pgmq.list_queues() q where q.queue_name = 'analysis') then
    perform pgmq.create('analysis');
  end if;
end $do$;

-- ---------------------------------------------------------------------------
-- app.enqueue_analysis_recompute — the single enqueue path.
-- ---------------------------------------------------------------------------
-- The idempotence key of `plan.md` §2: (job_type, payload_hash) over
-- (tenant_id, view_kind, filter_hash), scoped to PENDING work only.
--
-- "Pending" maps onto pgmq's own read state: a message is being WORKED only if
-- it has been read at least once AND its visibility timeout has not expired.
-- So pending is `read_ct = 0 or vt <= clock_timestamp()`.
--
-- Both halves are needed, and the obvious shorter predicate is wrong. `vt <=
-- now()` alone fails for a message sent in the caller's own transaction:
-- pgmq.send sets `vt` from clock_timestamp(), which is strictly after the
-- transaction timestamp `now()` is pinned to, so a freshly sent message tests
-- as NOT pending and a second send slips past the dedupe. Measured: the first
-- draft of this function let a duplicate through on exactly that path, caught
-- by 205_analysis_queue assertions 2-3. clock_timestamp() is also the right
-- clock on its own terms -- the question is what the queue looks like now, not
-- what it looked like when this transaction began.
--
-- That predicate gives plan.md §2's three required behaviours:
--
--   * NOT once it has succeeded: a succeeded message was deleted from the
--     queue, so it cannot match. The next approval enqueues again, which is
--     the whole point -- a snapshot read daily has one payload hash for its
--     whole life, and a succeeded job reserving the key would mean the second
--     and every later approval enqueued nothing.
--   * NOT while it is running: a read message has read_ct > 0 and `vt` in the
--     future, so it does not match, and app.analysis_compute's re-enqueue of
--     itself (data-model §7) survives rather than collapsing into its own
--     predecessor. A message whose vt has since EXPIRED is pending again --
--     the worker gave up or crashed -- and correctly dedupes.
--   * NOT once it is dead-lettered: a dead-lettered message was archived out
--     of the queue table, so it cannot match either.
--
-- A bulk approval of 500 records still enqueues once, because the first send
-- makes the message pending and the other 499 all match it. That is the same
-- outcome the `newly_stale` flag produces at the invalidation end, by a
-- different route -- the two are belt and braces, not duplicates: newly_stale
-- stops 500 sends being attempted, this stops any that slip through from
-- becoming 500 messages.
create or replace function app.enqueue_analysis_recompute(
  p_tenant_id   uuid,
  p_view_kind   app.analysis_view_kind,
  p_filter_hash text
) returns bigint
language plpgsql volatile security definer set search_path = '' as $fn$
declare v_msg_id bigint;
begin
  -- Already pending for this exact question? Then this call is a duplicate of
  -- work that has not started, and adding a second message would have the
  -- worker compute the same aggregate twice.
  if exists (
    select 1 from pgmq.q_analysis q
     where (q.read_ct = 0 or q.vt <= pg_catalog.clock_timestamp())
       and q.message ->> 'tenant_id'   = p_tenant_id::text
       and q.message ->> 'view_kind'   = p_view_kind::text
       and q.message ->> 'filter_hash' = p_filter_hash
  ) then
    return null;
  end if;

  -- The payload carries the FILTER SET, not only its hash -- see the note
  -- below on why. The filters are read from the snapshot row, which
  -- app.analysis_compute has already registered by the time it can re-enqueue,
  -- and which the invalidation path matched to find this hash at all. If no
  -- snapshot exists the hash is unusable, so there is nothing to enqueue.
  select pgmq.send('analysis', pg_catalog.jsonb_build_object(
           'tenant_id',   s.tenant_id,
           'view_kind',   s.view_kind,
           'filter_hash', s.filter_hash,
           'filters',     s.filters))
    into v_msg_id
    from public.analysis_snapshots s
   where s.tenant_id = p_tenant_id
     and s.view_kind = p_view_kind
     and s.filter_hash = p_filter_hash;

  return v_msg_id;
end $fn$;

-- Why the payload carries the filter set and not only the digest: filter_hash
-- is a sha256 and cannot be reversed, so a worker holding only the hash could
-- not reconstruct the period, the competitors or the granularity, and so could
-- not compute anything on a cold hand-off (plan.md §2). The canonical form is
-- byte-stable by construction (data-model.md §6), so deriving the key from it
-- is stable too.

comment on function app.enqueue_analysis_recompute(uuid, app.analysis_view_kind, text) is
  'The single enqueue path for compute_analysis. Deduplicates against PENDING '
  'messages only (vt <= now()), never against succeeded, running or '
  'dead-lettered work -- plan.md section 2 gives the three failures each would cause.';

-- ---------------------------------------------------------------------------
-- Grants.
-- ---------------------------------------------------------------------------
-- No client role touches the queue. The enqueue function is reached from the
-- invalidation triggers (Postgres checks no EXECUTE on a trigger function) and
-- from app.analysis_compute, which is definer and so runs as this function's
-- owner. service_role holds it for the worker's own re-enqueue paths.
revoke all on function app.enqueue_analysis_recompute(uuid, app.analysis_view_kind, text) from public;
grant execute on function app.enqueue_analysis_recompute(uuid, app.analysis_view_kind, text)
  to service_role;

-- The queue tables themselves: the worker reads and deletes as service_role;
-- no client role gets anything. A Viewer who could read pgmq.q_analysis would
-- see every tenant's filter sets -- the queue carries no RLS, so the grant is
-- the only thing standing there.
revoke all on all tables in schema pgmq from anon, authenticated;
revoke usage on schema pgmq from anon, authenticated;
grant usage on schema pgmq to service_role;
grant select, insert, update, delete on pgmq.q_analysis to service_role;
grant select, insert, update, delete on pgmq.a_analysis to service_role;
