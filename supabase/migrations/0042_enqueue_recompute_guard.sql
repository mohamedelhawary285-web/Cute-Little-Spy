-- Migration 42 — FR-030's computing answer: grant the request path the enqueue.
--
-- 0034 granted app.enqueue_analysis_recompute to service_role only, on the
-- recorded assumption that "no client role touches the queue": the function
-- is reached from the invalidation triggers (which run as the table owner)
-- and from app.analysis_compute (security definer, running as its owner).
--
-- Spec 010's routes added a third caller. When the 5-second inline bound fires
-- (FR-030 / SC-013, contract §3), _serve registers the recompute and answers
-- `computing` — apps/api/src/api/routers/analysis.py calls
-- app.enqueue_analysis_recompute directly, as `authenticated`. Verified
-- against the built schema by forcing the bound (an ACCESS EXCLUSIVE lock on
-- public.prices held across the request): the timeout was caught as designed
-- and the route then died with 42501 "permission denied for function
-- enqueue_analysis_recompute" — a 500 where the contract promises a 200
-- computing body. The defect was invisible to the suite because no test ever
-- trips the bound, so the computing answer had never once been delivered.
--
-- The grant follows migration 40's rule rather than 0034's blanket stance:
-- trust is a property of the ROLE, not of the call site. `authenticated` may
-- now EXECUTE the function, and the function itself carries the same
-- role-keyed caller guard as app.analysis_compute and
-- app.analysis_touch_read — a role holding BYPASSRLS is the trusted worker
-- and needs no guard; every other caller must hold an analysis role in
-- p_tenant_id. Without the guard, an EXECUTE grant would let any member of
-- any tenant enqueue work for another tenant and probe its snapshots'
-- existence through the returned message id.
--
-- The queue TABLES stay closed to every client role, and pgmq.send runs
-- inside this definer, so the caller needs no pgmq privilege at all — 205's
-- schema-usage assertion is unchanged; only its EXECUTE assertion moves to
-- the guarded grant, and 208 holds the guard's regression.

create or replace function app.enqueue_analysis_recompute(
  p_tenant_id   uuid,
  p_view_kind   app.analysis_view_kind,
  p_filter_hash text
) returns bigint
language plpgsql volatile security definer set search_path = '' as $fn$
declare v_msg_id bigint;
begin
  -- THE CALLER GUARD, keyed on the role (migration 40's rule). When there is
  -- an end user, the arguments stop being theirs to choose.
  if not app.is_trusted_execution() then
    if not app.has_role(p_tenant_id,
           array['owner','admin','analyst','viewer']::app.member_role[]) then
      raise exception 'enqueue_analysis_recompute: no analysis access in tenant %', p_tenant_id
        using errcode = '42501';
    end if;
  end if;

  -- Already pending for this exact question? Then this call is a duplicate of
  -- work that has not started, and adding a second message would have the
  -- worker compute the same aggregate twice.
  if exists (
    select 1 from pgmq.q_analysis q
     where (q.read_ct = 0 or q.vt <= pg_catalog.clock_timestamp())
       and q.message ->> 'tenant_id'   = p_tenant_id::text
       and q.message ->> 'view_kind'   = p_view_kind::text
       and q.message ->> 'filter_hash' = p_filter_hash
  ) then
    return null;
  end if;

  -- The payload carries the FILTER SET, not only its hash — see 0034's note
  -- on why. The filters are read from the snapshot row, which
  -- app.analysis_compute has already registered by the time it can re-enqueue,
  -- and which the invalidation path matched to find this hash at all. If no
  -- snapshot exists the hash is unusable, so there is nothing to enqueue.
  select pgmq.send('analysis', pg_catalog.jsonb_build_object(
           'tenant_id',   s.tenant_id,
           'view_kind',   s.view_kind,
           'filter_hash', s.filter_hash,
           'filters',     s.filters))
    into v_msg_id
    from public.analysis_snapshots s
   where s.tenant_id = p_tenant_id
     and s.view_kind = p_view_kind
     and s.filter_hash = p_filter_hash;

  return v_msg_id;
end $fn$;

comment on function app.enqueue_analysis_recompute(uuid, app.analysis_view_kind, text) is
  'The single enqueue path for compute_analysis. Granted to authenticated for '
  'FR-030''s request-path computing answer, and guarded by the role-keyed '
  'caller check of migration 40 — a client must hold an analysis role in the '
  'named tenant. Deduplicates against PENDING messages only (vt <= now()), '
  'never against succeeded, running or dead-lettered work.';

-- Grants. Explicit revoke first: a function created after 0015's blanket
-- revoke still carries the default EXECUTE to PUBLIC, and the CREATE OR
-- REPLACE above re-establishes the body, not the privileges of 0034.
revoke all on function app.enqueue_analysis_recompute(uuid, app.analysis_view_kind, text) from public;
grant execute on function app.enqueue_analysis_recompute(uuid, app.analysis_view_kind, text)
  to authenticated, service_role;
