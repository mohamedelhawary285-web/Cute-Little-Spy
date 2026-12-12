-- Migration 40 - P0 corrective: a null identity is not a trusted execution
--
-- Forward-only correction. Migrations 0001-0039 are applied and immutable; a
-- fix is a NEW file, never an edit (scripts/check_migrations.py forbids
-- modifying a migration already on the base branch). Every intended
-- behavioural change here is reproduced as an idempotent CREATE OR REPLACE,
-- so a fresh install and an already-migrated database converge on the same
-- final state.
--
-- THE DEFECT
-- ----------
-- Three SECURITY DEFINER functions gated their caller on the PRESENCE OF AN
-- IDENTITY:
--
--     if auth.uid() is not null then
--       if not app.has_role(p_tenant_id, ...) then
--         raise exception '... no analysis access in tenant %' using errcode = '42501';
--       end if;
--     end if;
--
-- The absent-identity branch was read as "the trusted worker". It is not: it
-- is "no identity was supplied", which is a different thing entirely, and the
-- two come apart in this codebase because THE APPLICATION ITSELF CREATES A
-- SESSION WITH NO IDENTITY.
--
-- apps/api/src/api/main.py opens the per-request transaction for EVERY request,
-- and for a request without a verifiable token it opens it with no claims at
-- all while still switching to the client role:
--
--     async with request_connection(
--         user_id=user.user_id if user else None, ...
--     ) as conn:
--
-- request_connection() then runs `set local role authenticated` with no
-- `request.jwt.claims`. auth.uid() is null in that session, and the role is
-- `authenticated`, which is EXACTLY the state the guard read as trusted.
--
-- The migration that introduced the pattern justified it by an assumption that
-- does not hold here (0027, 0037):
--
--     It is not an anonymous hole: `anon` holds no EXECUTE on this function,
--     and an unauthenticated request runs as `anon` rather than with a null uid
--     under `authenticated`.
--
-- `anon` is not the request path. The Supabase Data API is OFF by decision
-- (D41): the browser never reaches Postgres, so PostgREST never runs a request
-- as `anon`. The only client path is the FastAPI API, and it runs as
-- `authenticated` with a null uid for every unauthenticated request.
--
-- VERIFIED against the built schema, as `authenticated` with no claims:
--
--   * app.analysis_compute(tenant, 'comparison', filters) RETURNED a snapshot
--     id and wrote the row - a cross-tenant compute, for a tenant the caller
--     is not a member of, with the caller guard skipped.
--   * app.analysis_touch_read(tenant, snapshot) RETURNED normally - the
--     guard was skipped.
--   * audit.write(another_tenant, 'forged.action', ...) WROTE A ROW into
--     another tenant's audit trail, attributing it to any user id the caller
--     named. The audit trail is trusted precisely because it is append-only:
--     a forged row cannot afterwards be deleted.
--
-- The RLS policies did not stop any of it, because inside a SECURITY DEFINER
-- function the effective user is the definer's and RLS does not filter. The
-- in-function guard is the only isolation these paths have - which is what
-- the function's own comment says: "p_tenant_id is the only isolation and the
-- caller guard is mandatory".
--
-- THE RULE
-- --------
-- Trust is a property of the ROLE, not of the absence of an identity.
--
-- A session whose effective role holds BYPASSRLS (the table owner, the
-- service role, any operator role) can already do everything RLS would have
-- prevented, so it needs no in-function guard: that is the trusted worker.
-- Every other role is a client, and a client must prove membership in the
-- tenant it names - which it can only do with an identity, so a client
-- session without one is refused rather than exempted.
--
-- The effective role is read from the `role` setting, because inside a
-- SECURITY DEFINER function `current_user` is the definer's and cannot name
-- the caller. The `role` setting survives the definer switch, and 'none' -
-- the value when no SET ROLE has been performed - means the session user's
-- own role, which is how a direct connection as `authenticated` is recognised.
--
-- app.effective_role() is the single definition of that, so the three guards
-- below cannot drift apart.
--
-- WHAT IS NOT CHANGED, AND WHY
-- ----------------------------
-- Three other functions exempt a null identity. They are left alone because
-- each is protected by a gate OUTSIDE itself, and the exemption is
-- unreachable through a client role:
--
--   * app.tg_invitations_stamp_inviter (0010): the INSERT is refused by the
--     `invitations_insert` policy's WITH CHECK, which requires
--     app.has_role(tenant_id, ['owner']) - false without an identity.
--     Verified: "new row violates row-level security policy".
--   * app.tg_assignment_role_guard (0012): likewise refused by the
--     `user_assignments_insert` policy. Verified: "new row violates row-level
--     security policy".
--   * app.tg_columns_immutable (0003): the guarded columns are withheld from
--     the client's UPDATE grant altogether - "permission denied for table
--     tenants" - so the trigger is the second layer behind the grant.
--
-- Changing them as well would alter which error a client sees (the trigger
-- would refuse before the policy does) for no gain in isolation, and the
-- column-immutability trigger in particular exists to let an FK referential
-- action through.
--
-- THE WORKER
-- ----------
-- The trusted branch is the connection that does not assume a client role.
-- The worker computes as the service role, which holds BYPASSRLS, so it is
-- exempt exactly as before. It must NOT be built on api.db.request_connection(),
-- which switches to the client role: a worker on that path would be a client
-- with no identity and would now be refused, which is the intended outcome
-- for a client but not for the worker.

