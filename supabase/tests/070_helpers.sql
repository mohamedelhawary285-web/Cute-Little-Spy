-- pgTAP: the authorization helpers — spec 001 T063 (membership half) and T066
-- (scope half). FR-010, FR-025, FR-032, FR-034.
--
-- These nine functions are what every policy calls, so they are tested here on
-- their own, not only through the policies that happen to use them.

begin;
select plan(28);

-- ===========================================================================
-- Membership half (T063)
-- ===========================================================================
select tests.create_tenant('hlp-live', 'active')    as live \gset
select tests.create_tenant('hlp-dead', 'suspended') as dead \gset
select tests.create_tenant('hlp-else', 'active')    as other \gset
select tests.create_user('ow@hlp.example') as ow \gset
select tests.create_user('ad@hlp.example') as ad \gset
select tests.create_user('an@hlp.example') as an \gset
select tests.create_user('fs@hlp.example') as fs \gset
select tests.create_user('vw@hlp.example') as vw \gset
select tests.join(:'live', :'ow', 'owner');
select tests.join(:'live', :'ad', 'admin');
select tests.join(:'live', :'an', 'analyst');
select tests.join(:'live', :'fs', 'field_supervisor');
select tests.join(:'live', :'vw', 'viewer');
select tests.join(:'dead', :'vw', 'viewer');

-- 1-6. is_member versus has_membership (D38): the difference is the reason
-- both exist — has_membership ignores status, is_member requires `active`.
select tests.authenticate_as('vw@hlp.example');
select is(app.is_member(:'live'),       true,  'is_member: active tenant, member → true');
select is(app.has_membership(:'live'),  true,  'has_membership: active tenant, member → true');
select is(app.is_member(:'dead'),       false, 'is_member: SUSPENDED tenant, member → false');
select is(app.has_membership(:'dead'),  true,  'has_membership: SUSPENDED tenant, member → still true');
select is(app.is_member(:'other'),      false, 'is_member: a tenant the caller does not belong to → false');
select is(app.has_membership(:'other'), false, 'has_membership: a tenant the caller does not belong to → false');

-- 7-16. has_role for each of the five roles: true for the caller's own role,
-- false for every array that omits it. Explicit arrays only (FR-025).
select tests.authenticate_as('ow@hlp.example');
select is(app.has_role(:'live', array['owner']::app.member_role[]), true, 'has_role: owner in [owner]');
select is(app.has_role(:'live', array['admin','analyst','field_supervisor','viewer']::app.member_role[]), false,
  'has_role: owner is not in an array that omits owner');
select tests.authenticate_as('ad@hlp.example');
select is(app.has_role(:'live', array['admin']::app.member_role[]), true, 'has_role: admin in [admin]');
select is(app.has_role(:'live', array['owner','analyst','field_supervisor','viewer']::app.member_role[]), false,
  'has_role: admin is not in an array that omits admin');
select tests.authenticate_as('an@hlp.example');
select is(app.has_role(:'live', array['analyst']::app.member_role[]), true, 'has_role: analyst in [analyst]');
select is(app.has_role(:'live', array['owner','admin','field_supervisor','viewer']::app.member_role[]), false,
  'has_role: analyst is not in an array that omits analyst');
select tests.authenticate_as('fs@hlp.example');
select is(app.has_role(:'live', array['field_supervisor']::app.member_role[]), true,
  'has_role: field_supervisor in [field_supervisor]');
select is(app.has_role(:'live', array['owner','admin','analyst','viewer']::app.member_role[]), false,
  'has_role: field_supervisor is not in an array that omits it');
select tests.authenticate_as('vw@hlp.example');
select is(app.has_role(:'live', array['viewer']::app.member_role[]), true, 'has_role: viewer in [viewer]');
select is(app.has_role(:'dead', array['viewer']::app.member_role[]), false,
  'has_role: a role in a SUSPENDED tenant grants nothing');

-- ===========================================================================
-- Scope half (T066)
-- ===========================================================================
-- A chain of eight in `live` (L1 → … → L8), a sibling branch, and a region in
-- `other` that must never appear in `live`'s expansion.
select tests.act_as_operator();
-- A DO block cannot see a psql variable, so the tenant id is handed over in a
-- transaction-local setting.
select set_config('tests.live_id', :'live', true);
do $$
declare
  v_t      uuid := current_setting('tests.live_id')::uuid;
  v_parent uuid;
  v_id     uuid;
