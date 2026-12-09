-- pgTAP: memberships and their four guards — T015, FR-023, FR-024, FR-028,
-- FR-030, FR-036a, and data-model section 6.

begin;
select plan(18);

select tests.create_user('o1@mem.example')  as o1  \gset
select tests.create_user('o2@mem.example')  as o2  \gset
select tests.create_user('an@mem.example')  as an  \gset
select tests.create_user('fs@mem.example')  as fs  \gset
select tests.create_user('pa@mem.example')  as pa  \gset
select tests.create_tenant('mem-acme', 'active') as acme \gset

select tests.join(:'acme', :'o1', 'owner');
select tests.join(:'acme', :'o2', 'owner');
select tests.join(:'acme', :'an', 'analyst');
select tests.join(:'acme', :'fs', 'field_supervisor');

insert into public.regions (tenant_id, name_en, name_ar, country)
  values (:'acme', 'North', 'الشمال', 'SA');
insert into public.user_assignments (tenant_id, user_id, scope_type, region_id)
  select :'acme', :'fs', 'region', r.id from public.regions r
   where r.tenant_id = :'acme' limit 1;
-- Held onto so the row can be followed by identity through demotion and
-- re-promotion: FR-036a withdraws an assignment by setting `revoked_at`, not by
-- deleting it, and a live-count of zero alone cannot tell those two apart.
select id as asg_id from public.user_assignments
 where tenant_id = :'acme' and user_id = :'fs'  \gset

-- ---------------------------------------------------------------------------
-- 1-3. FR-028: the last owner, under the guard that could not run
-- ---------------------------------------------------------------------------
-- `app.tg_membership_change_guard` counted owners with
-- `select count(*) ... for update`, which Postgres rejects outright
-- ("FOR UPDATE is not allowed with aggregate functions"). Every owner change
-- raised 0A000, so demoting a spare owner was impossible AND the last-owner
-- rule never evaluated. Both halves are asserted here.
select tests.authenticate_as('o1@mem.example');

select lives_ok(
  format('update public.memberships set role = ''admin'' where user_id = %L', :'o2'),
  'one of two owners can be demoted');
select is((select count(*) from public.memberships
            where tenant_id = :'acme' and role = 'owner'),
          1::bigint,
          'one owner remains');

select throws_ok(
  format('update public.memberships set role = ''admin'' where user_id = %L', :'o1'),
  'P0001'::char(5), NULL::text,
  'the last owner cannot be demoted: P0001, not a raw 0A000'::text);

-- ---------------------------------------------------------------------------
-- 4. the last owner cannot be removed either
-- ---------------------------------------------------------------------------
select throws_ok(
  format('delete from public.memberships where user_id = %L', :'o1'),
  'P0001'::char(5), NULL::text,
  'the last owner cannot be deleted'::text);

-- ---------------------------------------------------------------------------
-- 4b. deleting a NON-owner membership must work — the delete grant exists for it
-- ---------------------------------------------------------------------------
-- `tg_membership_change_guard` evaluated `new.role` on the DELETE path, and in
-- a row-level DELETE trigger NEW is not assigned: every delete of a non-owner
-- row died with 55000 before any rule could decide. The owner here removes an
-- ordinary viewer, which must simply succeed.
select tests.create_user('tmp@mem.example') as tmp_id \gset
select tests.join(:'acme', :'tmp_id', 'viewer');
select lives_ok(
  format('delete from public.memberships where tenant_id = %L and user_id = %L',
         :'acme', :'tmp_id'),
  'an owner can delete a non-owner membership');
select is((select count(*) from public.memberships
            where tenant_id = :'acme' and user_id = :'tmp_id'),
          0::bigint,
          'and the membership is really gone');

