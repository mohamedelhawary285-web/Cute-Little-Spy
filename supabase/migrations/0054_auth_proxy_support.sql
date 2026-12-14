-- 0054 — what the `/auth/*` proxy needs from the database (spec 001 T055,
-- T056, T057; FR-019, FR-021, FR-021b, FR-021d; D48 / research RD-01).
-- Proven by `supabase/tests/165_auth_proxy_support.sql`.
--
-- 1. `app.throttle_peek` — the counters CONSULTED, not counted.
--    `app.throttle_check_and_count` (0014) counts a failure and reports the
--    decision in one step, by design: a caller cannot probe the limit without
--    paying into it. That is right for recording a failure and wrong for the
--    check that must come FIRST: consulted before every attempt, it would count
--    every success as a failure. The peek reads the current window's failure
--    count for one key and the seconds until that window ends, and writes
--    nothing. It reveals no more than the count function already does, to the
--    same callers, and it reveals nothing about whether an address has an
--    account: failures are counted for unknown addresses exactly as for known
--    ones (FR-021c).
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
-- 1. app.throttle_peek
-- ---------------------------------------------------------------------------
create or replace function app.throttle_peek(p_scope text, p_key_hash bytea)
returns table (failures integer, retry_after_seconds integer)
language sql stable security definer set search_path = '' as $fn$
  select coalesce((select t.failure_count
                     from public.auth_throttle t
                    where t.scope = p_scope
                      and t.key_hash = p_key_hash
                      and t.window_start = date_trunc('hour', now())), 0),
         greatest(1, ceil(extract(epoch from
           (date_trunc('hour', now()) + interval '1 hour' - now())))::integer)
$fn$;

revoke all on function app.throttle_peek(text, bytea) from public;
grant execute on function app.throttle_peek(text, bytea) to authenticated, service_role;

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
