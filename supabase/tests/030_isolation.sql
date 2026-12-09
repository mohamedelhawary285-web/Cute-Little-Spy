-- pgTAP: cross-tenant isolation — US1, FR-001, FR-002, FR-006, SC-002.
--
-- Two faults made the previous version of this file prove nothing:
--
--  1. It aborted on its fifth statement. `select tests.create_user(...) as alice_id`
--     names a column in a result set; the next statement cannot see it, so
--     `tests.join(tenant_a_id, alice_id, 'owner')` failed with
--     `column "tenant_a_id" does not exist` and every later statement died with
--     the transaction.
--
--  2. Had it run, it would still have passed on a database with RLS switched
--     off entirely: it asserted `count(*) = 0` over tenant-B rows without ever
--     inserting any tenant-B data. Zero rows visible because none exist is not
--     isolation.
--
-- So: identifiers are held in psql variables across statements, tenant B is
-- given a real row in every tenant-owned table, and the suite asserts that the
-- role switch actually happened before it trusts a single negative result.

begin;
select plan(13);

-- ---------------------------------------------------------------------------
-- Fixtures, built before any role switch (the builders are security definer)
-- ---------------------------------------------------------------------------
select tests.create_user('alice@tenant-a.example') as alice_id \gset
select tests.create_user('bob@tenant-b.example')   as bob_id   \gset
select tests.create_tenant('tenant-a', 'active')   as tenant_a \gset
select tests.create_tenant('tenant-b', 'active')   as tenant_b \gset

select tests.join(:'tenant_a', :'alice_id', 'owner');
select tests.join(:'tenant_b', :'bob_id',   'owner');

-- Tenant B gets a row in every tenant-owned table, so each negative below is a
-- row that exists and is withheld, not a row that was never there.
insert into public.regions (tenant_id, name_en, name_ar, country)
  values (:'tenant_b', 'B Region', 'منطقة ب', 'SA');
insert into public.invitations (tenant_id, email, role, token_hash, expires_at)
  values (:'tenant_b', 'invitee@tenant-b.example', 'viewer',
          sha256('b-token'::bytea), now() + interval '1 day');
select audit.write(:'tenant_b', 'tenant.create', 'tenant', :'tenant_b');

-- A field supervisor in tenant B with a live assignment, for user_assignments.
select tests.create_user('sup@tenant-b.example') as sup_id \gset
select tests.join(:'tenant_b', :'sup_id', 'field_supervisor');
insert into public.user_assignments (tenant_id, user_id, scope_type, region_id)
  select :'tenant_b', :'sup_id', 'region', r.id
    from public.regions r where r.tenant_id = :'tenant_b' limit 1;

-- ---------------------------------------------------------------------------
-- 1-2. the role switch, asserted before anything is concluded from a zero
-- ---------------------------------------------------------------------------
-- RLS is not applied to a table's owner. A suite that forgets the switch passes
-- every assertion below without engaging a single policy.
select tests.authenticate_as('alice@tenant-a.example');

select is(current_user::text, 'authenticated'::text,
          'the session is running as authenticated, so policies apply');
select is(app.current_uid(), :'alice_id'::uuid,
          'app.current_uid() resolves to alice from the JWT claims');

-- ---------------------------------------------------------------------------
-- 3-7. reads: alice sees none of tenant B
-- ---------------------------------------------------------------------------
select is((select count(*) from public.regions where tenant_id = :'tenant_b'),
          0::bigint, 'alice cannot read tenant B regions');
select is((select count(*) from public.invitations where tenant_id = :'tenant_b'),
          0::bigint, 'alice cannot read tenant B invitations');
select is((select count(*) from public.user_assignments where tenant_id = :'tenant_b'),
          0::bigint, 'alice cannot read tenant B assignments');
select is((select count(*) from public.audit_log where tenant_id = :'tenant_b'),
          0::bigint, 'alice cannot read tenant B audit rows');
select is((select count(*) from public.memberships where tenant_id = :'tenant_b'),
          0::bigint, 'alice cannot read tenant B memberships');

-- And she can see her own tenant, so the negatives above are isolation rather
-- than a policy that denies everything.
select is((select count(*) from public.memberships where tenant_id = :'tenant_a'),
          1::bigint, 'alice can read her own tenant membership');

-- ---------------------------------------------------------------------------
-- 8-10. writes into tenant B are refused
-- ---------------------------------------------------------------------------
-- `insert` carries no `WITH CHECK` that alice can satisfy for tenant B, so the
-- row is refused by the policy rather than silently filed under her own tenant.
select throws_ok(
  format('insert into public.regions (tenant_id, name_en, name_ar, country)
          values (%L, %L, %L, %L)', :'tenant_b', 'Injected', 'مدخل', 'SA'),
  '42501'::char(5), NULL::text,
  'alice cannot insert a region into tenant B'::text);

select throws_ok(
  format('insert into public.invitations (tenant_id, email, role, token_hash, expires_at)
          values (%L, %L, %L, sha256(%L::bytea), now() + interval ''1 day'')',
         :'tenant_b', 'x@tenant-b.example', 'viewer', 'another'),
  '42501'::char(5), NULL::text,
  'alice cannot invite into tenant B'::text);

-- update and delete find no row to act on rather than raising: the USING clause
-- filters them out first. The check has to be made as a role that can SEE tenant
-- B, though — alice cannot, so a read as alice would report zero 'Hijacked' rows
-- whether or not the update had landed. The blanket form (no WHERE, no RETURNING)
-- also proves it is the USING clause, not a mismatched filter, that spares tenant B.
select lives_ok(
  $$update public.regions set name_en = 'Hijacked'$$,
  'a blanket update runs, and RLS confines it to the caller''s own tenant');
reset role;
select is((select name_en from public.regions where tenant_id = :'tenant_b'),
          'B Region',
          'tenant B''s region is untouched, read as the unfiltered setup role');
select tests.authenticate_as('alice@tenant-a.example');

-- ---------------------------------------------------------------------------
-- 11. a tenant id alone grants nothing
-- ---------------------------------------------------------------------------
-- `tenants_select` uses `has_membership`, so knowing tenant B's uuid is not a
-- way to read tenant B's row.
select is((select count(*) from public.tenants where id = :'tenant_b'),
          0::bigint, 'alice cannot read the tenant B row by its identifier');

select * from finish();
rollback;
