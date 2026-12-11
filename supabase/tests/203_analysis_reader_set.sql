-- pgTAP: the narrowed analysis reader set and app.analysis_touch_read —
-- spec 010 T017e, FR-022, FR-021. contracts/sql-interface.md §10.
--
-- The central assertion of this file is the Field Supervisor one. Every
-- market-data table uses app.is_member(tenant_id) for select, which is TRUE
-- for a Field Supervisor; a snapshot is a tenant-wide aggregate, so reusing
-- that predicate here would hand a region-scoped user the whole tenant's
-- figures in one row. FR-022 forbids exactly that, and research R7 is why the
-- policy names four roles instead. If someone "tidies" the policy back to
-- app.is_member, assertions 5 and 6 are what fail.
--
-- Assertions 16-19 are T054a, added once app.analysis_compute (0037) and the
-- invalidation functions (0038) existed. They are the ones that matter most in
-- this file: app.analysis_compute is SECURITY DEFINER, so the aggregates it
-- calls read as its owner and RLS does not filter them. p_tenant_id is the
-- only isolation on that path, and assertion 16 is the single test standing
-- between a member of one tenant and another tenant's figures.

begin;
select plan(19);

-- ---------------------------------------------------------------------------
-- Fixtures. Owners are seeded before any authenticate_as, per 000_setup.sql's
-- note on app.tg_membership_change_guard.
-- ---------------------------------------------------------------------------
select tests.create_user('own@rs-a.example')    as owner_a   \gset
select tests.create_user('admin@rs-a.example')  as admin_a   \gset
select tests.create_user('analyst@rs-a.example') as analyst_a \gset
select tests.create_user('viewer@rs-a.example') as viewer_a  \gset
select tests.create_user('fs@rs-a.example')     as fs_a      \gset
select tests.create_user('outsider@rs.example') as outsider  \gset
select tests.create_user('own@rs-b.example')    as owner_b   \gset
select tests.create_user('own@rs-s.example')    as owner_s   \gset

select tests.create_tenant('rs-acme')              as acme      \gset
select tests.create_tenant('rs-other')             as other     \gset
select tests.create_tenant('rs-susp', 'suspended') as suspended \gset

select tests.join(:'acme', :'owner_a',   'owner');
select tests.join(:'acme', :'admin_a',   'admin');
select tests.join(:'acme', :'analyst_a', 'analyst');
select tests.join(:'acme', :'viewer_a',  'viewer');
select tests.join(:'acme', :'fs_a',      'field_supervisor');
select tests.join(:'other', :'owner_b',  'owner');
select tests.join(:'suspended', :'owner_s', 'owner');

-- Seeded as the table owner: no client role holds a write grant, which is
-- itself asserted in 200_analysis_snapshots. last_read_at is backdated so the
-- touch_read assertions can show it advancing.
insert into public.analysis_snapshots
       (tenant_id, view_kind, filter_hash, filters, payload, record_counts,
        computed_ms, last_read_at)
values (:'acme',      'comparison', repeat('a', 64), '{}'::jsonb, '{}'::jsonb, '{}'::jsonb, 1,
        now() - interval '10 days'),
       (:'other',     'comparison', repeat('b', 64), '{}'::jsonb, '{}'::jsonb, '{}'::jsonb, 1,
        now() - interval '10 days'),
       (:'suspended', 'comparison', repeat('c', 64), '{}'::jsonb, '{}'::jsonb, '{}'::jsonb, 1,
        now() - interval '10 days');
