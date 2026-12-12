-- pgTAP: the catalogue guard — FR-005, SC-002, T022.
--
-- This is the test that is supposed to fail the day somebody adds a table and
-- forgets its policies. It did not: every check was a bare
-- `select count(*) = 0 as label`, which returns a row and never fails. Run
-- against the schema as first written it printed `f` for both checks — correctly
-- detecting that `audit_log` and `platform_audit_log` had no RLS at all, with
-- `grant select` to `authenticated` on both — and then exited green, because
-- pgTAP had been handed a plan of 2 and no assertions, so it reported
-- "No tests run!" rather than a failure.
--
-- Each check now names the offending tables in its diagnostic, so a failure says
-- which table is wrong instead of only that one is.

begin;
select plan(7);

-- ---------------------------------------------------------------------------
-- 1. RLS enabled on every table in public
-- ---------------------------------------------------------------------------
select is((select coalesce(string_agg(c.relname, ', ' order by c.relname), '')
             from pg_class c
            where c.relnamespace = 'public'::regnamespace
              and c.relkind = 'r'
              and not c.relrowsecurity),
          '',
          'every table in public has row level security enabled');

-- ---------------------------------------------------------------------------
-- 2. exactly four policies per table
-- ---------------------------------------------------------------------------
-- Exactly four, not "at least one": a table with three has a write path nobody
-- described, and a table with five has one that two policies disagree about.
select is((select coalesce(string_agg(c.relname || ' (' || n || ')', ', ' order by c.relname), '')
             from (select c.oid, c.relname,
                          (select count(*) from pg_policy p where p.polrelid = c.oid) as n
                     from pg_class c
                    where c.relnamespace = 'public'::regnamespace and c.relkind = 'r') c
            where c.n <> 4),
          '',
          'every table in public has exactly four policies');

-- ---------------------------------------------------------------------------
-- 3. policies follow the naming convention
-- ---------------------------------------------------------------------------
select is((select coalesce(string_agg(c.relname || '.' || p.polname, ', '
                                      order by c.relname, p.polname), '')
             from pg_class c join pg_policy p on p.polrelid = c.oid
            where c.relnamespace = 'public'::regnamespace
              and c.relkind = 'r'
              -- The name must also agree with `polcmd`, the command the policy
              -- actually governs: a policy named `<table>_select` that is in
              -- fact a DELETE policy, or a `FOR ALL` policy ('*') wearing one of
              -- these four names, is a lie the name check alone would pass.
              and not ((p.polname = c.relname || '_select' and p.polcmd = 'r')
                    or (p.polname = c.relname || '_insert' and p.polcmd = 'a')
                    or (p.polname = c.relname || '_update' and p.polcmd = 'w')
                    or (p.polname = c.relname || '_delete' and p.polcmd = 'd'))),
          '',
          'every policy is named <table>_select|insert|update|delete and its command matches');

-- ---------------------------------------------------------------------------
-- 4. every policy is TO authenticated, never TO public
-- ---------------------------------------------------------------------------
-- A policy left `TO public` applies to `anon` as well. `anon` cannot currently
-- reach these tables, so such a policy would be inert — and would become live
-- the moment anybody granted usage back.
select is((select coalesce(string_agg(c.relname || '.' || p.polname, ', '
                                      order by c.relname, p.polname), '')
             from pg_class c join pg_policy p on p.polrelid = c.oid
            where c.relnamespace = 'public'::regnamespace
              and c.relkind = 'r'
              and (p.polroles = array[0]::oid[]
                   or not (p.polroles @> array['authenticated'::regrole::oid]))),
          '',
          'every policy in public is granted TO authenticated');

-- ---------------------------------------------------------------------------
-- 5. every table is tenant-scoped, or is one of the eight named exceptions
-- ---------------------------------------------------------------------------
-- The allow-list is spelled out rather than derived, so adding a table to it is
-- a visible edit to this file and has to be argued for in review. The six
-- untenanted tables of data-model section 1, plus `tenants` itself — plus
-- `review_write_marks` (0047), the T039 intent marker: a transaction-local
-- mechanism row keyed by (backend pid, transaction id), carrying no business
-- data at all; a tenant_id on it would be meaningless, since the mark names
-- the WRITING TRANSACTION, not a tenant. Its posture is the strictest in the
-- schema: RLS with four deny policies and no grant of any kind to any client
-- role.
select is((select coalesce(string_agg(c.relname, ', ' order by c.relname), '')
             from pg_class c
            where c.relnamespace = 'public'::regnamespace
              and c.relkind = 'r'
              and not exists (select 1 from pg_attribute a
                               where a.attrelid = c.oid and a.attname = 'tenant_id'
                                 and a.attnum > 0 and not a.attisdropped)
              and c.relname not in ('tenants', 'profiles', 'platform_admins',
                                    'platform_audit_log', 'security_events',
                                    'auth_throttle', 'auth_throttle_pairs',
                                    'review_write_marks')),
          '',
          'every table carries tenant_id or is one of the eight named exceptions');

-- ---------------------------------------------------------------------------
-- 6. house rule 4 — tenant_id is immutable on every tenant-owned table
-- ---------------------------------------------------------------------------
select is((select coalesce(string_agg(c.relname, ', ' order by c.relname), '')
             from pg_class c
            where c.relnamespace = 'public'::regnamespace
              and c.relkind = 'r'
              and exists (select 1 from pg_attribute a
                           where a.attrelid = c.oid and a.attname = 'tenant_id'
                             and a.attnum > 0 and not a.attisdropped)
              -- Matched on `tgfoid`, the function the trigger actually calls,
              -- rather than on a substring of its definition: a trigger on a
              -- DIFFERENT function whose name merely contained this one would
              -- have satisfied the old form.
              --
              -- And `tgenabled` must be 'O' or 'A', because a trigger turned
              -- off with ALTER TABLE ... DISABLE TRIGGER still has a row in
              -- pg_trigger and still reports the same definition. The old form
              -- passed on a table whose guard had been disabled, which is the
              -- one state this assertion exists to find.
              and not exists (select 1 from pg_trigger g
                               where g.tgrelid = c.oid and not g.tgisinternal
                                 and g.tgfoid = 'app.tg_tenant_id_immutable'::regproc
                                 and g.tgenabled in ('O', 'A'))),
          '',
          'every tenant-owned table has the tenant_id immutability trigger, enabled');

-- ---------------------------------------------------------------------------
-- 7. the fixtures never become part of the product
-- ---------------------------------------------------------------------------
-- 000_setup.sql's header states this is asserted here. It was not, so the claim
-- went unchecked; a fixture table would have been invisible to every other
-- assertion in this file, all of which scope themselves to `public`.
select is((select count(*) from pg_class c
            where c.relnamespace = 'tests'::regnamespace and c.relkind = 'r'),
          0::bigint,
          'the tests schema holds no tables, only fixture functions');

select * from finish();
rollback;
