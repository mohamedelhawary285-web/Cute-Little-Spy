-- pgTAP: what the `/auth/*` proxy needs — spec 001 T055–T057, FR-019,
-- FR-021, FR-021c; migration 0054.
--
-- `app.throttle_reserve` counts an attempt BEFORE the password is checked, so a
-- concurrent burst cannot be admitted past the cap; `app.throttle_refund` gives
-- the slot back for anything that was not a failed password. `audit.record_session` is the only path by which the
-- API (as `security_event_writer`, D57) writes FR-019's two sign-in outcomes to
-- `platform_audit_log`: exactly those two actions, a closed set of refusal
-- reasons, and never an address.

begin;
select plan(16);

select tests.create_user('signin@ap.example') as u \gset

-- 1-5. reserve and refund
select is((select prior_failures::text || ':' || allowed::text
             from app.throttle_reserve(sha256('ap-a'::bytea), sha256('ap-o1'::bytea))),
  '0:true', 'a first attempt is admitted, with no failure before it');
select is((select failure_count from public.auth_throttle
            where scope = 'email' and key_hash = sha256('ap-a'::bytea)),
  1, 'the attempt is reserved: counted before the password is checked');
select app.throttle_refund(sha256('ap-a'::bytea), sha256('ap-o1'::bytea));
select is((select failure_count from public.auth_throttle
            where scope = 'email' and key_hash = sha256('ap-a'::bytea)),
  0, 'a refund gives the slot back (a success is not a failure)');
-- Ten reservations kept (ten failed passwords), from ten different origins:
do $$ begin
  for i in 1..10 loop
    perform app.throttle_reserve(sha256('ap-b'::bytea), sha256(('ap-o' || i)::bytea));
  end loop;
end $$;
select is((select allowed::text || ':' || (retry_after_seconds > 0)::text
             from app.throttle_reserve(sha256('ap-b'::bytea), sha256('ap-o99'::bytea))),
  'false:true', 'the eleventh reservation is refused, with a retry time');
select is((select failure_count from public.auth_throttle
            where scope = 'email' and key_hash = sha256('ap-b'::bytea)),
  10, 'and a refused reservation leaves the count at the cap, not past it');

-- 6-8. privileges
select ok(has_function_privilege('authenticated',
  'app.throttle_reserve(bytea,bytea,integer,integer,integer)', 'execute'),
  'authenticated may reserve, like the two counting functions it accompanies');
select ok(has_function_privilege('security_event_writer',
  'audit.record_session(text,uuid,text,text,inet,text)', 'execute'),
  'security_event_writer may record a sign-in outcome');
select ok(not has_function_privilege('authenticated',
  'audit.record_session(text,uuid,text,text,inet,text)', 'execute'),
  'authenticated may not (no forged sessions)');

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

-- 9-10. session.started carries the strength, and the actor
select isnt(pg_temp.as_writer(format(
  $$select audit.record_session('session.started', %L, 'aal1', null, '203.0.113.5', 'req-s')$$,
  :'u')), null, 'a started session is recorded');
select is((select metadata->>'aal' || ':' || (actor_id = :'u')::text || ':' || (metadata->>'request_id')
             from public.platform_audit_log where action = 'session.started'
            order by id desc limit 1),
  'aal1:true:req-s', 'with metadata.aal, the actor and the request id');

-- 11-12. session.refused carries a reason and NO actor, whatever is passed
select isnt(pg_temp.as_writer(format(
  $$select audit.record_session('session.refused', %L, null, 'invalid_credentials')$$, :'u')),
  null, 'a refusal is recorded');
select is((select (actor_id is null)::text || ':' || (metadata->>'reason')
                  || ':' || (metadata - 'reason')::text
             from public.platform_audit_log where action = 'session.refused'
            order by id desc limit 1),
  'true:invalid_credentials:{}',
  'with the reason only: no actor (that would confirm an account), no address');

-- 13-16. the closed sets
select is(pg_temp.as_writer($$select audit.record_session('session.refused', null, null,
          'wrong password for a@b.example')$$), 'error:22023',
  'a free-text reason is refused (it is where an address would leak)');
select is(pg_temp.as_writer($$select audit.record_session('membership.removed', null, 'aal1', null)$$),
  'error:22023', 'any other action is refused');
select is(pg_temp.as_writer($$select audit.record_session('session.started', null, 'aal1', null)$$),
  'error:22023', 'a started session without an actor is refused');
select is(pg_temp.as_writer(format(
  $$select audit.record_session('session.started', %L, 'aal9', null)$$, :'u')),
  'error:22023', 'an unknown assurance level is refused');

select * from finish();
rollback;
