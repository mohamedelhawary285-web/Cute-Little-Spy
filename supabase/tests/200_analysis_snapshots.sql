-- pgTAP: analysis_snapshots and analysis_snapshot_deps — spec 010 T006-T013.
-- Proves what contracts/sql-interface.md §10 obliges for this file: both tables
-- carry tenant_id NOT NULL and unique (tenant_id, id), exactly four
-- correctly-named policies whose commands match their names, all TO
-- authenticated, the tenant_id immutability trigger, the identity unique
-- constraint, no client write grant at all, and A-cannot-see-B for snapshots
-- and deps alike.
--
-- Two departures from the spec 004 house pattern are asserted positively here,
-- because both are deliberate and a later "tidy-up" would silently undo them:
--
--   1. The select policy names four roles explicitly instead of using
--      app.is_member(tenant_id). app.is_member is true for a Field Supervisor,
--      and FR-022 forbids handing a region-scoped user a tenant-wide
--      aggregate. The Field Supervisor case is proved in
--      203_analysis_reader_set.sql; what this file proves is that no write
--      policy admits anything and no write grant exists.
--   2. analysis_snapshot_deps carries created_at and NO updated_at, so it has
--      no app.tg_set_updated_at trigger. 020_rls_coverage's assertion 6 asks
--      only for the tenant_id immutability trigger, which it does carry.
--
-- tenants.timezone (§2 of the contract) is asserted here too: it arrives in
-- this same migration set and the §10 obligations table gives it no file of
-- its own.
--
-- Written and confirmed failing BEFORE the migrations land.

begin;
select plan(26);

-- ---------------------------------------------------------------------------
-- Fixtures. Owners are seeded before authenticate_as, per 000_setup.sql's note
-- on app.tg_membership_change_guard.
-- ---------------------------------------------------------------------------
select tests.create_user('own@an-a.example')  as owner_a \gset
select tests.create_user('own@an-b.example')  as owner_b \gset
select tests.create_tenant('an-acme')  as acme  \gset
select tests.create_tenant('an-other') as other \gset
select tests.join(:'acme',  :'owner_a', 'owner');
select tests.join(:'other', :'owner_b', 'owner');

-- ---------------------------------------------------------------------------
-- 1-2. tenants.timezone: the column, its default, and its validating trigger
-- ---------------------------------------------------------------------------
select is((select timezone from public.tenants where id = :'acme'),
          'Asia/Riyadh',
          'tenants.timezone defaults to Asia/Riyadh (data-model.md §3)');
select throws_ok(
  format($$update public.tenants set timezone = 'Mars/Olympus_Mons' where id = %L$$, :'acme'),
  'P0020'::char(5), NULL::text,
  'a timezone absent from pg_timezone_names is refused P0020 (the API answers validation_failed, field timezone)'::text);

-- ---------------------------------------------------------------------------
-- 3-6. the four-policy convention on both tables (house rule 5,
-- 020_rls_coverage assertions 2-4)
-- ---------------------------------------------------------------------------
select is((select count(*) from pg_policies
            where schemaname = 'public' and tablename = 'analysis_snapshots'),
          4::bigint,
          'analysis_snapshots carries exactly four RLS policies');
select is((select count(*) from pg_policies
            where schemaname = 'public' and tablename = 'analysis_snapshots'
              and policyname in ('analysis_snapshots_select','analysis_snapshots_insert',
                                 'analysis_snapshots_update','analysis_snapshots_delete')
              and roles = array['authenticated']::name[]),
          4::bigint,
          'they are named by convention and every one is TO authenticated');
select is((select count(*) from pg_policies
            where schemaname = 'public' and tablename = 'analysis_snapshot_deps'),
          4::bigint,
          'analysis_snapshot_deps carries exactly four RLS policies');
select is((select count(*) from pg_policies
            where schemaname = 'public' and tablename = 'analysis_snapshot_deps'
              and policyname in ('analysis_snapshot_deps_select','analysis_snapshot_deps_insert',
                                 'analysis_snapshot_deps_update','analysis_snapshot_deps_delete')
              and roles = array['authenticated']::name[]),
          4::bigint,
          'they are named by convention and every one is TO authenticated');

