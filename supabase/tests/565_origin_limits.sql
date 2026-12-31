-- pgTAP: the origin limits of spec 002 (T004, R9, R2; migration 0068).
--
-- With sign-in proxied through the web server, the same visitor address backs
-- both the sign-in origin limit (`origin`) and the failed-acceptance limit
-- (`invite_origin`). A success or a non-failure must give back ONE attempt of
-- either visitor limit, never of the per-email limit, and never below zero.
-- `app.throttle_refund_one` stays ungranted, so no caller can reset an email's
-- counter through this new function.

begin;
select plan(16);

-- 1-3. the new scope is accepted by the table's check constraint
select lives_ok(
  $$insert into public.auth_throttle (scope, key_hash, window_start, failure_count)
    values ('invite_origin', sha256('565-invite'::bytea), date_trunc('hour', now()), 3),
           ('origin', sha256('565-origin'::bytea), date_trunc('hour', now()), 1)$$,
  'invite_origin is a valid throttle scope');
select is((select failure_count from public.auth_throttle
            where scope = 'invite_origin' and key_hash = sha256('565-invite'::bytea)),
  3, 'the invite_origin counter is stored');
select is((select count(*)::integer from pg_constraint where conname = 'auth_throttle_scope_check'
             and pg_get_constraintdef(oid) like '%invite_origin%'),
  1, 'the check constraint names invite_origin');

-- 4. the new function exists with the exact documented signature
select ok((select 'app.origin_attempt_refund(text,bytea)'::regprocedure is not null),
  'app.origin_attempt_refund(text, bytea) exists');

-- 5. gives back one attempt for the two visitor scopes only
select app.origin_attempt_refund('origin', sha256('565-origin'::bytea));
select app.origin_attempt_refund('invite_origin', sha256('565-invite'::bytea));
select results_eq(
  $$select scope, failure_count from public.auth_throttle
     where key_hash in (sha256('565-origin'::bytea), sha256('565-invite'::bytea))
     order by scope$$,
  $$values ('invite_origin'::text, 2), ('origin'::text, 0)$$,
  'one attempt is given back for each visitor scope');

-- 6-7. an unrelated window or key is never touched
insert into public.auth_throttle (scope, key_hash, window_start, failure_count)
  values ('origin', sha256('565-other'::bytea), date_trunc('hour', now()) - interval '1 hour', 5);
select app.origin_attempt_refund('origin', sha256('565-other'::bytea));
select is((select failure_count from public.auth_throttle
            where scope = 'origin' and key_hash = sha256('565-other'::bytea)),
  5, 'an earlier hour is never refunded');
select app.origin_attempt_refund('origin', sha256('565-origin'::bytea));
select is((select failure_count from public.auth_throttle
            where scope = 'origin' and key_hash = sha256('565-origin'::bytea)),
  0, 'refunding again never goes below zero');

-- 8-10. email, and any other scope, is refused
insert into public.auth_throttle (scope, key_hash, window_start, failure_count)
  values ('email', sha256('565-email'::bytea), date_trunc('hour', now()), 4);
create function pg_temp.try_refund(p_scope text) returns text
language plpgsql as $f$
declare v text;
begin
  perform app.origin_attempt_refund(p_scope, sha256('565-email'::bytea));
  return 'ok';
exception when others then
  return 'error:' || sqlstate;
end $f$;
select is(pg_temp.try_refund('email'), 'error:22023',
  'an email attempt cannot be refunded (that would reset a password-guess cap)');
select is(pg_temp.try_refund('other'), 'error:22023',
  'any scope other than origin and invite_origin is refused');
select is((select failure_count from public.auth_throttle
            where scope = 'email' and key_hash = sha256('565-email'::bytea)),
  4, 'the refused calls left the email counter as it was');

-- 11-16. who may call it
select ok(has_function_privilege('authenticated',
  'app.origin_attempt_refund(text,bytea)', 'execute'),
  'authenticated may refund a visitor attempt');
select ok(has_function_privilege('service_role',
  'app.origin_attempt_refund(text,bytea)', 'execute'),
  'service_role may refund a visitor attempt');
select ok(not has_function_privilege('anon',
  'app.origin_attempt_refund(text,bytea)', 'execute'),
  'anon may not');
select ok(not has_function_privilege('public',
  'app.origin_attempt_refund(text,bytea)', 'execute'),
  'public may not');
select ok(not has_function_privilege('security_event_writer',
  'app.origin_attempt_refund(text,bytea)', 'execute'),
  'the audit-only role may not');
select ok(not has_function_privilege('authenticated',
  'app.throttle_refund_one(text,bytea)', 'execute'),
  'refunding a single email attempt stays ungranted');

select * from finish();
rollback;
