-- Migration 39 — spec 010 T068: the two pg_cron entries of data-model.md §9.
-- In the slot database.md §7 already reserves for snapshot invalidation, so no
-- new scheduler and no new infrastructure (research R10, Principle VII).
--
-- THE SCHEDULES ARE READ FROM GUCs, AND THE DEFAULTS ARE THE SLOW ONES.
-- data-model.md §9 and contract §8 specify `*/5 * * * *` for the backstop, and
-- hardcoding that here would schedule a job every five minutes in EVERY
-- environment -- including every developer's Docker container, on every
-- `supabase db reset`, forever. So the interval is operational configuration
-- rather than schema:
--
--   app.cron_backstop_schedule   default '0 * * * *'   (hourly)
--   app.cron_retention_schedule  default '30 3 * * *'  (nightly, 03:30)
--
-- Production sets the backstop to the contract's interval, once, per database:
--
--   alter database postgres set app.cron_backstop_schedule = '*/5 * * * *';
--
-- and the next run of this migration -- or a manual re-register -- picks it up.
-- Choosing the SLOW value as the default is deliberate: a default that is
-- wrong in production is noticed on the first stale figure, while a default
-- that is wrong locally is a laptop quietly burning cycles for months and
-- nobody connecting the two.
--
-- What the slower local interval costs is bounded and small. The backstop is
-- FR-029's safety net, not its mechanism -- the event path of 0038 marks and
-- enqueues in the approving transaction, which is what meets FR-027's
-- 60-second target. The backstop only matters when that path has already
-- failed, so an hourly sweep locally delays recovery from a failure that does
-- not happen in local development.

-- ---------------------------------------------------------------------------
-- The job bodies, as functions.
-- ---------------------------------------------------------------------------
-- pg_cron runs a SQL string; putting the logic in a function instead keeps the
-- schedule a one-liner, lets the body be tested directly by pgTAP without
-- waiting for a tick, and means a correction to either job is an ordinary
-- forward-only migration rather than an edit to a cron table row.

-- FR-029's backstop: recompute anything stale that the event path missed.
create or replace function app.analysis_recompute_backstop() returns integer
language plpgsql volatile security definer set search_path = '' as $fn$
declare v_row record; v_n integer := 0;
begin
  for v_row in
    select s.tenant_id, s.view_kind, s.filter_hash
      from public.analysis_snapshots s
      join public.tenants t on t.id = s.tenant_id
     -- A suspended tenant's snapshots are neither recomputed nor served
     -- (FR-021, contract §8).
     where t.status = 'active'
       and s.stale_at is not null
       -- Nothing that has exhausted its attempts: FR-028 keeps such a snapshot
       -- served WITH its error, and re-enqueueing it every tick would hammer a
       -- computation that is already known to fail.
       and s.compute_failed_at is null
     order by s.stale_at
     limit 500          -- a bounded sweep: a backlog is drained over ticks
  loop                  -- rather than in one transaction that locks them all
    perform app.enqueue_analysis_recompute(
              v_row.tenant_id, v_row.view_kind, v_row.filter_hash);
    v_n := v_n + 1;
  end loop;
  return v_n;
end $fn$;

-- FR-029's retention: a snapshot unread for 30 days is deleted. Its dependency
-- rows cascade. A snapshot is never deleted for being STALE -- only for being
-- unread, or with its tenant.
create or replace function app.analysis_snapshot_retention() returns integer
language plpgsql volatile security definer set search_path = '' as $fn$
declare v_n integer;
begin
  with gone as (
    delete from public.analysis_snapshots s
     using public.tenants t
     where t.id = s.tenant_id
       and t.status = 'active'
       and s.last_read_at < pg_catalog.now() - interval '30 days'
    returning s.id
  )
  select count(*) into v_n from gone;
  return v_n;
end $fn$;

revoke all on function app.analysis_recompute_backstop() from public;
revoke all on function app.analysis_snapshot_retention() from public;
grant execute on function app.analysis_recompute_backstop() to service_role;
grant execute on function app.analysis_snapshot_retention() to service_role;

-- ---------------------------------------------------------------------------
-- Register the two schedules.
-- ---------------------------------------------------------------------------
do $do$
declare
  v_backstop  text := coalesce(
    pg_catalog.current_setting('app.cron_backstop_schedule', true), '0 * * * *');
  v_retention text := coalesce(
    pg_catalog.current_setting('app.cron_retention_schedule', true), '30 3 * * *');
begin
  -- Unscheduled first, so re-running this migration re-registers rather than
  -- duplicating. cron.unschedule raises if the job is absent, hence the guard.
  if exists (select 1 from cron.job where jobname = 'analysis_recompute_backstop') then
    perform cron.unschedule('analysis_recompute_backstop');
  end if;
  if exists (select 1 from cron.job where jobname = 'analysis_snapshot_retention') then
    perform cron.unschedule('analysis_snapshot_retention');
  end if;

  perform cron.schedule('analysis_recompute_backstop', v_backstop,
                        'select app.analysis_recompute_backstop()');
  perform cron.schedule('analysis_snapshot_retention', v_retention,
                        'select app.analysis_snapshot_retention()');

  raise notice
    'analysis cron registered: backstop=% retention=% (set app.cron_backstop_schedule to tighten in production)',
    v_backstop, v_retention;
end $do$;
