-- pgTAP: the nightly erasure of old addresses (spec 002 T059; migration 0072;
-- R14, D76, FR-047, SC-012).

begin;
select plan(47);

-- ---------------------------------------------------------------------------
-- fixtures: every time is counted from one moment, `:now`
-- ---------------------------------------------------------------------------
select tests.create_tenant('hk-one', 'active') as t  \gset
select tests.create_tenant('hk-two', 'active') as t2 \gset
select now() as now \gset

-- An invitation whose seven days ended `p_ended` days ago (negative: later).
create function pg_temp.invite(p_label text, p_ended numeric, p_email text default null,
  p_tenant uuid default null) returns uuid language sql as $f$
  insert into public.invitations (tenant_id, email, role, token_hash, created_at, expires_at)
    values (coalesce(p_tenant, (select id from public.tenants where slug = 'hk-one')),
            coalesce(p_email, p_label || '@hk.example'), 'viewer', sha256(p_label::bytea),
            now() - make_interval(secs => p_ended * 86400) - interval '7 days',
            now() - make_interval(secs => p_ended * 86400))
    returning id;
$f$;
-- An account as an invitation makes it, or another one.
create function pg_temp.account(p_label text, p_by_invitation boolean default true) returns uuid
language plpgsql as $f$
declare v uuid := tests.create_user(p_label || '@hk.example');
begin
  if p_by_invitation then
    update auth.users set raw_app_meta_data = raw_app_meta_data || '{"created_by":"invitation"}'
     where id = v;
  end if;
  return v;
end $f$;
create function pg_temp.address(p_label text) returns text language sql as $f$
  select email || case when email_erased_at is null then '' else ' erased' end
    from public.invitations where token_hash = sha256(p_label::bytea)
$f$;
create function pg_temp.erased(p_label text) returns text language sql as $f$
  select 'erased+' || id || '@erased.invalid erased'
    from public.invitations where token_hash = sha256(p_label::bytea)
$f$;
create function pg_temp.run(p_days integer default 0) returns text language plpgsql as $f$
declare v integer;
begin
  execute 'select app.erase_stale_invitations(now() + make_interval(days => $1))' into v using p_days;
  return v::text;
exception when others then return sqlstate || ' ' || sqlerrm;
end $f$;

-- Each status, and both sides of the ninetieth day.
select pg_temp.invite('day-89', 89);
select pg_temp.invite('day-91', 91);
select pg_temp.invite('lapsed', 1);
select pg_temp.invite('pending', -3);
select pg_temp.invite('accepted', 200);
update public.invitations set accepted_at = expires_at - interval '1 day'
 where token_hash = sha256('accepted'::bytea);
-- Revoked on its first day, so it ended six days before its time.
select pg_temp.invite('revoked-89', 83);
select pg_temp.invite('revoked-91', 85);
update public.invitations set revoked_at = expires_at - interval '6 days'
 where token_hash in (sha256('revoked-89'::bytea), sha256('revoked-91'::bytea));
-- Expired 91 days ago and sent again yesterday: that did not start it anew.
select pg_temp.invite('replaced', 91, 'again@hk.example') as old \gset
update public.invitations set revoked_at = now() - interval '1 day' where id = :'old';
select pg_temp.invite('replacement', -6, 'again@hk.example') as new \gset
update public.invitations set superseded_by = :'new' where id = :'old';

-- One account per condition of R14, each with an invitation that ended long ago.
select pg_temp.invite(l, 91)
  from unnest(array['unused','signed-in','own-account','member','joined-once','invited-again',
                    'ended-lately','operator']) l;
select pg_temp.account('unused')            as unused    \gset
select pg_temp.account('signed-in')         as signed    \gset
select pg_temp.account('own-account', false) as own      \gset
select pg_temp.account('member')            as member    \gset
select pg_temp.account('joined-once')       as joined    \gset
select pg_temp.account('invited-again')     as again     \gset
select pg_temp.account('ended-lately')      as lately    \gset
select pg_temp.account('operator')          as operator  \gset
insert into public.platform_audit_log (actor_id, actor_type, action, entity_type)
  values (:'signed', 'user', 'session.started', 'session');
