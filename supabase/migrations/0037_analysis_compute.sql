-- Migration 37 — spec 010 T017, T017a, T017c: app.analysis_compute.
-- Contract §5 rules 1, 3, 5, 6; order per data-model.md §7.
--
-- WHY THIS ONE IS `security definer` WHILE THE AGGREGATES ARE `invoker`.
-- It writes public.analysis_snapshots, which grants `authenticated` no INSERT
-- and no UPDATE at all and backs that with deny policies (0025). As invoker it
-- would be refused 42501 on its own first statement. The aggregates it calls
-- are invoker, and stay so, because a DIRECT call to one must read through the
-- caller's own RLS (contract §5 rule 1).
--
-- The consequence is the whole reason T017a exists. Inside a definer function
-- the effective role is the definer, and a nested invoker function runs as the
-- CURRENT role -- so the aggregates called through here read as this
-- function's owner and RLS does not filter them. `p_tenant_id` is therefore
-- the ONLY isolation on this path, and the guard below is not belt-and-braces
-- but the single thing standing between a caller and another tenant's figures.
-- audit.write in 0009_foundation_audit.sql is the precedent: a definer
-- function granted to authenticated, taking a tenant argument, guarding itself.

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
  if auth.uid() is not null then
    if not app.has_role(p_tenant_id,
           array['owner','admin','analyst','viewer']::app.member_role[]) then
      raise exception 'analysis_compute: no analysis access in tenant %', p_tenant_id
        using errcode = '42501';
    end if;
  end if;
  -- The auth.uid() is null branch is the worker running as the service role,
  -- which legitimately computes for any tenant. It is not an anonymous hole:
  -- anon holds no EXECUTE on this function, and an unauthenticated request
  -- runs as anon rather than as authenticated with a null uid.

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
  -- first, BORN STALE, and only then is anything read.
  --
  -- Born stale rather than born fresh: the read path serves only
  -- `stale_at is null` as fresh, and a stale snapshot with an empty payload is
  -- the COMPUTING state, not the stale state -- the two are told apart by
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
  -- that read it marked fresh -- a direct FR-025 breach, since our company is
  -- in every comparison.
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
  'is mandatory. Registers before it reads (data-model section 7) and clears '
  'stale_at only under the stale_gen test.';

-- Grants (contract §5 rule 1a). Granted to authenticated ONLY on the strength
-- of the in-function guard above; service_role for the worker.
revoke all on function app.analysis_compute(uuid, app.analysis_view_kind, jsonb) from public;
grant execute on function app.analysis_compute(uuid, app.analysis_view_kind, jsonb)
  to authenticated, service_role;