begin
  insert into public.regions (tenant_id, name_en, name_ar, country)
    values (v_t, 'L1', 'م1', 'SA') returning id into v_parent;
  perform set_config('tests.l1', v_parent::text, true);
  for i in 2..8 loop
    insert into public.regions (tenant_id, name_en, name_ar, country, parent_region_id)
      values (v_t, 'L' || i, 'م' || i, 'SA', v_parent) returning id into v_id;
    perform set_config('tests.l' || i, v_id::text, true);
    v_parent := v_id;
  end loop;
end $$;
select current_setting('tests.l1') as l1, current_setting('tests.l3') as l3,
       current_setting('tests.l8') as l8 \gset
insert into public.regions (tenant_id, name_en, name_ar, country)
  values (:'live', 'Sibling', 'شقيق', 'SA') returning id as sib \gset
insert into public.regions (tenant_id, name_en, name_ar, country)
  values (:'other', 'Elsewhere', 'آخر', 'SA') returning id as foreign_region \gset

-- 17-19. region_descendants
select is((select count(*) from app.region_descendants(:'live', :'l1')), 8::bigint,
  'region_descendants: the root of an eight-level chain expands to all eight');
select is((select count(*) from app.region_descendants(:'live', :'l3')), 6::bigint,
  'region_descendants: a middle region expands to itself and everything beneath it');
select is((select count(*) from app.region_descendants(:'other', :'l1')), 0::bigint,
  'region_descendants: confined to the named tenant — another tenant''s id yields nothing');

-- 20-22. the cycle and depth trigger
select throws_ok(
  format('update public.regions set parent_region_id = %L where id = %L', :'l8', :'l1'),
  'P0006'::char(5), NULL::text,
  'tg_region_no_cycle: closing the chain into a loop raises P0006'::text);
select throws_ok(
  format('update public.regions set parent_region_id = %L where id = %L', :'l1', :'l1'),
  'P0006'::char(5), NULL::text,
  'tg_region_no_cycle: a region cannot be its own parent'::text);
select throws_ok(
  format($$insert into public.regions (tenant_id, name_en, name_ar, country, parent_region_id)
           values (%L, 'L9', 'م9', 'SA', %L)$$, :'live', :'l8'),
  'P0007'::char(5), NULL::text,
  'tg_region_no_cycle: a ninth level raises P0007, matching region_descendants'' cap of 8'::text);

-- 23-25. assigned_region_ids expands each live assignment through the tree
insert into public.user_assignments (tenant_id, user_id, scope_type, region_id)
  values (:'live', :'fs', 'region', :'l3');
select tests.authenticate_as('fs@hlp.example');
select is((select count(*) from app.assigned_region_ids(:'live')), 6::bigint,
  'assigned_region_ids: an assignment at L3 reaches L3..L8');
select is((select count(*) from app.assigned_region_ids(:'live') r where r = :'sib'::uuid), 0::bigint,
  'assigned_region_ids: the sibling branch is outside scope');
select tests.act_as_operator();
update public.user_assignments set revoked_at = now()
 where tenant_id = :'live' and user_id = :'fs';
select tests.authenticate_as('fs@hlp.example');
select is((select count(*) from app.assigned_region_ids(:'live')), 0::bigint,
  'assigned_region_ids: a revoked assignment reaches nothing');

-- 26-28. in_assigned_scope: true only for a LIVE direct store assignment.
-- P0 forbids store assignments (`user_assignments_location_deferred`, D40), so
-- the helper is false for every row that can exist yet. To prove the body's
-- live-versus-revoked logic rather than only that constant, the CHECK is
-- dropped inside this rolled-back transaction — spec 008 drops it for real.
select tests.act_as_operator();
alter table public.user_assignments drop constraint user_assignments_location_deferred;
select gen_random_uuid() as store \gset
insert into public.user_assignments (tenant_id, user_id, scope_type, location_id)
  values (:'live', :'fs', 'location', :'store');
select tests.authenticate_as('fs@hlp.example');
select is(app.in_assigned_scope(:'live', :'store'), true,
  'in_assigned_scope: a live store assignment covers that store');
select is(app.in_assigned_scope(:'live', gen_random_uuid()), false,
  'in_assigned_scope: a store nobody assigned is outside scope');
select tests.act_as_operator();
update public.user_assignments set revoked_at = now()
 where tenant_id = :'live' and location_id = :'store';
select tests.authenticate_as('fs@hlp.example');
select is(app.in_assigned_scope(:'live', :'store'), false,
  'in_assigned_scope: a REVOKED store assignment covers nothing');

select * from finish();
rollback;
