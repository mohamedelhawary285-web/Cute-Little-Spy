-- pgTAP: the API's refusal-recording path — spec 001 T045/T046, FR-046a,
-- FR-047, FR-049; migration 0053.
--
-- `audit.write_security_event` is granted to service_role only (0013): granted
-- to `authenticated`, any end user could fabricate an event naming somebody
-- else. The API connects as `api_user`, which may assume `authenticated` only,
-- and the service role is confined to the worker, `/platform/*` and one
-- invitation function (security.md T9). So 0053 adds `security_event_writer`:
-- a NOLOGIN role that can do exactly two things — write a security event, and
-- record an identifier probe — and that only `api_user` may assume. End users
-- reach the database as `authenticated` (or through PostgREST's own
-- authenticator), never as `api_user`, so they still cannot forge an event.
--
-- `audit.record_id_probe` turns "this identifier was not found in the acting
-- tenant" into a `cross_tenant_read`/`cross_tenant_write` event ONLY when the
-- identifier exists in another tenant. The API calls it after the response is
-- sent (FR-049), so the existence check costs the caller nothing and cannot be
-- observed through timing.

begin;
select plan(20);

select tests.create_tenant('sw-acme', 'active') as a \gset
select tests.create_tenant('sw-globex', 'active') as b \gset
select tests.create_user('eve@sw.example') as eve \gset
select tests.join(:'a', :'eve', 'admin');
insert into public.regions (tenant_id, name_en, name_ar, country)
  values (:'b', 'Globex north', 'شمال', 'SA') returning id as b_region \gset
insert into public.regions (tenant_id, name_en, name_ar, country)
  values (:'a', 'Acme north', 'شمال', 'SA') returning id as a_region \gset

-- 1-6. the role's shape
select is((select rolcanlogin from pg_roles where rolname = 'security_event_writer'), false,
  'security_event_writer cannot log in');
select is((select rolinherit or rolsuper or rolbypassrls or rolcreaterole or rolcreatedb
             from pg_roles where rolname = 'security_event_writer'), false,
  'and holds no other attribute');
select ok(has_function_privilege('security_event_writer',
  'audit.write_security_event(uuid,uuid,text,text,text,text,uuid,inet,text)', 'execute'),
  'it may write a security event');
select ok(has_function_privilege('security_event_writer',
  'audit.record_id_probe(uuid,uuid,text,uuid,boolean,text,text,inet,text)', 'execute'),
  'it may record an identifier probe');
select is(
  (select count(*) from information_schema.role_table_grants where grantee = 'security_event_writer'),
  0::bigint, 'it holds no table privilege at all');
select ok(not has_function_privilege('authenticated',
  'audit.record_id_probe(uuid,uuid,text,uuid,boolean,text,text,inet,text)', 'execute'),
  'authenticated cannot record a probe (no forging)');

-- The operator is not a member of the role; it becomes one for this rolled-back
-- transaction only. pgTAP itself is out of the role's reach (it can reach
-- nothing else, by design), so each call runs through `pg_temp.as_writer`,
-- which assumes the role for one statement and returns the result or the
-- SQLSTATE.
grant security_event_writer to current_user;
create function pg_temp.as_writer(p_sql text) returns text
language plpgsql as $f$
declare v text;
begin
  perform set_config('role', 'security_event_writer', true);
  begin
    execute p_sql into v;
  exception when others then
    v := 'error:' || sqlstate;
  end;
  execute 'reset role';
  return v;
end $f$;

-- 7-9. a probe at another tenant's identifier is recorded, naming the owner
select is(pg_temp.as_writer(format($$select audit.record_id_probe(%L, %L, 'regions', %L, false,
          '/regions/{id}', 'GET', '203.0.113.7', 'req-1')$$, :'eve', :'a', :'b_region')),
  'true', 'a read of another tenant''s region is recorded');
select is(pg_temp.as_writer(format($$select audit.record_id_probe(%L, %L, 'regions', %L, true,
          '/regions/{id}', 'PATCH', null, 'req-2')$$, :'eve', :'a', :'b_region')),
  'true', 'and so is a write');
select is(
  (select array_agg(kind || ':' || target_tenant_id::text || ':' || entity_type order by id)
     from public.security_events where request_id in ('req-1', 'req-2')),
  array['cross_tenant_read:' || :'b' || ':regions', 'cross_tenant_write:' || :'b' || ':regions'],
  'the events name the probe, the owning tenant and the entity type');

-- 10-12. nothing is recorded for a genuinely unknown id, or the caller's own
select is(pg_temp.as_writer(format($$select audit.record_id_probe(%L, %L, 'regions', gen_random_uuid(), false,
          '/regions/{id}', 'GET', null, 'req-3')$$, :'eve', :'a')),
  'false', 'an identifier that names nothing is not a probe');
select is(pg_temp.as_writer(format($$select audit.record_id_probe(%L, %L, 'regions', %L, false,
          '/regions/{id}', 'GET', null, 'req-4')$$, :'eve', :'a', :'a_region')),
  'false', 'an identifier in the acting tenant is not a probe');
select is((select count(*) from public.security_events where request_id in ('req-3', 'req-4')),
  0::bigint, 'and neither wrote an event');

-- 13-14. only tenant-owned tables can be probed; the name is not SQL
select is(pg_temp.as_writer(format($$select audit.record_id_probe(%L, %L, 'platform_admins',
          gen_random_uuid(), false, '/x', 'GET', null, null)$$, :'eve', :'a')),
  'error:22023', 'a table without tenant_id is refused');
select is(pg_temp.as_writer(format($$select audit.record_id_probe(%L, %L, 'regions; drop table x',
          gen_random_uuid(), false, '/x', 'GET', null, null)$$, :'eve', :'a')),
  'error:22023', 'a name that is not a table is refused');

-- 15. the writer records a refusal naming a tenant that does not exist (FR-047)
select isnt(pg_temp.as_writer(format($$select audit.write_security_event(%L, gen_random_uuid(),
          'not_a_member', '/tenant', 'GET')::text$$, :'eve')),
  null, 'a refusal naming a nonexistent tenant is still recorded');
select unalike(pg_temp.as_writer($$select count(*)::text from public.security_events$$),
  '[0-9]%', 'and the role itself cannot read the table it writes to');

-- 17-18. api_user may assume the role; authenticated may not
-- CASE, not OR: `pg_has_role` with a role NAME raises when the role does not
-- exist, and SQL does not promise to evaluate an OR's operands in order.
select ok(case when exists (select 1 from pg_roles where rolname = 'api_user')
               then pg_has_role('api_user', 'security_event_writer', 'member')
               else true end,
  'api_user is a member of security_event_writer (once provisioned)');
select ok(not pg_has_role('authenticated', 'security_event_writer', 'member'),
  'authenticated is not');

-- 19-20. a member is addressed by user_id: a person in another tenant only
select tests.create_user('mallory@sw.example') as mallory \gset
select tests.join(:'b', :'mallory', 'viewer');
select is(pg_temp.as_writer(format($$select audit.record_id_probe(%L, %L, 'memberships', %L, true,
          '/members/{user_id}', 'PATCH')$$, :'eve', :'a', :'mallory')),
  'true', 'a write at another tenant''s member, named by user_id, is recorded');
select is(pg_temp.as_writer(format($$select audit.record_id_probe(%L, %L, 'memberships', %L, false,
          '/members/{user_id}', 'GET')$$, :'eve', :'a', gen_random_uuid())),
  'false', 'a user_id that belongs to no tenant records nothing');

select * from finish();
rollback;
