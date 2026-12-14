-- 0054 — what the `/auth/*` proxy needs from the database (spec 001 T055,
-- T056, T057; FR-019, FR-021, FR-021b, FR-021d; D48 / research RD-01).
-- Proven by `supabase/tests/165_auth_proxy_support.sql`.
--
-- 1. `app.throttle_reserve` / `app.throttle_refund` -- the counters consulted
--    ATOMICALLY. `app.throttle_check_and_count` (0014) counts and decides in
--    one step, which is right for a failure but not for the check that must
--    come before an attempt: a read-then-attempt check lets N concurrent
--    requests all read nine failures and all reach the password check,
--    admitting more than ten guesses an hour (FR-021). So every attempt
--    RESERVES a slot first -- one atomic upsert per counter, which serialises
--    concurrent attempts on the counter row -- and is refused if that slot is
--    past the cap. An attempt that turns out not to be a failure (a success,
--    a provider error, a magic link or a reset) is refunded afterwards. A
--    burst therefore admits at most the cap, whatever the interleaving.
--    Counted for unknown addresses exactly as for real ones (FR-021c).
--
-- 2. `audit.record_session` — FR-019's `session.started` and `session.refused`.
--    Both belong in `platform_audit_log` (no tenant is chosen at sign-in), and
--    its only writer, `audit.write_platform`, is granted to the service role
--    alone, which the API may not assume (D18, security.md T9). The new function
--    accepts exactly the two actions and a closed set of refusal reasons, stores
--    no address (FR-019, FR-021c: the address is never written anywhere), and is
--    executable by `security_event_writer` -- the API's one out-of-band role
--    (D57, amended in the same pull request to cover sign-in outcomes) -- and the
--    service role. Like a refusal, the record is written after the response, in
--    its own transaction, so recording cannot change or time the answer.

-- ---------------------------------------------------------------------------
-- 1. app.throttle_reserve / app.throttle_refund
-- ---------------------------------------------------------------------------
create or replace function app.throttle_reserve(
  p_email_hash      bytea,
  p_origin_hash     bytea,
  p_email_limit     integer default 10,
  p_origin_limit    integer default 100,
  p_distinct_limit  integer default 20)
returns table (allowed boolean, retry_after_seconds integer, prior_failures integer)
language plpgsql security definer set search_path = '' as $fn$
declare
  v_window timestamptz := date_trunc('hour', now());
  v_retry  integer := greatest(1, ceil(extract(epoch from
                        (date_trunc('hour', now()) + interval '1 hour' - now())))::integer);
  v_email  integer;
  v_origin integer;
  v_pair   boolean;
begin
  insert into public.auth_throttle (scope, key_hash, window_start, failure_count, last_failure_at)
  values ('email', p_email_hash, v_window, 1, now())
  on conflict (scope, key_hash, window_start) do update
    set failure_count = public.auth_throttle.failure_count + 1, last_failure_at = now()
  returning failure_count into v_email;
  if v_email > p_email_limit then
    perform app.throttle_refund_one('email', p_email_hash);
    return query select false, v_retry, v_email - 1;
    return;
  end if;

  insert into public.auth_throttle (scope, key_hash, window_start, failure_count, last_failure_at)
  values ('origin', p_origin_hash, v_window, 1, now())
  on conflict (scope, key_hash, window_start) do update
    set failure_count = public.auth_throttle.failure_count + 1, last_failure_at = now()
  returning failure_count into v_origin;
  if v_origin > p_origin_limit then
    perform app.throttle_refund_one('email', p_email_hash);
    perform app.throttle_refund_one('origin', p_origin_hash);
    return query select false, v_retry, v_email - 1;
    return;
  end if;

  -- The distinct-address cap: a pair is an attempt whatever its outcome, so it
  -- stays recorded even when the attempt is refunded.
  select d.allowed into v_pair
    from app.throttle_count_distinct_pair(p_origin_hash, p_email_hash, p_distinct_limit) d;
  if not v_pair then
    perform app.throttle_refund_one('email', p_email_hash);
    perform app.throttle_refund_one('origin', p_origin_hash);
    return query select false, v_retry, v_email - 1;
    return;
  end if;

  return query select true, 0, v_email - 1;
end $fn$;

create or replace function app.throttle_refund_one(p_scope text, p_key_hash bytea)
returns void
language sql security definer set search_path = '' as $fn$
  update public.auth_throttle
     set failure_count = greatest(0, failure_count - 1)
   where scope = p_scope and key_hash = p_key_hash
     and window_start = date_trunc('hour', now())
$fn$;

-- A reserved attempt that was not a failed password: give the slot back.
create or replace function app.throttle_refund(p_email_hash bytea, p_origin_hash bytea)
returns void
language plpgsql security definer set search_path = '' as $fn$
begin
  perform app.throttle_refund_one('email', p_email_hash);
  perform app.throttle_refund_one('origin', p_origin_hash);
end $fn$;

revoke all on function app.throttle_reserve(bytea, bytea, integer, integer, integer) from public;
revoke all on function app.throttle_refund_one(text, bytea) from public;
revoke all on function app.throttle_refund(bytea, bytea) from public;
-- Same callers as the two 0014 counters they accompany.
grant execute on function app.throttle_reserve(bytea, bytea, integer, integer, integer)
  to authenticated, service_role;
grant execute on function app.throttle_refund(bytea, bytea) to authenticated, service_role;

-- ---------------------------------------------------------------------------
-- 2. audit.record_session
-- ---------------------------------------------------------------------------
create or replace function audit.record_session(
  p_action     text,
  p_actor      uuid,
  p_aal        text,
  p_reason     text,
  p_ip         inet default null,
  p_request_id text default null)
returns bigint
language plpgsql security definer set search_path = '' as $fn$
declare
  v_metadata jsonb;
begin
  if p_action = 'session.started' then
    -- A session has a person and a strength; nothing else is recorded.
    if p_actor is null or p_aal is null or p_aal !~ '^aal[1-3]$' then
      raise exception 'session.started needs an actor and an aal'
        using errcode = '22023';
    end if;
    v_metadata := jsonb_build_object('aal', p_aal);
  elsif p_action = 'session.refused' then
    -- Closed: a free-text reason is where an address would end up.
    if p_reason is null
       or p_reason not in ('invalid_credentials', 'rate_limited', 'provider_unavailable') then
      raise exception 'session.refused needs a known reason' using errcode = '22023';
    end if;
    -- A refusal has no actor: naming one would say the address has an account.
    p_actor := null;
    v_metadata := jsonb_build_object('reason', p_reason);
  else
    raise exception 'audit.record_session records sign-in outcomes only'
      using errcode = '22023';
  end if;

  if p_request_id is not null then
    v_metadata := v_metadata || jsonb_build_object('request_id', left(p_request_id, 100));
  end if;

  return audit.write_platform(p_action, 'session', null, v_metadata,
                              'user'::app.actor_type, p_actor, p_ip);
end $fn$;

revoke all on function audit.record_session(text, uuid, text, text, inet, text) from public;
grant execute on function audit.record_session(text, uuid, text, text, inet, text)
  to security_event_writer, service_role;