update auth.users set last_sign_in_at = now() - interval '95 days' where id = :'signed';
insert into auth.one_time_tokens (id, user_id, token_type, token_hash, relates_to)
  values (gen_random_uuid(), :'signed', 'recovery_token', 'hk', 'signed-in@hk.example');
select tests.join(:'t2', :'member', 'viewer');
insert into public.audit_log (tenant_id, actor_id, action, entity_type)
  values (:'t2', :'joined', 'invitation.accepted', 'invitation');
select pg_temp.invite('live-one', -2, 'invited-again@hk.example', :'t2');
select pg_temp.invite('lately-one', 10, 'ended-lately@hk.example', :'t2');
insert into public.platform_admins (user_id) values (:'operator');
-- Joined, and the team is gone since, with its members, invitations and audit log.
select tests.create_tenant('hk-gone', 'active') as t3 \gset
select pg_temp.account('worked-here') as worked \gset
select pg_temp.invite('worked-here', -2, null, :'t3');
select tests.authenticate_as('worked-here@hk.example');
select app.accept_invitation(sha256('worked-here'::bytea), 'Worked Here') as their_team \gset
select tests.act_as_operator();
delete from public.tenants where id = :'t3';

-- ---------------------------------------------------------------------------
-- 1. who may run it, and when it runs
-- ---------------------------------------------------------------------------
create temp table job (sig regprocedure);
insert into job values (to_regprocedure('app.erase_stale_invitations(timestamptz)'));
select ok(has_function_privilege('service_role', sig, 'execute'), 'the service role may run it') from job;
select ok(not has_function_privilege('authenticated', sig, 'execute'), 'no signed-in person may') from job;
select ok(not has_function_privilege('anon', sig, 'execute'), 'and nobody else') from job;
select ok(not has_function_privilege('authenticated', 'app.is_unused_invited_account(uuid)', 'execute'),
  'nor ask about an account');
select is((select count(*) from pg_proc p join job on p.oid = sig
            where p.prosecdef and p.proconfig @> array['search_path=""']),
  1::bigint, 'it is security definer with an empty search_path');
create function pg_temp.schedule() returns text language plpgsql as $f$
declare v text;
begin
  if not exists (select 1 from pg_extension where extname = 'pg_cron') then
    return '23 2 * * *|select app.erase_stale_invitations()|1';
  end if;
  execute $q$select concat_ws('|', min(schedule), min(command), count(*))
               from cron.job where jobname = 'invitation-housekeeping'$q$ into v;
  return v;
end $f$;
select is(pg_temp.schedule(), '23 2 * * *|select app.erase_stale_invitations()|1',
  'it runs once, every night, where pg_cron is installed');

-- ---------------------------------------------------------------------------
-- 2. the addresses in the invitations
-- ---------------------------------------------------------------------------
select tests.act_as_operator();
select count(*) as before from public.platform_audit_log \gset
select matches(pg_temp.run(), '^[1-9][0-9]*$', 'the first run changes something');

select is(pg_temp.address('day-89'), 'day-89@hk.example', 'day 89: the address is still there');
select is(pg_temp.address('day-91'), pg_temp.erased('day-91'), 'day 91: it is gone');
select is(pg_temp.address('revoked-89'), 'revoked-89@hk.example', 'revoked 89 days ago: still there');
select is(pg_temp.address('revoked-91'), pg_temp.erased('revoked-91'), 'revoked 91 days ago: gone');
select is(pg_temp.address('replaced'), pg_temp.erased('replaced'),
  'replaced: counted from its own end, not from the resend');
select is(pg_temp.address('replacement'), 'again@hk.example', 'its replacement keeps the address');
select is(pg_temp.address('pending'), 'pending@hk.example', 'a pending one keeps it');
select is(pg_temp.address('accepted'), 'accepted@hk.example', 'an accepted one is never touched');
select ok((select email_erased_at = :'now' from public.invitations
            where token_hash = sha256('day-91'::bytea)), 'the time of erasing is kept');
