-- pgTAP: joining with an invitation (spec 002 T049; migration 0071; R5, R6;
-- FR-025 to FR-029). `100_invitations.sql` holds the guards that 0010 already
-- had. This file adds the name, the planned regions, and the two functions the
-- API calls for somebody who is not signed in.
--
-- "No name": 0006 gives every account a name made from its address, so
-- `profiles.full_name` is never null. A person has no name of their own while
-- the account brought none and the profile still holds the one 0006 made.

begin;
select plan(68);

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
create function pg_temp.accept(p_label text, p_name text default null) returns text
language sql as $f$
  select pg_temp.attempt(format('select app.accept_invitation(%L::bytea, %L::text)',
                                sha256(p_label::bytea), p_name))
$f$;
-- The two calls of the API for a visitor without a session. Both hand the
-- session back to the operator, who then reads what happened.
create function pg_temp.next_step(p_label text) returns text language plpgsql as $f$
declare v text;
begin
  perform tests.assume_authenticated_without_identity();
  begin
    execute format('select step || '' '' || coalesce(email, ''-'')
                      from app.invitation_next_step(%L::bytea)', sha256(p_label::bytea)) into v;
  exception when others then v := sqlstate || ' ' || sqlerrm;
  end;
  perform tests.act_as_operator();
  return coalesce(v, 'no row');
end $f$;
create function pg_temp.record(p_label text, p_user uuid default null) returns text
language plpgsql as $f$
declare v text;
begin
  perform tests.assume_authenticated_without_identity();
  v := pg_temp.attempt(format('select app.record_invited_account(%L::bytea, %L::uuid)',
                              sha256(p_label::bytea), p_user));
  perform tests.act_as_operator();
  return v;
end $f$;
create function pg_temp.hold_token(p_user uuid) returns void language plpgsql as $f$
begin
  perform set_config('request.jwt.claims',
    json_build_object('sub', p_user, 'role', 'authenticated')::text, true);
  perform set_config('role', 'authenticated', true);
end $f$;

-- An account as call 1 makes it: an address and no name.
create function pg_temp.nameless(p_email text) returns uuid language plpgsql as $f$
declare v uuid := tests.create_user(p_email);
begin
  update auth.users set raw_user_meta_data = '{}' where id = v;
  return v;
end $f$;
create function pg_temp.invite(p_tenant uuid, p_email text, p_label text,
  p_role app.member_role default 'viewer', p_regions jsonb default '[]',
  p_expires interval default '1 day') returns uuid language sql as $f$
  insert into public.invitations (tenant_id, email, role, token_hash, pending_assignments,
                                  created_at, expires_at)
    values (p_tenant, p_email, p_role, sha256(p_label::bytea), p_regions,
            now() + p_expires - interval '7 days', now() + p_expires)
    returning id;
$f$;

select tests.create_tenant('jn-one', 'active')      as t       \gset
select tests.create_tenant('jn-two', 'active')      as t2      \gset
select tests.create_tenant('jn-omar', 'active')     as t_omar  \gset
select tests.create_tenant('jn-expired', 'active')  as t_exp   \gset
select tests.create_tenant('jn-revoked', 'active')  as t_rev   \gset
select tests.create_tenant('jn-replaced', 'active') as t_rep   \gset
select tests.create_tenant('jn-used', 'active')     as t_used  \gset
select tests.create_tenant('jn-member', 'active')   as t_mem   \gset
select tests.create_tenant('jn-asleep', 'suspended') as t_sus  \gset
select tests.create_user('named@jn.example')     as named    \gset
select tests.create_user('other@jn.example')     as other    \gset
select pg_temp.nameless('mona@jn.example')       as mona     \gset
select pg_temp.nameless('renamed@jn.example')    as renamed  \gset
select pg_temp.nameless('field@jn.example')      as field    \gset
select pg_temp.nameless('omar@jn.example')       as omar     \gset
select tests.create_user('operator@jn.example')  as operator \gset
select tests.create_user('gone@jn.example')      as gone     \gset
update auth.users set raw_app_meta_data = raw_app_meta_data || '{"created_by":"invitation"}'
 where id = :'field';
update public.profiles set full_name = 'Rana Saleh' where user_id = :'renamed';

-- One invitation in every state that cannot be used, all to the same person,
-- who has no name: a refusal that asked for one would show here.
select pg_temp.invite(:'t_exp', 'mona@jn.example', 'expired', p_expires => '-1 day') as i_exp \gset
select pg_temp.invite(:'t_rev', 'mona@jn.example', 'revoked') as i_rev \gset
update public.invitations set revoked_at = now() where id = :'i_rev';
select pg_temp.invite(:'t_rep', 'mona@jn.example', 'replaced') as i_rep \gset
update public.invitations set revoked_at = now() where id = :'i_rep';
select pg_temp.invite(:'t_rep', 'mona@jn.example', 'replacement') as i_new \gset
update public.invitations set superseded_by = :'i_new' where id = :'i_rep';
select pg_temp.invite(:'t_used', 'mona@jn.example', 'used') as i_used \gset
update public.invitations set accepted_at = now() where id = :'i_used';
select pg_temp.invite(:'t_sus', 'mona@jn.example', 'asleep') as i_sus \gset
select pg_temp.invite(:'t_mem', 'mona@jn.example', 'member') as i_mem \gset
select tests.join(:'t_mem', :'mona', 'viewer');
select pg_temp.invite(:'t', 'other@jn.example', 'not-mine') as i_other \gset

select pg_temp.invite(:'t', 'mona@jn.example', 'mona', 'analyst') as i_mona \gset
select pg_temp.invite(:'t', 'omar@jn.example', 'omar') as i_omar \gset
select pg_temp.invite(:'t_omar', 'omar@jn.example', 'omar-again') as i_omar2 \gset
select pg_temp.invite(:'t', 'named@jn.example', 'named') as i_named \gset
select pg_temp.invite(:'t', 'renamed@jn.example', 'renamed') as i_renamed \gset
select pg_temp.invite(:'t', 'operator@jn.example', 'operator') as i_operator \gset
insert into public.platform_admins (user_id) values (:'operator');

-- ---------------------------------------------------------------------------
-- 1. who may call what
-- ---------------------------------------------------------------------------
select ok(to_regprocedure('app.accept_invitation(bytea)') is null
          and to_regprocedure('app.accept_invitation(bytea,text)') is not null,
  'the one-argument version is gone, not left beside the new one');
create temp table fns (sig text);
insert into fns values ('app.accept_invitation(bytea,text)'),
  ('app.invitation_next_step(bytea)'), ('app.record_invited_account(bytea,uuid)');
select ok(has_function_privilege('authenticated', to_regprocedure(sig), 'execute'),
  sig || ' is for authenticated') from fns;
select ok(not has_function_privilege('anon', to_regprocedure(sig), 'execute'),
  sig || ' is not for anon') from fns;
select is((select count(*) from pg_proc p join fns on p.oid = to_regprocedure(sig)
            where p.prosecdef and p.proconfig @> array['search_path=""']),
  3::bigint, 'all three are security definer with an empty search_path');

-- ---------------------------------------------------------------------------
-- 2. every refusal alike, and none of them asks for a name
-- ---------------------------------------------------------------------------
create temp table refused (label text);
insert into refused values ('never-issued'), ('expired'), ('revoked'), ('replaced'),
  ('used'), ('asleep'), ('member'), ('not-mine');
grant select on refused to authenticated;
select tests.authenticate_as('mona@jn.example');
select is(pg_temp.accept(label), 'P0002 invitation is not usable', label || ': refused')
  from refused;
select is(pg_temp.accept('never-issued', 'Mona Adel'), 'P0002 invitation is not usable',
  'a name in the call changes nothing');
select tests.assume_authenticated_without_identity();
select is(left(pg_temp.accept('mona', 'Mona Adel'), 5), '28000', 'nobody joins without signing in');

-- ---------------------------------------------------------------------------
-- 3. the name
-- ---------------------------------------------------------------------------
select tests.authenticate_as('mona@jn.example');
select is(left(pg_temp.accept('mona'), 5), 'P0025', 'without a name: asked for one');
select is(left(pg_temp.accept('mona', '   '), 5), 'P0025', 'a blank name is no name');
select matches(pg_temp.accept('mona', repeat('x', 201)), '^(P0025|23514) ', '201 characters are too many');
select tests.act_as_operator();
select is((select count(*) from public.memberships where tenant_id = :'t' and user_id = :'mona'),
  0::bigint, 'none of these made a member');
select ok((select accepted_at is null from public.invitations where id = :'i_mona'),
  'the invitation is still open');
select is((select full_name from public.profiles where user_id = :'mona'), 'mona',
  'and no name was saved');

select tests.authenticate_as('mona@jn.example');
select is(pg_temp.accept('mona', '  Mona Adel '), 'ok', 'with a name the same link works');
select tests.act_as_operator();
select is((select full_name from public.profiles where user_id = :'mona'), 'Mona Adel',
  'the name is saved, trimmed');
select is((select role::text from public.memberships where tenant_id = :'t' and user_id = :'mona'),
  'analyst', 'with the invited role');
select ok((select accepted_at is not null and skipped_regions = 0
             from public.invitations where id = :'i_mona'), 'the invitation is used up');
select results_eq(
  format('select actor_id, actor_type::text, metadata ->> ''role'' from public.audit_log
           where tenant_id = %L and action = ''invitation.accepted'' and entity_id = %L',
         :'t', :'i_mona'),
  format('values (%L::uuid, ''user'', ''analyst'')', :'mona'),
  'one audit entry names who joined and the role');
select ok(not exists (select 1 from public.audit_log a where a.entity_id = :'i_mona'
                        and a.metadata::text ~* '@|mona'),
  'and holds no address and no name');

-- Someone really called what their address says is asked once, not in every team.
select tests.authenticate_as('omar@jn.example');
select is(left(pg_temp.accept('omar'), 5), 'P0025', 'omar@ is asked for a name');
select is(pg_temp.accept('omar', 'omar'), 'ok', 'and is called omar');
select is(pg_temp.accept('omar-again'), 'ok', 'the second team does not ask again');
select tests.act_as_operator();

select tests.authenticate_as('named@jn.example');
select is(pg_temp.accept('named', 'Somebody Else'), 'ok', 'a person with a name joins');
select tests.act_as_operator();
select is((select full_name from public.profiles where user_id = :'named'), 'named',
  'and joining never changes that name');
select ok((select raw_app_meta_data ->> 'created_by' = 'invitation' from auth.users
            where id = :'field'), 'an account made for an invitation is marked until it is used');
select tests.authenticate_as('renamed@jn.example');
select is(pg_temp.accept('renamed'), 'ok', 'a name from the profile page counts as one');
select tests.act_as_operator();
select is((select full_name from public.profiles where user_id = :'renamed'), 'Rana Saleh',
  'and stays');

-- ---------------------------------------------------------------------------
-- 4. the planned regions
-- ---------------------------------------------------------------------------
insert into public.regions (tenant_id, name_en, name_ar, country)
  values (:'t', 'North', 'الشمال', 'SA') returning id as r1 \gset
insert into public.regions (tenant_id, name_en, name_ar, country)
  values (:'t', 'South', 'الجنوب', 'SA') returning id as r2 \gset
insert into public.regions (tenant_id, name_en, name_ar, country)
  values (:'t', 'Closed', 'مغلق', 'SA') returning id as r3 \gset
select pg_temp.invite(:'t', 'field@jn.example', 'field', 'field_supervisor',
  jsonb_build_array(
    jsonb_build_object('scope_type', 'region', 'region_id', :'r1', 'can_submit', false),
    jsonb_build_object('scope_type', 'region', 'region_id', :'r2'),
    jsonb_build_object('scope_type', 'region', 'region_id', :'r3', 'can_submit', true)
  )) as i_field \gset
delete from public.regions where id = :'r3';

-- The new member is no administrator, so the guard on `user_assignments`
-- (`tg_assignment_role_guard`) must not take this for their own doing.
select tests.authenticate_as('field@jn.example');
select is(pg_temp.accept('field', 'Fadi Field'), 'ok', 'a Field Supervisor joins');
select tests.act_as_operator();
select results_eq(
  format('select region_id, can_submit from public.user_assignments
           where tenant_id = %L and user_id = %L and revoked_at is null order by can_submit',
         :'t', :'field'),
  format('values (%L::uuid, false), (%L::uuid, true)', :'r1', :'r2'),
  'with the regions that still exist, as they were planned');
select ok((select not raw_app_meta_data ? 'created_by' from auth.users where id = :'field'),
  'and the account is no longer one that 0072 may erase');
select is((select skipped_regions from public.invitations where id = :'i_field'), 1::smallint,
  'and the deleted one is counted for the administrators');
-- What let the regions in must not stay open for the new member's next request.
select tests.authenticate_as('field@jn.example');
select is(left(pg_temp.attempt(format(
    'insert into public.user_assignments (tenant_id, user_id, scope_type, region_id)
       values (%L, %L, ''region'', %L)', :'t', :'field', :'r2')), 5),
  '42501', 'they still may not give themselves a region');

-- ---------------------------------------------------------------------------
-- 5. a platform operator, and people who were erased
-- ---------------------------------------------------------------------------
select tests.authenticate_as('operator@jn.example');
select is(left(pg_temp.accept('operator', 'Op'), 5), 'P0005', 'an operator never becomes a member');
select tests.act_as_operator();
select ok((select accepted_at is null from public.invitations where id = :'i_operator')
          and not exists (select 1 from public.memberships where user_id = :'operator'),
  'and nothing of the attempt remains');

select pg_temp.invite(:'t', 'gone@jn.example', 'gone') as i_gone \gset
select app.erase_person(:'gone');
select is(pg_temp.next_step('gone'), 'invalid -', 'erasing a person ends their invitation');
-- The token outlives the erasure, and the placeholder is their address now.
select pg_temp.invite(:'t2', 'erased+' || :'gone' || '@erased.invalid', 'ghost') as i_ghost \gset
select pg_temp.hold_token(:'gone');
select is(left(pg_temp.accept('ghost', 'Ghost'), 5), '28000', 'an erased person is nobody and cannot join');
select tests.act_as_operator();
select is((select full_name from public.profiles where user_id = :'gone'), 'Erased person',
  'and gets no name back');
select pg_temp.invite(:'t', 'gone@jn.example', 'gone-again') as i_again \gset
select is(pg_temp.next_step('gone-again'), 'create_account gone@jn.example',
  'the same address, invited again, starts anew');

-- ---------------------------------------------------------------------------
-- 6. what a visitor without a session does next
-- ---------------------------------------------------------------------------
insert into refused values ('named');  -- used above; 'member' and 'not-mine' are still open
select is(pg_temp.next_step(label), 'invalid -', label || ': nothing to do, and no address')
  from refused where label not in ('member', 'not-mine');
select pg_temp.invite(:'t2', 'new@jn.example', 'new') as i_new2 \gset
select count(*) as entries from public.audit_log \gset
select is(pg_temp.next_step('new'), 'create_account new@jn.example', 'no account: create it');

-- ---------------------------------------------------------------------------
-- 7. the record of the one service-role write (R5)
-- ---------------------------------------------------------------------------
select is(pg_temp.record('new'), 'ok', 'the attempt is recorded before the account exists');
select is(left(pg_temp.record('new', :'other'), 5), 'P0002', 'not with the account of another address');
select is(left(pg_temp.record('new', gen_random_uuid()), 5), 'P0002', 'nor with one that does not exist');
select pg_temp.nameless('new@jn.example') as new_id \gset
select is(pg_temp.next_step('new'), 'set_password new@jn.example',
  'an account never signed in to: send the password email again');
select is(pg_temp.record('new', :'new_id'), 'ok', 'the result is recorded after it exists');
update auth.users set last_sign_in_at = now() where id = :'new_id';
select is(pg_temp.next_step('new'), 'sign_in -', 'an account in use: sign in, and no address');
select is((select string_agg(distinct left(pg_temp.record(label), 5), ',') from refused
            where label not in ('member', 'not-mine')),
  'P0002', 'an invitation that cannot be used records nothing');

select results_eq(
  format('select action, actor_type::text, actor_id, entity_type, entity_id from public.audit_log
           where tenant_id = %L order by id', :'t2'),
  format('values (''invitation.account_requested'', ''service'', null::uuid, ''invitation'', %1$L::uuid),
                 (''invitation.account_created'', ''service'', null, ''invitation'', %1$L)', :'i_new2'),
  'the two fixed entries, by the service and about the invitation');
select is((select count(*) from public.audit_log), (:entries + 2)::bigint, 'and no other entry anywhere');
select ok(not exists (select 1 from public.audit_log where tenant_id = :'t2'
                        and metadata::text like '%@%'), 'neither holds the address');
select ok((select accepted_at is null and revoked_at is null from public.invitations where id = :'i_new2')
          and not exists (select 1 from public.memberships where user_id = :'new_id'),
  'and nobody has joined yet');

select * from finish();
rollback;
