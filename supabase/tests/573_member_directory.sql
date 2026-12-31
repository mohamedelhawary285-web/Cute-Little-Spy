-- pgTAP: the member directory reads (spec 002 T069 pgTAP half, T070;
-- contracts/sql-interface.md lines 12-13; migration 0073).
--
-- `app.member_emails` gives the addresses of one active tenant's members to
-- that tenant's Owner, Admin or Analyst, and answers nobody else with no rows
-- at all -- not an error, so a caller cannot tell a refused role from an empty
-- tenant. `app.audit_actor_names` gives current names for people who acted in
-- one tenant's audit log to that tenant's Owner or Admin only, refuses every
-- other caller, and never answers for an id whose acting happened in another
-- tenant. An erased person stays in the log as a distinct actor, with no name.
--
-- "Rejoining without old assignments" (tasks.md T069, spec US4 scenario 7) is
-- not a behaviour of either function: neither reads or writes assignments.
-- It belongs to `app.accept_invitation` (0071, which assigns only the new
-- invitation's planned regions) and to the role-change trigger of 0007, so it
-- is not duplicated here.

begin;
select plan(30);

-- ---------------------------------------------------------------------------
-- fixtures
-- ---------------------------------------------------------------------------
-- What a statement answers: 'ok', or its code and message.
create function pg_temp.attempt(p_sql text) returns text language plpgsql as $f$
begin
  execute p_sql;
  return 'ok';
exception when others then
  return sqlstate || ' ' || sqlerrm;
end $f$;

select tests.create_tenant('md-one', 'active')    as t      \gset
select tests.create_tenant('md-two', 'active')    as t2     \gset
select tests.create_tenant('md-sleep', 'suspended') as t_sus \gset
select tests.create_user('owner@md.example')   as owner   \gset
select tests.create_user('admin@md.example')   as admin   \gset
select tests.create_user('analyst@md.example') as analyst \gset
select tests.create_user('viewer@md.example')  as viewer  \gset
select tests.create_user('field@md.example')   as field   \gset
select tests.create_user('other@md.example')   as other   \gset
select tests.create_user('former@md.example')  as former  \gset
select tests.create_user('erased@md.example')  as erased  \gset
select tests.create_user('ghost@md.example')   as ghost   \gset
select tests.create_user('sleeper@md.example') as sleeper \gset

select tests.join(:'t', :'owner', 'owner');
select tests.join(:'t', :'admin', 'admin');
select tests.join(:'t', :'analyst', 'analyst');
select tests.join(:'t', :'viewer', 'viewer');
select tests.join(:'t', :'field', 'field_supervisor');
select tests.join(:'t', :'former', 'analyst');
select tests.join(:'t2', :'other', 'owner');
select tests.join(:'t_sus', :'sleeper', 'owner');

-- former acted in tenant one, then left: no membership, still an audit actor.
update public.profiles set full_name = 'Former Person' where user_id = :'former';
insert into public.audit_log (tenant_id, actor_id, actor_type, action, entity_type, entity_id)
  values (:'t', :'owner', 'user', 'invitation.accepted', 'invitation', null),
         (:'t', :'admin', 'user', 'invitation.accepted', 'invitation', null),
         (:'t', :'analyst', 'user', 'invitation.accepted', 'invitation', null),
         (:'t', :'former', 'user', 'invitation.accepted', 'invitation', null),
         (:'t', :'erased', 'user', 'invitation.accepted', 'invitation', null),
         (:'t2', :'other', 'user', 'invitation.accepted', 'invitation', null),
         (:'t_sus', :'sleeper', 'user', 'invitation.accepted', 'invitation', null);
delete from public.memberships where tenant_id = :'t' and user_id = :'former';
-- erased acted in tenant one, then was erased: the audit rows stay (0006/0070).
select app.erase_person(:'erased');

-- ---------------------------------------------------------------------------
-- 1. who may call what (assertions 1-5)
-- ---------------------------------------------------------------------------
create temp table fns (sig text);
insert into fns values ('app.member_emails(uuid)'),
  ('app.audit_actor_names(uuid,uuid[])');
select is((select count(*) from fns where to_regprocedure(sig) is not null),
  2::bigint, 'both directory functions exist with the documented signatures');
select is((select count(*) from fns
            where has_function_privilege('authenticated', to_regprocedure(sig), 'execute')),
  2::bigint, 'authenticated may call both');
select is((select count(*) from fns
            where has_function_privilege('anon', to_regprocedure(sig), 'execute')),
  0::bigint, 'anon may call neither');
select is((select count(*) from fns
            where has_function_privilege('public', to_regprocedure(sig), 'execute')),
  0::bigint, 'public may call neither');
select is((select count(*) from pg_proc p join fns on p.oid = to_regprocedure(sig)
            where p.prosecdef and p.proconfig @> array['search_path=""']),
  2::bigint, 'both are security definer with an empty search_path');

-- ---------------------------------------------------------------------------
-- 2. member_emails: the three reading roles, that active tenant only
--    (assertions 6-15). Everyone else gets no rows, never another tenant's.
-- ---------------------------------------------------------------------------
select tests.authenticate_as('owner@md.example');
select results_eq(
  format('select user_id, email from app.member_emails(%L) order by email', :'t'),
  format($$values (%L::uuid, 'admin@md.example'), (%L::uuid, 'analyst@md.example'),
                  (%L::uuid, 'field@md.example'), (%L::uuid, 'owner@md.example'),
                  (%L::uuid, 'viewer@md.example')$$,
         :'admin', :'analyst', :'field', :'owner', :'viewer'),
  'an Owner reads every current member of the tenant, addresses included');

select tests.authenticate_as('admin@md.example');
select results_eq(
  format('select user_id, email from app.member_emails(%L) order by email', :'t'),
  format($$values (%L::uuid, 'admin@md.example'), (%L::uuid, 'analyst@md.example'),
                  (%L::uuid, 'field@md.example'), (%L::uuid, 'owner@md.example'),
                  (%L::uuid, 'viewer@md.example')$$,
         :'admin', :'analyst', :'field', :'owner', :'viewer'),
  'an Admin reads the same addresses');

select tests.authenticate_as('analyst@md.example');
select results_eq(
  format('select user_id, email from app.member_emails(%L) order by email', :'t'),
  format($$values (%L::uuid, 'admin@md.example'), (%L::uuid, 'analyst@md.example'),
                  (%L::uuid, 'field@md.example'), (%L::uuid, 'owner@md.example'),
                  (%L::uuid, 'viewer@md.example')$$,
         :'admin', :'analyst', :'field', :'owner', :'viewer'),
  'an Analyst reads the same addresses');

select tests.authenticate_as('viewer@md.example');
select is((select count(*) from app.member_emails(:'t')), 0::bigint,
  'a Viewer gets no rows');

select tests.authenticate_as('field@md.example');
select is((select count(*) from app.member_emails(:'t')), 0::bigint,
  'a Field Supervisor gets no rows');

select tests.authenticate_as('other@md.example');
select is((select count(*) from app.member_emails(:'t')), 0::bigint,
  'an Owner of another tenant gets no rows for this tenant');
select results_eq(
  format('select user_id, email from app.member_emails(%L) order by email', :'t2'),
  format($$values (%L::uuid, 'other@md.example')$$, :'other'),
  'and reads only their own tenant''s addresses');

select tests.assume_authenticated_without_identity();
select is((select count(*) from app.member_emails(:'t')), 0::bigint,
  'a caller without an identity gets no rows');

select tests.authenticate_as('sleeper@md.example');
select is((select count(*) from app.member_emails(:'t_sus')), 0::bigint,
  'a suspended tenant shows no addresses, even to its Owner');

select tests.authenticate_as('owner@md.example');
select is((select count(*) from app.member_emails(null)), 0::bigint,
  'no tenant asked for: no rows');

-- ---------------------------------------------------------------------------
-- 3. audit_actor_names: Owner or Admin, actors of that tenant's log only
--    (assertions 16-30). Former members keep their name; an erased person
--    comes back with no name and erased = true.
-- ---------------------------------------------------------------------------
select tests.authenticate_as('admin@md.example');
select results_eq(
  format($$select user_id, full_name, erased from app.audit_actor_names(%L,
             array[%L,%L,%L,%L,%L,%L,%L,%L]::uuid[]) order by user_id$$,
         :'t', :'owner', :'admin', :'analyst', :'former', :'erased',
         :'viewer', :'other', :'ghost'),
  format($$select * from (values (%L::uuid, 'admin'::text, false),
                                (%L::uuid, 'analyst'::text, false),
                                (%L::uuid, null::text, true),
                                (%L::uuid, 'Former Person'::text, false),
                                (%L::uuid, 'owner'::text, false)) v order by 1$$,
         :'admin', :'analyst', :'erased', :'former', :'owner'),
  'an Admin gets the actors of this tenant''s log: a former member named, '
  'an erased person nameless and marked, a non-actor and another tenant''s '
  'actor left out');

select tests.authenticate_as('owner@md.example');
select results_eq(
  format($$select user_id, full_name, erased from app.audit_actor_names(%L,
             array[%L,%L,%L,%L,%L]::uuid[]) order by user_id$$,
         :'t', :'owner', :'admin', :'analyst', :'former', :'erased'),
  format($$select * from (values (%L::uuid, 'admin'::text, false),
                                (%L::uuid, 'analyst'::text, false),
                                (%L::uuid, null::text, true),
                                (%L::uuid, 'Former Person'::text, false),
                                (%L::uuid, 'owner'::text, false)) v order by 1$$,
         :'admin', :'analyst', :'erased', :'former', :'owner'),
  'an Owner gets the same names');

select tests.authenticate_as('analyst@md.example');
select is(left(pg_temp.attempt(format(
    'select app.audit_actor_names(%L, array[%L,%L]::uuid[])', :'t', :'owner', :'analyst')), 5),
  '42501', 'an Analyst is refused, although they acted in the log');

select tests.authenticate_as('viewer@md.example');
select is(left(pg_temp.attempt(format(
    'select app.audit_actor_names(%L, array[%L]::uuid[])', :'t', :'owner')), 5),
  '42501', 'a Viewer is refused');

select tests.authenticate_as('field@md.example');
select is(left(pg_temp.attempt(format(
    'select app.audit_actor_names(%L, array[%L]::uuid[])', :'t', :'owner')), 5),
  '42501', 'a Field Supervisor is refused');

select tests.authenticate_as('other@md.example');
select is(left(pg_temp.attempt(format(
    'select app.audit_actor_names(%L, array[%L]::uuid[])', :'t', :'other')), 5),
  '42501', 'an Owner of another tenant is refused for this tenant');
select results_eq(
  format($$select user_id, full_name, erased from app.audit_actor_names(%L,
             array[%L,%L,%L]::uuid[]) order by user_id$$,
         :'t2', :'other', :'former', :'erased'),
  format($$values (%L::uuid, 'other'::text, false)$$, :'other'),
  'in their own tenant only their own actors answer: a former member of '
  'another tenant and an erased actor of another tenant stay out');

select tests.authenticate_as('owner@md.example');
select is((select count(*) from app.audit_actor_names(:'t', array[:'other']::uuid[])),
  0::bigint, 'an id that acted only in another tenant gets no row');

select tests.assume_authenticated_without_identity();
select is(left(pg_temp.attempt(format(
    'select app.audit_actor_names(%L, array[%L]::uuid[])', :'t', :'owner')), 5),
  '42501', 'a caller without an identity is refused');

select tests.authenticate_as('sleeper@md.example');
select is(left(pg_temp.attempt(format(
    'select app.audit_actor_names(%L, array[%L]::uuid[])', :'t_sus', :'sleeper')), 5),
  '42501', 'a suspended tenant''s Owner is refused');

select tests.authenticate_as('admin@md.example');
select is(left(pg_temp.attempt(format(
    'select app.audit_actor_names(%L, array[%L]::uuid[])', null, :'owner')), 5),
  '42501', 'no tenant asked for: refused');
select is((select count(*) from app.audit_actor_names(:'t', array[]::uuid[])),
  0::bigint, 'no ids asked for: no rows');
select is((select count(*) from app.audit_actor_names(:'t', null::uuid[])),
  0::bigint, 'a null id list: no rows');
select is((select count(*) from app.audit_actor_names(
             :'t', array[:'owner', :'owner', null]::uuid[])),
  1::bigint, 'a repeated id answers once, and a null id is ignored');
select is((select count(*) from app.audit_actor_names(
             :'t', array[:'viewer', :'ghost']::uuid[])),
  0::bigint, 'a member who never acted and a person with no membership alike get no row');

select tests.act_as_operator();
select * from finish();
rollback;