select ok((select role = 'viewer' and tenant_id = :'t' and expires_at is not null
             from public.invitations where token_hash = sha256('day-91'::bytea)),
  'and so is the history entry');

-- Expired rows stop blocking their address.
select ok((select expired_at = :'now' from public.invitations
            where token_hash = sha256('lapsed'::bytea)), 'an expired invitation is stamped');
select ok((select bool_and(expired_at is null) from public.invitations
            where token_hash in (sha256('pending'::bytea), sha256('accepted'::bytea),
                                 sha256('revoked-89'::bytea), sha256('replaced'::bytea))),
  'one that is pending or ended another way is not');

-- ---------------------------------------------------------------------------
-- 3. the accounts: all five conditions, one by one
-- ---------------------------------------------------------------------------
create function pg_temp.login(p_user uuid) returns text language sql as $f$
  select coalesce((select email::text from auth.users where id = p_user), 'deleted')
$f$;
select is(pg_temp.login(:'unused'), 'deleted', 'an account nobody used is deleted');
select is((select count(*) from public.profiles where user_id = :'unused'), 0::bigint,
  'with its profile');
select is(pg_temp.login(:'signed'), 'erased+' || :'signed' || '@erased.invalid',
  'one with history is erased instead');
select is((select count(*) from auth.one_time_tokens where user_id = :'signed'), 0::bigint,
  'without the password link that named the address');
select ok((select p.erased_at is not null and u.banned_until > now()
             from public.profiles p join auth.users u on u.id = p.user_id
            where u.id = :'signed'), 'and disabled');
select is(pg_temp.address('signed-in'), pg_temp.erased('signed-in'),
  'its invitation holds the placeholder of the invitation');
select is(pg_temp.login(:'own'), 'own-account@hk.example', 'not made by an invitation: kept');
select is(pg_temp.login(:'member'), 'member@hk.example', 'a member of a team: kept');
select is(pg_temp.login(:'joined'), 'joined-once@hk.example', 'joined once and left since: kept');
select is(pg_temp.login(:'worked'), 'worked-here@hk.example',
  'joined a team that was deleted since: kept');
select is(pg_temp.login(:'again'), 'invited-again@hk.example', 'with a pending invitation: kept');
select is(pg_temp.login(:'operator'), 'operator@hk.example', 'a platform operator: kept');
select is(pg_temp.login(:'lately'), 'ended-lately@hk.example',
  'with an invitation that ended ten days ago: kept, that one has 80 days left');
select is(pg_temp.address('lately-one'), 'ended-lately@hk.example', 'and keeps its address');
select is(pg_temp.address(l), pg_temp.erased(l), l || ': the old invitation is erased all the same')
  from unnest(array['own-account','member','joined-once','invited-again','ended-lately','operator']) l;

-- ---------------------------------------------------------------------------
-- 4. the record, and running it again
-- ---------------------------------------------------------------------------
create temp table entries as
  select * from public.platform_audit_log where action = 'invitation.addresses_erased'
     and created_at = :'now';
select is((select count(*) from entries), 1::bigint, 'one entry in the platform log');
select ok((select actor_id is null and actor_type = 'system' and metadata::text !~ '@'
                  and (metadata ->> 'invitations')::integer >= 10
                  and (metadata ->> 'accounts')::integer >= 2 from entries),
  'by the system, with counts and no address');
select count(*) as after from public.platform_audit_log \gset
select is(pg_temp.run(), '0', 'a second run changes nothing');
select is((select count(*) from public.platform_audit_log), (:after)::bigint, 'and records nothing');

-- What was kept waits for its own day.
select matches(pg_temp.run(81), '^[1-9][0-9]*$', '81 days later it runs again');
select is(pg_temp.address('lately-one'), pg_temp.erased('lately-one'), 'the later invitation is erased');
select is(pg_temp.login(:'lately'), 'deleted', 'and now its account');
select is(pg_temp.login(:'again'), 'invited-again@hk.example',
  'the one invited last still has 11 days');

select * from finish();
rollback;