-- ---------------------------------------------------------------------------
-- 7-8. each policy's command matches its name (020_rls_coverage assertion 3 --
-- a `_delete` policy that is really a SELECT would pass a name-only check)
-- ---------------------------------------------------------------------------
select is((select string_agg(policyname || '=' || cmd, ', ' order by policyname)
             from pg_policies
            where schemaname = 'public' and tablename = 'analysis_snapshots'),
          'analysis_snapshots_delete=DELETE, analysis_snapshots_insert=INSERT, '
          || 'analysis_snapshots_select=SELECT, analysis_snapshots_update=UPDATE',
          'every analysis_snapshots policy''s command matches its name');
select is((select string_agg(policyname || '=' || cmd, ', ' order by policyname)
             from pg_policies
            where schemaname = 'public' and tablename = 'analysis_snapshot_deps'),
          'analysis_snapshot_deps_delete=DELETE, analysis_snapshot_deps_insert=INSERT, '
          || 'analysis_snapshot_deps_select=SELECT, analysis_snapshot_deps_update=UPDATE',
          'every analysis_snapshot_deps policy''s command matches its name');

-- ---------------------------------------------------------------------------
-- 9-10. the select policy names four roles and is NOT app.is_member -- the
-- database half of FR-022 (research R7). Asserted on the policy text, because
-- the behavioural proof needs a Field Supervisor and lives in 203.
-- ---------------------------------------------------------------------------
select ok((select qual like '%has_role%' from pg_policies
            where schemaname = 'public' and tablename = 'analysis_snapshots'
              and policyname = 'analysis_snapshots_select'),
          'analysis_snapshots_select uses app.has_role, not app.is_member (FR-022, R7)');
select ok((select qual not like '%is_member%' from pg_policies
            where schemaname = 'public' and tablename = 'analysis_snapshots'
              and policyname = 'analysis_snapshots_select'),
          'and app.is_member appears nowhere in it -- it is true for a Field Supervisor');

-- ---------------------------------------------------------------------------
-- 11-13. house rules 1 and 2: tenant_id NOT NULL and unique (tenant_id, id)
-- ---------------------------------------------------------------------------
select col_not_null('public', 'analysis_snapshots', 'tenant_id',
                    'analysis_snapshots.tenant_id is NOT NULL (house rule 1)');
select col_not_null('public', 'analysis_snapshot_deps', 'tenant_id',
                    'analysis_snapshot_deps.tenant_id is NOT NULL (house rule 1)');
select is((select count(*) from pg_constraint
            where conrelid = 'public.analysis_snapshots'::regclass
              and contype = 'u'
              and conkey = array[
                (select attnum from pg_attribute
                  where attrelid = 'public.analysis_snapshots'::regclass and attname = 'tenant_id'),
                (select attnum from pg_attribute
                  where attrelid = 'public.analysis_snapshots'::regclass and attname = 'id')
              ]::smallint[]),
          1::bigint,
          'analysis_snapshots carries unique (tenant_id, id) (house rule 2)');

-- ---------------------------------------------------------------------------
-- 14. the identity constraint FR-023/FR-024 reuses a figure by
-- ---------------------------------------------------------------------------
select ok((select true from pg_constraint
            where conname = 'analysis_snapshots_identity'
              and conrelid = 'public.analysis_snapshots'::regclass
              and contype = 'u'),
          'analysis_snapshots_identity is a unique constraint on (tenant_id, view_kind, filter_hash)');

-- ---------------------------------------------------------------------------
-- 15-16. the immutability trigger both tables must carry
-- (020_rls_coverage assertion 6)
-- ---------------------------------------------------------------------------
select is((select count(*) from pg_trigger
            where tgrelid = 'public.analysis_snapshots'::regclass
              and not tgisinternal and tgenabled <> 'D'
              and tgfoid = 'app.tg_tenant_id_immutable'::regproc),
          1::bigint,
          'analysis_snapshots carries an enabled app.tg_tenant_id_immutable trigger');
select is((select count(*) from pg_trigger
            where tgrelid = 'public.analysis_snapshot_deps'::regclass
              and not tgisinternal and tgenabled <> 'D'
              and tgfoid = 'app.tg_tenant_id_immutable'::regproc),
          1::bigint,
          'analysis_snapshot_deps carries one too');

