-- pgTAP: a suspended tenant's members read no business data, but can still
-- read that the tenant is suspended — spec 001 T048, FR-011, SC-004.
--
-- `is_member` requires an active tenant and gates every business table;
-- `has_membership` ignores status and gates the `tenants` row, so a member can
-- be shown WHY they are locked out (D38). The one row a member keeps is their
-- own membership, which `/me` needs to render the suspended tenant at all; it
-- is asserted to be exactly that row and nothing more.

begin;
select plan(8);

select tests.create_tenant('sus-acme', 'active') as t \gset
select tests.populate_tenant(:'t');
select tests.create_user('ow@sus.example') as ow \gset
select tests.create_user('vw@sus.example') as vw \gset
select tests.join(:'t', :'ow', 'owner');
select tests.join(:'t', :'vw', 'viewer');
select is(tests.tables_without_rows(:'t'), '{}'::text[],
  'the tenant holds a real row in every tenant-owned table');

-- 2. Control, while ACTIVE: the owner does read business data, so the
-- negatives below are the suspension and not a member who reads nothing.
select tests.authenticate_as('ow@sus.example');
select ok(array_length(tests.cross_tenant_offenders(:'t', 'select'), 1) > 1,
  'control: while active, the owner reads rows across the tenant''s tables');

select tests.act_as_operator();
update public.tenants set status = 'suspended' where id = :'t';

-- 3-5. the owner of a suspended tenant
select tests.authenticate_as('ow@sus.example');
select is(tests.cross_tenant_offenders(:'t', 'select'),
  array['memberships -> rows:1']::text[],
  'suspended: the owner reads no business table; only their own membership row remains');
select is((select user_id from public.memberships where tenant_id = :'t'), :'ow'::uuid,
  'the one membership row visible is the caller''s own');
select is((select status::text from public.tenants where id = :'t'), 'suspended',
  'the owner can still read that the tenant is suspended');

-- 6-7. a viewer of the same suspended tenant
select tests.authenticate_as('vw@sus.example');
select is(tests.cross_tenant_offenders(:'t', 'select'),
  array['memberships -> rows:1']::text[],
  'suspended: a viewer reads no business table either');
select is((select status::text from public.tenants where id = :'t'), 'suspended',
  'the viewer can still read that the tenant is suspended');

-- 8. writes are refused too: suspension is not read-only, it is closed.
select tests.authenticate_as('ow@sus.example');
select is(tests.cross_tenant_offenders(:'t', 'insert'), '{}'::text[],
  'suspended: the owner can file no row into any tenant-owned table');

select * from finish();
rollback;
