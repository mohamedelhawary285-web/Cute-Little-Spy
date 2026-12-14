-- pgTAP: assignment integrity across a role change — spec 001 T067, FR-033,
-- FR-036, FR-036a, FR-038, D51.
--
-- `140_assignments.sql` covers the table itself. This file is the lifecycle:
-- what happens to a supervisor's scope when they stop being a supervisor, and
-- that the withdrawal is AUDITED, one row per assignment withdrawn (D51:
-- "withdraws live scope on re-role away from Field Supervisor, auditing each
-- withdrawal").

begin;
select plan(9);

select tests.create_user('ow@ai.example') as ow \gset
select tests.create_user('fs@ai.example') as fs \gset
select tests.create_user('an@ai.example') as an \gset
select tests.create_tenant('ai-acme', 'active') as t \gset
select tests.join(:'t', :'ow', 'owner');
select tests.join(:'t', :'fs', 'field_supervisor');
select tests.join(:'t', :'an', 'analyst');
insert into public.regions (tenant_id, name_en, name_ar, country)
  values (:'t', 'North', 'شمال', 'SA') returning id as r1 \gset
insert into public.regions (tenant_id, name_en, name_ar, country)
  values (:'t', 'South', 'جنوب', 'SA') returning id as r2 \gset

-- 1. an assignment for anyone but a field supervisor is refused
select tests.authenticate_as('ow@ai.example');
select throws_ok(
  format($$insert into public.user_assignments (tenant_id, user_id, scope_type, region_id)
           values (%L, %L, 'region', %L)$$, :'t', :'an', :'r1'),
  'P0008'::char(5), NULL::text,
  'an assignment for an analyst is refused (P0008)'::text);

-- 2. a store-level target is refused in P0 by the deferred CHECK (D40)
select throws_ok(
  format($$insert into public.user_assignments (tenant_id, user_id, scope_type, location_id)
           values (%L, %L, 'location', %L)$$, :'t', :'fs', gen_random_uuid()),
  '23514'::char(5), NULL::text,
  'a store-level assignment is refused by user_assignments_location_deferred'::text);

-- Two live assignments for the supervisor, made by the owner.
insert into public.user_assignments (tenant_id, user_id, scope_type, region_id)
  values (:'t', :'fs', 'region', :'r1'), (:'t', :'fs', 'region', :'r2');
select is((select count(*) from public.user_assignments
            where tenant_id = :'t' and user_id = :'fs' and revoked_at is null),
  2::bigint, 'the supervisor holds two live assignments');

-- 4-7. re-role away from field_supervisor: every live assignment is revoked,
-- and each withdrawal writes exactly one audit row in the same transaction.
select tests.act_as_operator();
select count(*) as audit_before from public.audit_log
 where tenant_id = :'t' and action = 'assignment.revoked' \gset
select tests.authenticate_as('ow@ai.example');
update public.memberships set role = 'viewer' where tenant_id = :'t' and user_id = :'fs';
select tests.act_as_operator();
select is((select count(*) from public.user_assignments
            where tenant_id = :'t' and user_id = :'fs' and revoked_at is null),
  0::bigint, 're-roling the supervisor revokes every live assignment');
select is((select count(*) from public.audit_log
            where tenant_id = :'t' and action = 'assignment.revoked') - :audit_before,
  2::bigint, 'one assignment.revoked audit row per withdrawn assignment');
select is(
  (select array_agg(entity_id order by entity_id) from public.audit_log
    where tenant_id = :'t' and action = 'assignment.revoked'),
  (select array_agg(id order by id) from public.user_assignments
    where tenant_id = :'t' and user_id = :'fs'),
  'each audit row names the assignment it withdrew');
select is(
  (select array_agg(distinct actor_id) from public.audit_log
    where tenant_id = :'t' and action = 'assignment.revoked'),
  array[:'ow'::uuid],
  'the withdrawal is attributed to the person who changed the role');

-- 8. returning them to the role restores nothing: scope is granted, never
-- remembered (FR-035 — an empty scope means nothing).
select tests.authenticate_as('ow@ai.example');
update public.memberships set role = 'field_supervisor' where tenant_id = :'t' and user_id = :'fs';
select tests.act_as_operator();
select is((select count(*) from public.user_assignments
            where tenant_id = :'t' and user_id = :'fs' and revoked_at is null),
  0::bigint, 'returning the person to field_supervisor restores no assignment');

-- 9. control: a role change that is NOT away from field_supervisor withdraws
-- nothing and writes nothing.
select count(*) as audit_mid from public.audit_log
 where tenant_id = :'t' and action = 'assignment.revoked' \gset
select tests.authenticate_as('ow@ai.example');
update public.memberships set role = 'viewer' where tenant_id = :'t' and user_id = :'an';
select tests.act_as_operator();
select is((select count(*) from public.audit_log
            where tenant_id = :'t' and action = 'assignment.revoked') - :audit_mid,
  0::bigint, 'control: re-roling a non-supervisor writes no withdrawal row');

select * from finish();
rollback;