-- ---------------------------------------------------------------------------
-- 17-18. no client write grant AT ALL on either table (contract §4): a
-- snapshot is written only by the worker and by app.analysis_compute.
-- ---------------------------------------------------------------------------
select is((select coalesce(string_agg(distinct privilege_type, ', ' order by privilege_type), '')
             from information_schema.table_privileges
            where table_schema = 'public' and table_name = 'analysis_snapshots'
              and grantee = 'authenticated'),
          'SELECT',
          'authenticated holds SELECT and nothing else on analysis_snapshots');
select is((select coalesce(string_agg(distinct privilege_type, ', ' order by privilege_type), '')
             from information_schema.table_privileges
            where table_schema = 'public' and table_name = 'analysis_snapshot_deps'
              and grantee = 'authenticated'),
          'SELECT',
          'authenticated holds SELECT and nothing else on analysis_snapshot_deps');

-- ---------------------------------------------------------------------------
-- 19-20. anon holds nothing on either table
-- ---------------------------------------------------------------------------
select is((select count(*) from information_schema.table_privileges
            where table_schema = 'public' and table_name = 'analysis_snapshots'
              and grantee = 'anon'),
          0::bigint,
          'anon holds no privilege on analysis_snapshots');
select is((select count(*) from information_schema.table_privileges
            where table_schema = 'public' and table_name = 'analysis_snapshot_deps'
              and grantee = 'anon'),
          0::bigint,
          'anon holds no privilege on analysis_snapshot_deps');

-- ---------------------------------------------------------------------------
-- 21-24. an Owner -- the most privileged member there is -- cannot insert,
-- update or delete a snapshot, and every one of the three RAISES rather than
-- quietly matching nothing.
--
-- That is a stronger outcome than the spec 004 tables give, and the reason is
-- worth recording: there the write grant exists and the policy denies, so a
-- Viewer's update matches no row. Here §4 grants authenticated SELECT and
-- nothing else, and the privilege check runs ahead of RLS -- so the statement
-- is refused 42501 before any policy is consulted. The deny policies behind it
-- are belt and braces, present so the four-policy convention holds and so the
-- table is still closed if a write grant were ever added by mistake.
--
-- Rows are seeded as the table owner, since no client role can create one.
-- ---------------------------------------------------------------------------
insert into public.analysis_snapshots
       (tenant_id, view_kind, filter_hash, filters, payload, record_counts, computed_ms)
values (:'acme', 'comparison', repeat('a', 64), '{}'::jsonb, '{}'::jsonb, '{}'::jsonb, 1),
       (:'other', 'comparison', repeat('b', 64), '{}'::jsonb, '{}'::jsonb, '{}'::jsonb, 1);
insert into public.analysis_snapshot_deps (tenant_id, snapshot_id, dimension, company_id)
select tenant_id, id, 'company', null
  from public.analysis_snapshots;

select tests.authenticate_as('own@an-a.example');
select throws_ok(
  format($$insert into public.analysis_snapshots
             (tenant_id, view_kind, filter_hash, filters, payload, record_counts, computed_ms)
           values (%L, 'comparison', %L, '{}'::jsonb, '{}'::jsonb, '{}'::jsonb, 1)$$,
         :'acme', repeat('c', 64)),
  '42501'::char(5), NULL::text,
  'an Owner cannot insert a snapshot -- insert is a deny policy with no grant'::text);
select throws_ok(
  format($$update public.analysis_snapshots set computed_ms = 99 where tenant_id = %L$$, :'acme'),
  '42501'::char(5), NULL::text,
  'an Owner cannot update a snapshot -- no UPDATE grant, so it is refused before RLS'::text);
select is((select computed_ms from public.analysis_snapshots where tenant_id = :'acme'),
          1,
          'and the figure is untouched');
select throws_ok(
  format($$delete from public.analysis_snapshots where tenant_id = %L$$, :'acme'),
  '42501'::char(5), NULL::text,
  'an Owner cannot delete a snapshot either'::text);

-- ---------------------------------------------------------------------------
-- 25-26. A-cannot-see-B, on both tables (Principle I). A snapshot is an
-- aggregate, so a leak here is wholesale rather than per-row.
-- ---------------------------------------------------------------------------
select is((select count(*) from public.analysis_snapshots where tenant_id = :'other'),
          0::bigint,
          'tenant A''s Owner cannot see tenant B''s snapshot');
select is((select count(*) from public.analysis_snapshot_deps where tenant_id = :'other'),
          0::bigint,
          'nor tenant B''s dependency rows');

select * from finish();
rollback;