-- The tenant-wide (company_id NULL) fx_rate dependency, for the three
-- snapshots this file created.
--
-- Scoped to this file's own tenants and made idempotent on purpose. The
-- original statement took EVERY snapshot in the table, which broke in two
-- ways the moment the database was not empty: it wrote dependency rows into
-- tenants the file does not own, and it collided with the
-- (tenant_id, snapshot_id, dimension, company_id) unique constraint -- which
-- is UNIQUE NULLS NOT DISTINCT, so the NULL company_id participates -- for
-- any snapshot that already had an fx_rate dependency. Such a snapshot is
-- exactly what app.analysis_compute writes, so running the pytest gate
-- first and this file second aborted the whole file on a duplicate key.
-- `on conflict do nothing` keeps the intent (each of this file's snapshots
-- HAS an fx_rate dependency) and makes the file re-runnable against a
-- database that already holds computed snapshots.
insert into public.analysis_snapshot_deps (tenant_id, snapshot_id, dimension, company_id)
select tenant_id, id, 'fx_rate', null
  from public.analysis_snapshots
 where tenant_id in (:'acme', :'other', :'suspended')
on conflict do nothing;

select id as snap_a from public.analysis_snapshots where tenant_id = :'acme'  \gset
select id as snap_b from public.analysis_snapshots where tenant_id = :'other' \gset

-- ---------------------------------------------------------------------------
-- 1-4. the four permitted roles each read the snapshot
-- ---------------------------------------------------------------------------
select tests.authenticate_as('own@rs-a.example');
select is((select count(*) from public.analysis_snapshots where tenant_id = :'acme'),
          1::bigint, 'an Owner reads the snapshot');
select tests.authenticate_as('admin@rs-a.example');
select is((select count(*) from public.analysis_snapshots where tenant_id = :'acme'),
          1::bigint, 'an Admin reads it');
select tests.authenticate_as('analyst@rs-a.example');
select is((select count(*) from public.analysis_snapshots where tenant_id = :'acme'),
          1::bigint, 'an Analyst reads it');
select tests.authenticate_as('viewer@rs-a.example');
select is((select count(*) from public.analysis_snapshots where tenant_id = :'acme'),
          1::bigint, 'a Viewer reads it -- the dashboard is a Viewer surface (US10)');

-- ---------------------------------------------------------------------------
-- 5-6. the Field Supervisor is refused BOTH tables (FR-022, research R7).
-- app.is_member would be true for this user; app.has_role with the four named
-- roles is not.
-- ---------------------------------------------------------------------------
select tests.authenticate_as('fs@rs-a.example');
select is((select count(*) from public.analysis_snapshots where tenant_id = :'acme'),
          0::bigint,
          'a Field Supervisor reads NO snapshot in their own tenant (FR-022)');
select is((select count(*) from public.analysis_snapshot_deps where tenant_id = :'acme'),
          0::bigint,
          'nor any dependency row -- those disclose which competitors are tracked');

-- ---------------------------------------------------------------------------
-- 7. a member of no tenant reads nothing
-- ---------------------------------------------------------------------------
select tests.authenticate_as('outsider@rs.example');
select is((select count(*) from public.analysis_snapshots), 0::bigint,
          'a non-member reads no snapshot anywhere');

-- ---------------------------------------------------------------------------
-- 8. FR-021: a suspended tenant's own Owner is refused. app.has_role joins
-- tenants on status = 'active', so suspension closes the aggregate too.
-- ---------------------------------------------------------------------------
select tests.authenticate_as('own@rs-s.example');
select is((select count(*) from public.analysis_snapshots where tenant_id = :'suspended'),
          0::bigint,
          'a suspended tenant''s Owner reads no snapshot (FR-021)');

-- ---------------------------------------------------------------------------
-- 9-12. function privileges (contract §5 rule 1a). Catalog checks rather than
-- a role switch, the same way 010_grants.sql tests anon.
-- ---------------------------------------------------------------------------
select ok(not has_function_privilege('anon', 'app.analysis_touch_read(uuid,uuid)', 'execute'),
          'anon holds no EXECUTE on app.analysis_touch_read');
select ok(not has_function_privilege('anon', 'app.analysis_dep_pairs(app.analysis_view_kind,jsonb)', 'execute'),
          'anon holds no EXECUTE on app.analysis_dep_pairs');
select ok(not has_function_privilege('authenticated', 'app.analysis_dep_pairs(app.analysis_view_kind,jsonb)', 'execute'),
          'nor does authenticated -- no client needs it, so none is granted it');
