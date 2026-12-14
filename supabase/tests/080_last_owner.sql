-- pgTAP: a tenant never loses its last Owner — spec 001 T071, FR-028, FR-030,
-- SC-008.
--
-- Run as clients through the policies, which is the path a person takes; the
-- migration-role cases live in `120_memberships.sql`.
--
-- The concurrent half of T071 — two owners each demoting the other at the
-- same moment, leaving exactly one — needs two sessions, which one pgTAP
-- transaction cannot hold. It is in
-- `apps/api/tests/integration/test_concurrent_guards.py`, against the same
-- guard (`app.tg_membership_change_guard`'s per-tenant advisory lock).

begin;
select plan(12);

select tests.create_user('o1@lo.example') as o1 \gset
select tests.create_user('o2@lo.example') as o2 \gset
select tests.create_user('ad@lo.example') as ad \gset
select tests.create_tenant('lo-acme', 'active') as t \gset
select tests.join(:'t', :'o1', 'owner');
select tests.join(:'t', :'ad', 'admin');

-- 1-2. one owner: neither downgraded nor removed, even by themselves
select tests.authenticate_as('o1@lo.example');
select throws_ok(
  format($$update public.memberships set role = 'admin' where tenant_id = %L and user_id = %L$$, :'t', :'o1'),
  'P0001'::char(5), NULL::text,
  'the last owner cannot be downgraded'::text);
select throws_ok(
  format($$delete from public.memberships where tenant_id = %L and user_id = %L$$, :'t', :'o1'),
  'P0001'::char(5), NULL::text,
  'the last owner cannot be removed'::text);

-- 3-5. an admin can neither re-role nor remove an owner, nor make one
select tests.authenticate_as('ad@lo.example');
select throws_ok(
  format($$update public.memberships set role = 'viewer' where tenant_id = %L and user_id = %L$$, :'t', :'o1'),
  '42501'::char(5), NULL::text,
  'an admin cannot re-role an owner'::text);
select throws_ok(
  format($$delete from public.memberships where tenant_id = %L and user_id = %L$$, :'t', :'o1'),
  '42501'::char(5), NULL::text,
  'an admin cannot remove an owner'::text);
select throws_ok(
  format($$update public.memberships set role = 'owner' where tenant_id = %L and user_id = %L$$, :'t', :'ad'),
  '42501'::char(5), NULL::text,
  'an admin cannot promote anyone, themselves included, to owner'::text);

-- 6-7. with two owners, both operations succeed
select tests.act_as_operator();
select tests.join(:'t', :'o2', 'owner');
select tests.authenticate_as('o1@lo.example');
select lives_ok(
  format($$update public.memberships set role = 'admin' where tenant_id = %L and user_id = %L$$, :'t', :'o2'),
  'with two owners, one owner can downgrade the other');
select is((select role::text from public.memberships where tenant_id = :'t' and user_id = :'o2'),
  'admin', 'and the downgrade landed');

-- 8-10. ... and the guard bites again the moment only one owner is left
select throws_ok(
  format($$update public.memberships set role = 'admin' where tenant_id = %L and user_id = %L$$, :'t', :'o1'),
  'P0001'::char(5), NULL::text,
  'back to one owner: that owner cannot be downgraded'::text);
select lives_ok(
  format($$update public.memberships set role = 'owner' where tenant_id = %L and user_id = %L$$, :'t', :'o2'),
  'an owner can promote a second owner');
select lives_ok(
  format($$delete from public.memberships where tenant_id = %L and user_id = %L$$, :'t', :'o2'),
  'with two owners, one owner can remove the other');

-- 11-12. the invariant, read at the end
select tests.act_as_operator();
select is((select count(*) from public.memberships where tenant_id = :'t' and role = 'owner'),
  1::bigint, 'exactly one owner remains');
select is((select user_id from public.memberships where tenant_id = :'t' and role = 'owner'),
  :'o1'::uuid, 'and it is the owner who acted');

select * from finish();
rollback;