-- ---------------------------------------------------------------------------
-- 5. FR-030: only an owner may touch an owner
-- ---------------------------------------------------------------------------
-- The analyst's update is filtered out by the policy before the trigger is
-- reached, so nothing changes and nothing raises. That the row survives is the
-- assertion.
select tests.authenticate_as('an@mem.example');
select lives_ok(
  format('update public.memberships set role = ''viewer'' where user_id = %L', :'o1'),
  'an analyst''s attempt to demote the owner matches no row');
select is((select role::text from public.memberships
            where tenant_id = :'acme' and user_id = :'o1'),
          'owner',
          'the owner is still an owner');

-- FR-030 from the other direction: o2, demoted to admin at the top of this file,
-- passes the memberships_update policy (admins can) but the owner-only guard still
-- refuses them MAKING an owner. This is the 42501 guard, not the last-owner P0001
-- rule — 'an' is an analyst, so no owner is being removed.
select tests.authenticate_as('o2@mem.example');
select throws_ok(
  format('update public.memberships set role = ''owner'' where tenant_id = %L and user_id = %L',
         :'acme', :'an'),
  '42501'::char(5), NULL::text,
  'an admin cannot promote anyone to owner: 42501 from the owner-only guard'::text);

-- ---------------------------------------------------------------------------
-- 7-8. FR-036a: leaving field_supervisor withdraws every live assignment
-- ---------------------------------------------------------------------------
select tests.authenticate_as('o1@mem.example');
select is((select count(*) from public.user_assignments
            where tenant_id = :'acme' and user_id = :'fs' and revoked_at is null),
          1::bigint,
          'the supervisor starts with one live assignment');

select lives_ok(
  format('update public.memberships set role = ''viewer'' where user_id = %L', :'fs'),
  'the supervisor is moved to viewer');
select is((select count(*) from public.user_assignments
            where tenant_id = :'acme' and user_id = :'fs' and revoked_at is null),
          0::bigint,
          'and every live assignment was withdrawn');

-- ---------------------------------------------------------------------------
-- 10. a return to the role grants nothing back (FR-035, FR-036a)
-- ---------------------------------------------------------------------------
-- `revoked_at` is never cleared, and FR-035 makes an empty scope mean "nothing"
-- rather than "everything" — so a re-promoted supervisor starts with no scope.
select lives_ok(
  format('update public.memberships set role = ''field_supervisor'' where user_id = %L', :'fs'),
  'the person returns to field_supervisor');
select is((select role::text from public.memberships
            where tenant_id = :'acme' and user_id = :'fs'),
          'field_supervisor',
          'the role really is field_supervisor again, before scope is checked');
select is((select count(*) from public.user_assignments
            where tenant_id = :'acme' and user_id = :'fs' and revoked_at is null),
          0::bigint,
          'the withdrawn assignments are not restored');

-- The same physical row still exists and carries `revoked_at` — the trigger
-- revoked it rather than deleting it, which a count of live rows cannot show.
select is((select count(*) from public.user_assignments
            where id = :'asg_id' and revoked_at is not null),
          1::bigint,
          'the original assignment row survives, revoked and not deleted');

-- ---------------------------------------------------------------------------
-- 12-13. FR-024: platform status and membership are mutually exclusive
-- ---------------------------------------------------------------------------
-- Enforced from both sides. Either trigger alone leaves the other insert order
-- open, which is why both exist and both are asserted.
-- Back to the migration role to seed a platform admin: `platform_admins` denies
-- every write by policy, so only the fixture path can create one.
reset role;
insert into public.platform_admins (user_id) values (:'pa');

select throws_ok(
  format('insert into public.memberships (tenant_id, user_id, role) values (%L, %L, ''viewer'')',
         :'acme', :'pa'),
  'P0005'::char(5), NULL::text,
  'a platform admin cannot be given a tenant membership'::text);

select throws_ok(
  format('insert into public.platform_admins (user_id) values (%L)', :'an'),
  'P0005'::char(5), NULL::text,
  'a tenant member cannot be made a platform admin'::text);

select * from finish();
rollback;
