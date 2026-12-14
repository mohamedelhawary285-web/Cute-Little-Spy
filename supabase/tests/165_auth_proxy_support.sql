-- pgTAP: what the `/auth/*` proxy needs — spec 001 T055–T057, FR-019,
-- FR-021, FR-021c; migration 0054.
--
-- `app.throttle_peek` reads a window's failure count without counting, so the
-- proxy can consult the counters before an attempt without turning every
-- success into a failure. `audit.record_session` is the only path by which the
-- API (as `security_event_writer`, D57) writes FR-019's two sign-in outcomes to
-- `platform_audit_log`: exactly those two actions, a closed set of refusal
-- reasons, and never an address.

begin;
select plan(14);

select tests.create_user('signin@ap.example') as u \gset

-- 1-3. the peek
select is((select failures from app.throttle_peek('email', sha256('ap-none'::bytea))), 0,
  'a key with no window row has zero failures');
do $$ begin
  perform app.throttle_check_and_count('email', sha256('ap-one'::bytea), 10);
  perform app.throttle_check_and_count('email', sha256('ap-one'::bytea), 10);
end $$;
select is((select failures from app.throttle_peek('email', sha256('ap-one'::bytea))), 2,
  'the peek reads the current window''s count');
select is((select failures from app.throttle_peek('email', sha256('ap-one'::bytea))), 2,
  'and does not count: peeking twice leaves it at two');

-- 4-6. privileges
select ok(has_function_privilege('authenticated', 'app.throttle_peek(text,bytea)', 'execute'),
  'authenticated may peek, like the two counting functions it accompanies');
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

-- 7-8. session.started carries the strength, and the actor
select isnt(pg_temp.as_writer(format(
  $$select audit.record_session('session.started', %L, 'aal1', null, '203.0.113.5', 'req-s')$$,
  :'u')), null, 'a started session is recorded');
select is((select metadata->>'aal' || ':' || (actor_id = :'u')::text || ':' || (metadata->>'request_id')
             from public.platform_audit_log where action = 'session.started'
            order by id desc limit 1),
  'aal1:true:req-s', 'with metadata.aal, the actor and the request id');

-- 9-10. session.refused carries a reason and NO actor, whatever is passed
select isnt(pg_temp.as_writer(format(
  $$select audit.record_session('session.refused', %L, null, 'invalid_credentials')$$, :'u')),
  null, 'a refusal is recorded');
select is((select (actor_id is null)::text || ':' || (metadata->>'reason')
                  || ':' || (metadata - 'reason')::text
             from public.platform_audit_log where action = 'session.refused'
            order by id desc limit 1),
  'true:invalid_credentials:{}',
  'with the reason only: no actor (that would confirm an account), no address');

-- 11-14. the closed sets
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