-- ===========================================================================
-- app.effective_role() - the role a statement is actually being made under.
-- ===========================================================================
-- 'none' is the value the `role` setting carries when no SET ROLE has been
-- performed; it means "the session user's own role". So a direct connection
-- as `authenticated` resolves to 'authenticated' rather than to 'none'.
create or replace function app.effective_role() returns text
language sql stable security definer set search_path = '' as $fn$
  select case
           when coalesce(current_setting('role', true), 'none') = 'none'
             then session_user::text
           else current_setting('role', true)
         end
$fn$;

comment on function app.effective_role() is
  'The role the current statement is made under: the role setting when one is '
  'set, otherwise the session user''s own role. Inside a SECURITY DEFINER '
  'function current_user is the definer''s and cannot name the caller; this '
  'can.';

-- ===========================================================================
-- app.is_trusted_execution() - is this role one that RLS does not bind?
-- ===========================================================================
-- BYPASSRLS or superuser. The table owner and the service role both hold
-- BYPASSRLS, so they are the trusted worker; `authenticated` holds neither,
-- so it is a client whose membership must be proven.
create or replace function app.is_trusted_execution() returns boolean
language sql stable security definer set search_path = '' as $fn$
  select exists (
    select 1
      from pg_catalog.pg_roles r
     where r.rolname = app.effective_role()
       and (r.rolbypassrls or r.rolsuper)
  )
$fn$;

comment on function app.is_trusted_execution() is
  'True when the effective role holds BYPASSRLS or is a superuser: the owner, '
  'the service role, any operator role. Those can already do what RLS would '
  'have prevented, so they need no in-function caller guard.';

-- A function created after 0015's blanket revoke still carries the default
-- EXECUTE to PUBLIC: that revoke was a point-in-time statement, not a default
-- privilege, so it does not reach a function created later.
revoke all on function app.effective_role() from public;
revoke all on function app.is_trusted_execution() from public;
grant execute on function app.effective_role() to authenticated, service_role;
grant execute on function app.is_trusted_execution() to authenticated, service_role;

-- ===========================================================================
-- app.analysis_compute - the caller guard, keyed on the role.
-- ===========================================================================
create or replace function app.analysis_compute(
  p_tenant_id uuid,
  p_view_kind app.analysis_view_kind,
  p_filters   jsonb
) returns uuid
language plpgsql volatile security definer set search_path = '' as $fn$
declare
  v_hash     text;
  v_snap     uuid;
  v_gen      bigint;
  v_payload  jsonb;
  v_started  timestamptz := pg_catalog.clock_timestamp();
  v_ms       integer;
  v_own      uuid;