select ok((select bool_and(not has_function_privilege('public', p.oid, 'execute'))
             from pg_proc p join pg_namespace n on n.oid = p.pronamespace
            where n.nspname = 'app'
              and p.proname in ('analysis_filter_hash','analysis_period_bounds',
                                'analysis_dep_pairs','analysis_touch_read')),
          'PUBLIC holds no EXECUTE on any function this spec created -- the default '
          'grant is revoked by name, since 0015''s blanket revoke cannot reach a later function');

-- ---------------------------------------------------------------------------
-- 13-15. app.analysis_touch_read: the authorized write path, and its guard.
-- ---------------------------------------------------------------------------
select tests.authenticate_as('own@rs-a.example');
select lives_ok(
  format($$select app.analysis_touch_read(%L, %L)$$, :'acme', :'snap_a'),
  'an Owner stamps their own snapshot''s last_read_at');
select ok((select last_read_at > now() - interval '1 minute'
             from public.analysis_snapshots where id = :'snap_a'),
          'and the backdated timestamp actually advanced');

-- The guard: p_tenant_id is the only isolation on a definer path, because a
-- nested call does not carry the caller's RLS. A tenant-A Owner naming tenant
-- B must be refused outright, not quietly ignored -- and must not learn
-- whether B's snapshot exists.
select throws_ok(
  format($$select app.analysis_touch_read(%L, %L)$$, :'other', :'snap_b'),
  '42501'::char(5), NULL::text,
  'a tenant-A Owner calling touch_read for tenant B is refused 42501'::text);

-- ---------------------------------------------------------------------------
-- 16-17. T054a: the caller guard on the definer path. A tenant-A Owner naming
-- tenant B must be refused outright AND leave B with nothing -- no snapshot,
-- no dependency row, no queued job. A guard that refused but had already
-- written would still have computed B's figures into B's tenant.
-- ---------------------------------------------------------------------------
select tests.authenticate_as('own@rs-a.example');
select throws_ok(
  format($$select app.analysis_compute(%L, 'comparison',
            '{"competitor_ids":[],"granularity":"month","period_start":"2026-01-01"}'::jsonb)$$,
         :'other'),
  '42501'::char(5), NULL::text,
  'a tenant-A Owner calling app.analysis_compute with tenant B''s id is refused 42501'::text);
select is((select count(*) from public.analysis_snapshots
            where tenant_id = :'other' and filter_hash <> repeat('b', 64)),
          0::bigint,
          'and tenant B gained no snapshot -- the guard runs before any read or write');

-- ---------------------------------------------------------------------------
-- 18-19. T054a: neither invalidation entry point is reachable from a client.
-- Each takes a tenant id and stales that tenant's snapshots, so an EXECUTE
-- here would be a cross-tenant invalidation primitive: any member could stale
-- another tenant's figures and enqueue work for it.
-- ---------------------------------------------------------------------------
select ok((select bool_and(not has_function_privilege(r.rolname, p.oid, 'execute'))
             from pg_proc p
             join pg_namespace n on n.oid = p.pronamespace
            cross join (select unnest(array['authenticated','anon']) as rolname) r
            where n.nspname = 'app'
              and p.proname in ('invalidate_analysis_snapshots',
                                'invalidate_analysis_snapshots_all')),
          'neither invalidation entry point holds EXECUTE for authenticated or anon');
-- The enqueue path became a client surface in migration 42 -- FR-030's
-- computing answer calls it as authenticated -- so its isolation can no
-- longer be the absence of a grant: it is the role-keyed caller guard the
-- function now carries. The caller here is a member of tenant A naming
-- tenant B, which the guard refuses exactly as analysis_compute does;
-- 208 holds that guard's full regression.
select throws_ok(
  format($$select app.enqueue_analysis_recompute(%L, 'comparison', repeat('a', 64))$$, :'other'),
  '42501'::char(5), NULL::text,
  'the enqueue path is guarded, not unreachable -- a client cannot queue work for another tenant');

select * from finish();
rollback;
