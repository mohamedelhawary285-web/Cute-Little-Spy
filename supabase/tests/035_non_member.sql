-- pgTAP: a person with no membership, and `anon`, see nothing anywhere —
-- spec 001 T038, FR-004.
--
-- Table-driven over the catalogue (`tests.tenant_tables()`), so a table added
-- later is swept on the day it lands. The tenant is fully populated first and
-- that is asserted, so "sees nothing" is a withheld row, not an empty table.

begin;
select plan(9);

select tests.create_tenant('nm-acme', 'active') as acme \gset
select tests.populate_tenant(:'acme');
select is(tests.tables_without_rows(:'acme'), '{}'::text[],
  'the tenant holds a real row in every tenant-owned table');

-- A signed-in account that belongs to no tenant at all.
select tests.create_user('loner@nm.example') as loner \gset

-- ---------------------------------------------------------------------------
-- 2-6. the non-member
-- ---------------------------------------------------------------------------
select tests.authenticate_as('loner@nm.example');
select is(app.current_uid(), :'loner'::uuid, 'running as the non-member, policies engaged');
select is(tests.cross_tenant_offenders(:'acme', 'select'), '{}'::text[],
  'a non-member reads no row of any tenant-owned table');
select is(tests.cross_tenant_offenders(:'acme', 'insert'), '{}'::text[],
  'a non-member can file no row into any tenant-owned table');
select is(tests.cross_tenant_offenders(:'acme', 'update'), '{}'::text[],
  'a non-member updates no row of any tenant-owned table');
select is((select count(*) from public.tenants where id = :'acme'), 0::bigint,
  'a non-member cannot read the tenant row by its identifier');

-- ---------------------------------------------------------------------------
-- 7-9. anon
-- ---------------------------------------------------------------------------
-- `anon` holds no privilege on any of these tables (010_grants asserts the
-- grant side); this is the behavioural half. The sweep helpers live in the
-- harness schema, granted here for this transaction only.
select tests.act_as_operator();
grant usage on schema tests to anon;
grant execute on all functions in schema tests to anon;
set local role anon;
select is(current_user::text, 'anon'::text, 'running as anon');
select is(tests.cross_tenant_offenders(:'acme', 'select'), '{}'::text[],
  'anon reads no row of any tenant-owned table');
select is(tests.cross_tenant_offenders(:'acme', 'insert'), '{}'::text[],
  'anon can file no row into any tenant-owned table');

select * from finish();
rollback;
