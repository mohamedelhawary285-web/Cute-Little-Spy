-- supabase/scripts/tighten_analysis_backstop.sql — spec 010, ADR 0014's P0 handoff
--
-- Run ONCE per PRODUCTION database, as a privileged role (the cron schema and
-- ALTER DATABASE both require it):
--
--   psql "$ADMIN_URL" -f supabase/scripts/tighten_analysis_backstop.sql
--
-- WHAT THIS FIXES. The contract (data-model.md §9, sql-interface §8) runs the
-- analysis recompute backstop every five minutes; migration 0039 deliberately
-- defaults it to HOURLY so no developer container schedules a job every five
-- minutes on every `supabase db reset`, and expects production to tighten it
-- through the `app.cron_backstop_schedule` GUC. The gap, found while writing
-- ADR 0014: 0039 reads the GUC ONCE, inside a DO block, at migration time —
-- so `alter database ... set app.cron_backstop_schedule` after the fact
-- reschedules NOTHING, and production stays hourly with the GUC set and
-- apparently "configured". Measured on the local stack: `cron.job` held
-- `0 * * * *` with the GUC absent from `pg_settings` either way.
--
-- WHY A SCRIPT AND NOT A MIGRATION. Two reasons, one mechanical and one
-- recorded. Mechanically, a migration re-running 0039's DO block would read
-- the GUC at deploy time — correct only if the GUC is set FIRST, which is
-- exactly the ordering a migration cannot guarantee across environments.
-- And by design, per 0039's own header: a migration is replayed on every
-- developer's container on every reset, and imposing `*/5` there is the
-- outcome the slow default exists to prevent. A per-database operations
-- script is the shape the runbook already uses for exactly this class of
-- environment-specific setting (create_api_user.sql, P0.9; the platform
-- bootstrap, P0.10).
--
-- Idempotent: cron.schedule replaces a job of the same name rather than
-- duplicating it, so re-running tightens rather than stacks.

\set ON_ERROR_STOP on

-- 1. Record the intent where the next migration re-run will read it, so the
--    two sources cannot drift: the GUC says five minutes, the schedule below
--    says five minutes. `alter database` cannot take an expression for the
--    name, hence the format(). BEST-EFFORT, measured: setting a custom
--    parameter requires a parameter privilege the operator may not hold
--    (Supabase's `postgres` is not a superuser, on the local stack or
--    hosted), and a denied GUC must not fail the script -- the schedule
--    below is the fix and needs no parameter privilege. The GUC is only the
--    note the NEXT migration re-run would read; a future re-run that sees
--    the hourly default simply reschedules hourly, and the operator runs
--    this script again -- same posture as any other post-deploy check.
do $do$
begin
  execute pg_catalog.format(
    'alter database %I set app.cron_backstop_schedule = %L',
    pg_catalog.current_database(), '*/5 * * * *');
exception when insufficient_privilege then
  raise notice 'app.cron_backstop_schedule could not be recorded (parameter privilege denied): the schedule registered below is authoritative';
end $do$;

-- 2. THE FIX (ADR 0014's handoff): re-register directly. cron.schedule
--    replaces the existing job of the same name — a set GUC is not evidence
--    of a scheduled job, and this is the only line that moves the schedule.
select cron.schedule('analysis_recompute_backstop', '*/5 * * * *',
                      'select app.analysis_recompute_backstop()');

-- 3. THE POST-DEPLOY CHECK, run as part of this script so the operator sees
--    the evidence in the same output: both analysis jobs with their actual
--    schedules. When the P3.7 runbook exists, this query is its entry.
select jobname, schedule from cron.job where jobname like 'analysis%';
