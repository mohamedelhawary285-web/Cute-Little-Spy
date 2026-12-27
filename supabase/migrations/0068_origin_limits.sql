-- 0068 — visitor origin limits for spec 002 (T005, R2, R9; contracts/sql-interface.md).
-- Proven by `supabase/tests/565_origin_limits.sql`.
--
-- With sign-in proxied through the web server (R1), the visitor's address backs
-- two separate per-origin counters: `origin` for `/auth/*` attempts and
-- `invite_origin` for failed `POST /invitations/accept` attempts. A non-failure
-- reserves an attempt first and gives it back; `app.throttle_refund` needs an
-- email address and `app.throttle_refund_one` is granted to nobody. This new
-- function refunds ONE attempt of either visitor scope only -- never of `email`,
-- where giving an attempt back would let a caller reset a password-guess cap.

-- The check on `auth_throttle.scope` gains the new scope.
alter table public.auth_throttle
  drop constraint auth_throttle_scope_check;
alter table public.auth_throttle
  add constraint auth_throttle_scope_check
  check (scope in ('email', 'origin', 'invite_origin'));

create or replace function app.origin_attempt_refund(
  p_scope    text,
  p_key_hash bytea)
returns void
language plpgsql security definer set search_path = '' as $fn$
begin
  if p_scope is null or p_scope not in ('origin', 'invite_origin') then
    raise exception 'origin_attempt_refund accepts origin and invite_origin only'
      using errcode = '22023';
  end if;

  update public.auth_throttle
     set failure_count = greatest(0, failure_count - 1)
   where scope = p_scope
     and key_hash = p_key_hash
     and window_start = date_trunc('hour', now());
end $fn$;

-- PUBLIC's built-in EXECUTE default cannot be revoked by default privileges.
revoke all on function app.origin_attempt_refund(text, bytea) from public, anon;
grant execute on function app.origin_attempt_refund(text, bytea)
  to authenticated, service_role;