begin
  -- 1. THE CALLER GUARD (T017a), before any read or any write.
  -- When there is an end user, the arguments stop being theirs to choose.
  --
  -- Keyed on the ROLE, not on the presence of an identity (migration 40). A
  -- client session that lost its claims is a client without a membership, and
  -- is refused; the trusted worker - the owner, the service role - is
  -- exempt, which is what the exemption was always for.
  if not app.is_trusted_execution() then
    if not app.has_role(p_tenant_id,
           array['owner','admin','analyst','viewer']::app.member_role[]) then
      raise exception 'analysis_compute: no analysis access in tenant %', p_tenant_id
        using errcode = '42501';
    end if;
  end if;

  -- 2. FR-021 (contract §5 rule 5). A suspended tenant's figures are neither
  -- computed nor served.
  if not exists (select 1 from public.tenants t
                  where t.id = p_tenant_id and t.status = 'active') then
    raise exception 'analysis_compute: tenant % is not active', p_tenant_id
      using errcode = 'P0021';
  end if;

  v_hash := app.analysis_filter_hash(p_filters);

  -- 3. REGISTER BEFORE READ (T017c, contract §5 rule 6).
  --
  -- The stale_gen counter can only protect a snapshot that an invalidation can
  -- FIND. On a cold request there is no snapshot and no dependency row, so an
  -- approval committing between the aggregate read and the insert would match
  -- nothing, bump nothing, and the brand-new snapshot would be published fresh
  -- on already-superseded data. So the row and its dependencies are written
  -- first, BORN STALE, and then anything is read.
  --
  -- Born stale rather than born fresh: the read path serves only
  -- `stale_at is null` as fresh, and a stale snapshot with an empty payload
  -- is the COMPUTING state, not the stale state -- the two are told apart by
  -- whether the payload is empty, NOT by computed_at: that column is NOT NULL
  -- default now(), so the born-stale row below already carries a computation
  -- time and can never report "never computed". FR-026's three states are
  -- defined on stale_at together with the emptiness of payload.
  insert into public.analysis_snapshots
         (tenant_id, view_kind, filter_hash, filters, payload, record_counts,
          computed_ms, stale_at, project_id)
  values (p_tenant_id, p_view_kind, v_hash, p_filters,
          '{}'::jsonb, '{}'::jsonb, 0, pg_catalog.now(),
          (p_filters ->> 'project_id')::uuid)
      on conflict (tenant_id, view_kind, filter_hash)
      do update set stale_at = coalesce(public.analysis_snapshots.stale_at, pg_catalog.now())
   returning id, stale_gen into v_snap, v_gen;

  -- The dependency pairs come from the filter set and the view kind alone --
  -- never from the data -- so they are fully known before any aggregate runs.
  insert into public.analysis_snapshot_deps (tenant_id, snapshot_id, dimension, company_id)
  select p_tenant_id, v_snap, d.dimension, d.company_id
    from app.analysis_dep_pairs(p_view_kind, p_filters) d
      on conflict do nothing;

  -- OUR OWN COMPANY's dependency rows, which analysis_dep_pairs structurally
  -- cannot supply: its signature carries no tenant id, and our company is
  -- implicit in the filter set (FR-001, data-model §6 rule 1) rather than
  -- listed. Without these a change to our own company would leave a snapshot
  -- that read it marked fresh -- a direct FR-025 breach, since our company
  -- is in every comparison.
  --
  -- Read from the BASE table, not v_approved_companies: the dependency records
  -- what this snapshot WOULD read, and an own company that is not yet approved
  -- must still invalidate the snapshot when it becomes approved.
  select c.id into v_own
    from public.companies c
   where c.tenant_id = p_tenant_id and c.kind = 'own';

  if v_own is not null then
    insert into public.analysis_snapshot_deps (tenant_id, snapshot_id, dimension, company_id)
    select p_tenant_id, v_snap, d.dimension, v_own
      from (select unnest(array['company','product','product_feature',
                                'price','market_share','location']
                          ::app.analysis_dimension[]) as dimension) d
        on conflict do nothing;
  end if;

  -- 4. Only now read the aggregates. These are the seconds that need
  -- protecting, and the window the counter closes.
  v_payload := case p_view_kind
                 when 'comparison'          then app.analysis_comparison(p_tenant_id, p_filters)
                 when 'executive_dashboard' then app.analysis_executive(p_tenant_id, p_filters)
               end;
  -- date_part, not extract: `extract(field from source)` is special grammar
  -- rather than an ordinary function call, so it cannot be schema-qualified --
  -- and under `search_path = ''` an unqualified call is what this file exists
  -- to avoid. date_part is the function form of the same operation.
  v_ms := greatest(0, (pg_catalog.date_part(
            'epoch', pg_catalog.clock_timestamp() - v_started) * 1000)::integer);

  -- 5. Store the payload, and clear staleness ONLY if nothing moved
  -- underneath. payload and record_counts are written in the same statement
  -- and never separately (contract §3), so a figure and its own provenance
  -- cannot drift apart.
  update public.analysis_snapshots s
     set payload       = v_payload - 'record_counts',
         record_counts = coalesce(v_payload -> 'record_counts', '{}'::jsonb),
         computed_at   = pg_catalog.now(),
         computed_ms   = v_ms,
         compute_failed_at = null,
         compute_error = null,
         stale_at      = null
   where s.tenant_id = p_tenant_id
     and s.id = v_snap
     and s.stale_gen = v_gen;          -- 0 rows => invalidated mid-compute

  if not found then
    -- An approval landed while this compute was reading. Store the newer
    -- payload -- it IS newer than what was there -- but leave the snapshot
    -- STALE and ask for another pass. Clearing stale_at here would publish a
    -- figure that predates the approval, and FR-029's backstop sweeps only
    -- snapshots STILL marked stale, so nothing would ever recover it.
    update public.analysis_snapshots s
       set payload       = v_payload - 'record_counts',
           record_counts = coalesce(v_payload -> 'record_counts', '{}'::jsonb),
           computed_at   = pg_catalog.now(),
           computed_ms   = v_ms
     where s.tenant_id = p_tenant_id and s.id = v_snap;

    perform app.enqueue_analysis_recompute(p_tenant_id, p_view_kind, v_hash);
  end if;

  return v_snap;
