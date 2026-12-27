-- pgTAP: an erased caller is nobody for every helper (migration 0070; spec 001
-- FR-045a), and erasing a person keeps the history of their invitations.
--
-- 0052 called its four helpers "the whole surface". Four more read the token
-- directly: `is_platform_admin`, `shares_active_tenant`, `assigned_region_ids`
-- and `in_assigned_scope`. The first opens twelve policies.

begin;
select plan(22);

select tests.create_tenant('ec-one', 'active') as t \gset
select tests.create_user('boss@ec.example')  as boss  \gset
select tests.create_user('field@ec.example') as field \gset
select tests.create_user('op@ec.example')    as op    \gset
select tests.create_user('op2@ec.example')   as op2   \gset
select tests.join(:'t', :'boss', 'owner');
select tests.join(:'t', :'field', 'field_supervisor');
insert into public.platform_admins (user_id) values (:'op'), (:'op2');
insert into public.regions (tenant_id, name_en, name_ar, country)
  values (:'t', 'One', 'واحد', 'SA') returning id as region \gset
insert into public.user_assignments (tenant_id, user_id, scope_type, region_id)
  values (:'t', :'field', 'region', :'region');

-- The invitations of the Field Supervisor's address, one in each state.
create function pg_temp.stored(p_tenant uuid, p_label text, p_expires interval) returns uuid
language sql as $f$
  insert into public.invitations (tenant_id, email, role, token_hash, created_at, expires_at)
    values (p_tenant, 'field@ec.example', 'viewer', sha256(p_label::bytea),
            now() + p_expires - interval '7 days', now() + p_expires)
    returning id;
$f$;
select tests.create_tenant('ec-two', 'active')   as t2 \gset
select tests.create_tenant('ec-three', 'active') as t3 \gset
select tests.create_tenant('ec-four', 'active')  as t4 \gset
select pg_temp.stored(:'t4', 'ec-stamped', interval '-9 days')  as stamped \gset
update public.invitations set expired_at = now() - interval '8 days' where id = :'stamped';
select pg_temp.stored(:'t2', 'ec-lapsed', interval '-1 day')  as lapsed  \gset
select pg_temp.stored(:'t3', 'ec-pending', interval '1 day')  as pending \gset

-- Whoever holds this token, erased or not.
create function pg_temp.hold_token(p_user uuid) returns void language plpgsql as $f$
begin
  perform set_config('request.jwt.claims',
    json_build_object('sub', p_user, 'role', 'authenticated')::text, true);
  perform set_config('role', 'authenticated', true);
end $f$;
grant execute on function pg_temp.hold_token(uuid) to authenticated;

-- Before the erasure, so that "nothing" below means something.
select pg_temp.hold_token(:'op');
select ok(app.is_platform_admin(), 'before: the operator is one');
select ok(exists (select 1 from public.tenants where id = :'t'), 'before: and reads the tenant');
select pg_temp.hold_token(:'field');
select ok(app.shares_active_tenant(:'boss'), 'before: the member shares a tenant with the Owner');
select ok(exists (select 1 from public.profiles where user_id = :'boss'), 'before: and reads the name');
select results_eq(format('select app.assigned_region_ids(%L)', :'t'), array[:'region'::uuid],
  'before: and has a region');

select tests.act_as_operator();
select app.erase_person(:'op');
select app.erase_person(:'field');

select pg_temp.hold_token(:'op');
select ok(not app.is_platform_admin(), 'an erased operator is not one');
select is((select count(*) from public.tenants), 0::bigint, 'reads no tenant');
select is((select count(*) from public.memberships), 0::bigint, 'no membership');
select is((select count(*) from public.invitations), 0::bigint, 'no invitation');
select is((select count(*) from public.audit_log), 0::bigint, 'no audit entry');
select is((select count(*) from public.platform_admins), 0::bigint, 'and no operator');
with changed as (update public.invitations set revoked_at = now() returning 1)
select is((select count(*) from changed), 0::bigint, 'and revokes no invitation');

select pg_temp.hold_token(:'field');
select ok(not app.shares_active_tenant(:'boss'), 'an erased member shares no tenant');
select is((select count(*) from public.profiles), 0::bigint, 'reads no name, not even their own');
select is_empty(format('select app.assigned_region_ids(%L)', :'t'), 'and has no region');

select pg_temp.hold_token(:'op2');
select ok(app.is_platform_admin(), 'another operator stays one');
select tests.authenticate_as('boss@ec.example');
select ok(app.shares_active_tenant(:'boss'), 'and another member is unaffected');

-- The history: only what was still open is revoked.
select tests.act_as_operator();
select ok((select revoked_at is null and expired_at = now() - interval '8 days'
             from public.invitations where id = :'stamped'), 'an expired invitation stays expired');
select ok((select revoked_at is null and expired_at is not null
             from public.invitations where id = :'lapsed'), 'also one that nobody had stamped yet');
select ok((select revoked_at is not null and expired_at is null
             from public.invitations where id = :'pending'), 'a pending one is revoked');
select is((select count(*) from public.invitations where email = 'field@ec.example'), 0::bigint,
  'and the address is gone from all of them');
select is((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace
            where n.nspname = 'app' and p.proname <> 'current_uid' and p.provolatile = 's'
              and p.prosrc ~ 'auth\.uid\(\)'), 0::bigint,
  'no other helper that reads takes the token at its word');

select * from finish();
rollback;
