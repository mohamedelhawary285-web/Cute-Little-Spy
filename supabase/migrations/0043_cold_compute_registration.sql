-- Migration 43 -- the cold-compute registration race (FR-025).
--
-- app.analysis_compute registered its snapshot and dependency rows before
-- reading the aggregates, and migration 37's comment claimed that closed the
-- window an approval could slip through. It does not. Registration and
-- aggregate run in ONE transaction, so those rows are invisible to every other
-- session until it commits. An approval committing after the aggregate read and
-- before that commit calls app.invalidate_analysis_snapshots, whose matcher
-- joins analysis_snapshots to analysis_snapshot_deps, finds neither row, and
-- bumps no stale_gen. The compute's `and s.stale_gen = v_gen` test then passes
-- on an UNMOVED counter and clears stale_at -- publishing, as fresh, a payload
-- that predates the approval. FR-029's backstop sweeps only snapshots still
-- marked stale, so no later pass recovers it.
--
-- stale_gen was only ever able to defend a row an invalidation could FIND.
-- Registering before reading fixes the ORDER of the writes; it does not make
-- them VISIBLE. Three ways to close the window were weighed in
-- docs/decisions/0013-cold-compute-registration-race.md. This migration
-- implements the chosen one: a compute does not publish a snapshot whose
-- registration only this transaction can see.
--
-- Concretely, stale_at is cleared only when BOTH held before the aggregate ran:
--   * the snapshot row already existed, committed by an earlier transaction
--   * this compute created no new dependency row for it
-- Otherwise the payload is stored, the snapshot stays STALE, and a recompute is
-- enqueued -- reusing the path migration 37 already had for an approval landing
-- mid-compute, and already covered by tests. The next pass sees a committed,
-- findable registration, so its stale_gen test is meaningful and it publishes.
--
-- Consequences, stated plainly: a cold request answers with real figures
-- labelled `state: stale` rather than `fresh`, and a new filter set costs two
-- computes instead of one. Both are the price of never publishing a figure that
-- cannot be defended. The warm path -- every repeat read of a known filter set,
-- which is the common case -- is unchanged: the row and its dependencies are
-- already committed, no new dependency rows appear, and the stale_gen test
-- governs exactly as before.
--
-- Function body copied from migration 40 (the live definition) and changed only
-- as described. The caller guard, the suspended-tenant check, the dependency
-- registration and the own-company rows are untouched.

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
  v_existing boolean;
  v_new_deps integer;
  v_may_publish boolean := true;   -- may this compute clear stale_at?
  v_did_publish boolean;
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
  -- Ordering alone does NOT close that window, which is what migration 43
  -- corrects. These writes are invisible outside this transaction until it
  -- COMMITS, so an approval committing between the aggregate read and that
  -- commit still matches nothing and still bumps nothing. Registering first
  -- fixes the order; it does not fix the visibility. The gate at step 5 is
  -- what makes the window safe: a compute that registered anything itself
  -- does not publish, it stays stale and asks for another pass.
  --
  -- Born stale rather than born fresh: the read path serves only
  -- `stale_at is null` as fresh, and a stale snapshot with an empty payload
  -- is the COMPUTING state, not the stale state -- the two are told apart by
  -- whether the payload is empty, NOT by computed_at: that column is NOT NULL
  -- default now(), so the born-stale row below already carries a computation
  -- time and can never report "never computed". FR-026's three states are
  -- defined on stale_at together with the emptiness of payload.
  -- Was this snapshot ALREADY registered by a transaction that has COMMITTED?
  -- Only then can an invalidation running concurrently with the aggregate join
  -- to it and bump its stale_gen. Probed before the upsert, because after it
  -- the row exists either way and the distinction is gone.
  --
  -- Conservative in both directions: a concurrent cold compute that has not
  -- committed is not visible here, so this compute treats the registration as
  -- its own and stays stale. That costs an extra pass; it never publishes a
  -- figure it cannot defend.
  v_existing := exists (
    select 1 from public.analysis_snapshots s
     where s.tenant_id  = p_tenant_id
       and s.view_kind  = p_view_kind
       and s.filter_hash = v_hash);

  if not v_existing then
    v_may_publish := false;
  end if;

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

  -- A dependency row created HERE has the same visibility problem as a snapshot
  -- row created here: an invalidation cannot join through a row that has not
  -- committed. This is reachable on a WARM snapshot too, so the gate is on new
  -- dependency rows and not merely on a new snapshot -- see the own-company
  -- rows below, which appear the first time this tenant has an own company.
  get diagnostics v_new_deps = row_count;
  if v_new_deps > 0 then
    v_may_publish := false;
  end if;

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

    get diagnostics v_new_deps = row_count;
    if v_new_deps > 0 then
      v_may_publish := false;
    end if;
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

  -- 5. Publish -- but only if the registration this compute relies on was
  -- already visible to everyone else BEFORE the aggregate ran.
  --
  -- v_may_publish is false when step 3 created the snapshot row, or created any
  -- dependency row for it. In that case an approval committing between the
  -- aggregate read and this transaction's commit calls
  -- app.invalidate_analysis_snapshots, finds nothing to join to, and bumps no
  -- stale_gen: the counter cannot defend a row the invalidation cannot SEE.
  -- Clearing stale_at under that counter would publish a payload predating the
  -- approval, marked fresh, and FR-029's backstop sweeps only snapshots still
  -- marked stale -- so nothing would ever recover it (FR-025).
  --
  -- payload and record_counts are written in the same statement and never
  -- separately (contract section 3), so a figure and its own provenance cannot
  -- drift apart.
  if v_may_publish then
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
       and s.stale_gen = v_gen;        -- 0 rows => invalidated mid-compute
    v_did_publish := found;
  else
    v_did_publish := false;
  end if;

  if not v_did_publish then
    -- Either an approval landed while this compute was reading (stale_gen
    -- moved), or this compute registered the very rows an invalidation would
    -- have needed (v_may_publish false). Both resolve the same way: store the
    -- newer payload -- it IS newer than what was there -- leave the snapshot
    -- STALE, and ask for another pass. That pass reads a registration which is
    -- committed and findable, so its stale_gen test is meaningful and it
    -- publishes. This is why a cold request's first answer carries figures and
    -- `state: stale`: the figures are real, and the label is honest about what
    -- could not yet be defended.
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
  'Registers before it reads, and clears stale_at only when that registration '
  'was already committed and carries no new dependency row (migration 43): a '
  'registration only this transaction can see cannot be defended by stale_gen, '
  'so the snapshot stays stale and a recompute is enqueued instead.';