end $fn$;

comment on function app.analysis_compute(uuid, app.analysis_view_kind, jsonb) is
  'Computes and persists one snapshot. Definer because it writes a table with no '
  'client write grant, so p_tenant_id is the only isolation and the caller guard '
  'is mandatory - and the guard is keyed on the caller''s ROLE (migration 40), so '
  'a client session without an identity is refused rather than exempted. '
  'Registers before it reads (data-model section 7) and clears stale_at only '
  'under the stale_gen test.';

-- ===========================================================================
-- app.analysis_touch_read - the same guard, for the same reason.
-- ===========================================================================
-- The update is scoped by BOTH tenant_id and id. A snapshot id alone is never
-- enough: were it keyed on id only, a member of tenant A could stamp -- and by
-- the stamp's success or failure confirm the existence of -- tenant B's
-- snapshot, which is a cross-tenant oracle even though it discloses no figure.
create or replace function app.analysis_touch_read(
  p_tenant_id   uuid,
  p_snapshot_id uuid
) returns void
language plpgsql security definer set search_path = '' as $fn$
begin
  -- The guard of app.analysis_compute, for the same reason: inside a definer
  -- function the effective role is the definer's, so RLS does not filter and
  -- p_tenant_id would otherwise be the caller's to choose freely. Keyed on the
  -- ROLE (migration 40), so a client session without an identity is refused.
  if not app.is_trusted_execution() then
    if not app.has_role(p_tenant_id,
           array['owner','admin','analyst','viewer']::app.member_role[]) then
      raise exception 'analysis_touch_read: no analysis access in tenant %', p_tenant_id
        using errcode = '42501';
    end if;
  end if;

  update public.analysis_snapshots
     set last_read_at = now()
   where tenant_id = p_tenant_id
     and id = p_snapshot_id;
end $fn$;

comment on function app.analysis_touch_read(uuid, uuid) is
  'Sets analysis_snapshots.last_read_at and nothing else (FR-029). Definer, '
  'with the caller guard of contracts/sql-interface.md section 5 rule 1 - keyed '
  'on the caller''s role since migration 40.';

-- ===========================================================================
-- audit.write - the same guard, and the same hole.
-- ===========================================================================
-- This function is SECURITY DEFINER and granted to `authenticated` (the
-- contract fixes both), and it takes the tenant and the actor as arguments.
-- Unguarded, that let ANY authenticated caller insert a row into ANY tenant's
-- audit trail attributed to ANY person - verified against the built schema.
-- An audit trail that an outsider can write to is worse than none, because it
-- is trusted: it is append-only precisely so that what it says can be relied
-- on, and the forged row cannot afterwards be deleted.
--
-- So when there is an end user, the arguments stop being theirs to choose:
-- the tenant must be one they belong to, and the actor is who they are. A
-- context with no end user - the service role, a background job - keeps the
-- explicit actor, which is the only way to record an action taken on behalf
-- of someone who is not the caller.
--
-- Keyed on the ROLE since migration 40: the condition used to be the
-- PRESENCE OF AN IDENTITY, and the application opens an `authenticated`
-- session with no identity for every unauthenticated request - so the absent
-- identity was reachable, and a caller with no identity could write into
-- another tenant's trail, attributing the row to any user it named.
--
-- The trusted branch is unchanged, deliberately: app.transition_record
-- (0030) records a SYSTEM transition with no actor at all, and a rule that
-- demanded an explicit actor there would break every system transition. The
-- branch is reachable only by a role that holds BYPASSRLS.
create or replace function audit.write(
  p_tenant uuid, p_action text, p_entity_type text, p_entity_id uuid default null,
  p_metadata jsonb default '{}'::jsonb, p_actor_type app.actor_type default 'user',
  p_actor_id uuid default null, p_ip inet default null) returns bigint
language plpgsql security definer set search_path = '' as $fn$
declare v_id bigint; v_actor uuid;
begin
  if p_tenant is null then
    raise exception 'audit.write requires a tenant' using errcode = '22004';
  end if;

  if not app.is_trusted_execution() then
    if not app.has_membership(p_tenant) then
      raise exception 'audit.write: no membership in tenant %', p_tenant
        using errcode = '42501';
    end if;
    v_actor := auth.uid();
    -- The writer type is not an end user's to choose either: 'service' and
    -- 'system' name machine writers, and a member planting a 'system' row
    -- would forge machine-attributed provenance in a trail that is trusted
    -- precisely because it is append-only. Same rationale as the tenant and
    -- actor guard above.
    p_actor_type := 'user';
  else
    v_actor := coalesce(p_actor_id, auth.uid());
  end if;

  insert into public.audit_log (tenant_id, actor_id, actor_type, action,
                                entity_type, entity_id, metadata, ip)
  values (p_tenant, v_actor, p_actor_type, p_action,
          p_entity_type, p_entity_id, p_metadata, p_ip)
  returning id into v_id;
  return v_id;
end $fn$;

comment on function audit.write(uuid,text,text,uuid,jsonb,app.actor_type,uuid,inet) is
  'Appends one row to a tenant''s audit trail in the same transaction as the '
  'change it records. The tenant and the actor guard is keyed on the caller''s '
  'ROLE since migration 40: a client must be a member of the tenant it names, '
  'and a client session with no identity is refused rather than exempted.';
