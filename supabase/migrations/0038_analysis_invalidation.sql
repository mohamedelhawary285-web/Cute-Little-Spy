-- Migration 38 — spec 010 T063, T064, T064a, T065, T066: invalidation.
-- Contract §6 and §7; the counter protocol per data-model.md §7.

-- ---------------------------------------------------------------------------
-- T063/T064 — the per-dimension entry point.
-- ---------------------------------------------------------------------------
create or replace function app.invalidate_analysis_snapshots(
  p_tenant_id uuid,
  p_dimension app.analysis_dimension,
  p_company_id uuid
) returns integer
language plpgsql volatile security definer set search_path = '' as $fn$
declare
  v_row   record;
  v_count integer := 0;
begin
  -- Every consuming snapshot is matched, stale or not, and its stale_gen
  -- bumped. The predicate is NOT `and s.stale_at is null`: that loses any
  -- approval arriving while a recomputation is in flight, because the update
  -- matches zero rows for a snapshot already stale, so nothing is marked and
  -- nothing enqueued -- and the in-flight compute then clears stale_at on a
  -- payload it read BEFORE that approval. The snapshot reads fresh while
  -- missing an approved record, and FR-029's backstop sweeps only snapshots
  -- still marked stale, so nothing ever recovers it.
  --
  -- stale_at keeps its EARLIEST value via coalesce, because that is when the
  -- figure first went stale and what FR-026's stale state shows the reader.
  --
  -- newly_stale is read from the PRE-UPDATE row, inside `for update`, and not
  -- by comparing stale_at to now(): now() is the transaction timestamp, so a
  -- second invalidation in the same transaction would find stale_at = now()
  -- and look newly stale again -- one message per approved record, which is
  -- the 500-message storm this design exists to avoid.
  for v_row in
    with matched as (
      select s.id, s.view_kind, s.filter_hash, (s.stale_at is null) as newly_stale
        from public.analysis_snapshots s
       where s.tenant_id = p_tenant_id
         and exists (
           select 1 from public.analysis_snapshot_deps d
            where d.tenant_id = s.tenant_id
              and d.snapshot_id = s.id
              and d.dimension = p_dimension
              -- FR-025's "leave snapshots that did not consume it untouched"
              -- is this clause. d.company_id is null matches a TENANT-WIDE
              -- dependency, which is how one fx_rates change restates every
              -- base-currency figure.
              and (d.company_id = p_company_id or d.company_id is null)
         )
       for update
    ), bumped as (
      update public.analysis_snapshots s
         set stale_at  = coalesce(s.stale_at, pg_catalog.now()),
             stale_gen = s.stale_gen + 1
        from matched m
       where s.tenant_id = p_tenant_id and s.id = m.id
      returning s.id
    )
    select m.id, m.view_kind, m.filter_hash, m.newly_stale,
           (select count(*) from bumped) as bumped_count
      from matched m
  loop
    v_count := v_count + 1;
    if v_row.newly_stale then
      perform app.enqueue_analysis_recompute(
                p_tenant_id, v_row.view_kind, v_row.filter_hash);
    end if;
  end loop;

  return v_count;
end $fn$;

-- ---------------------------------------------------------------------------
-- T064a — the tenant-wide sweep.
-- ---------------------------------------------------------------------------
-- It CANNOT reuse the per-dimension function with a null company_id. That
-- matcher reads `(d.company_id = p_company_id or d.company_id is null)`; with
-- p_company_id null the first disjunct is `null = null`, which is never true,
-- so only dependency rows that are THEMSELVES tenant-wide would match. Every
-- snapshot whose dependencies are all company-specific -- the ordinary case
-- for a comparison of named competitors -- would stay fresh on the old
-- timezone or base currency.
create or replace function app.invalidate_analysis_snapshots_all(
  p_tenant_id uuid
) returns integer
language plpgsql volatile security definer set search_path = '' as $fn$
declare
  v_row   record;
  v_count integer := 0;
begin
  for v_row in
    with matched as (
      select s.id, s.view_kind, s.filter_hash, (s.stale_at is null) as newly_stale
        from public.analysis_snapshots s
       where s.tenant_id = p_tenant_id
       for update
    ), bumped as (
      update public.analysis_snapshots s
         set stale_at  = coalesce(s.stale_at, pg_catalog.now()),
             stale_gen = s.stale_gen + 1
        from matched m
       where s.tenant_id = p_tenant_id and s.id = m.id
      returning s.id
    )
    select m.id, m.view_kind, m.filter_hash, m.newly_stale,
           (select count(*) from bumped) as bumped_count
      from matched m
  loop
    v_count := v_count + 1;
    if v_row.newly_stale then
      perform app.enqueue_analysis_recompute(
                p_tenant_id, v_row.view_kind, v_row.filter_hash);
    end if;
  end loop;

  return v_count;
end $fn$;

-- ---------------------------------------------------------------------------
-- T065/T066 — the per-dimension triggers.
-- ---------------------------------------------------------------------------
-- Fires ONLY when a row crosses the approved boundary (contract §7). The
-- crossing test is what keeps a draft edit from invalidating anything: a
-- record that never fed a figure cannot have changed one.
create or replace function app.tg_analysis_invalidate() returns trigger
language plpgsql security definer set search_path = '' as $fn$
declare
  v_dimension app.analysis_dimension := tg_argv[0]::app.analysis_dimension;
  v_company   uuid;
  v_tenant    uuid;
  v_crossed   boolean := false;
  v_row       record;
  -- The row as jsonb, because this ONE function serves seven tables with
  -- different columns. A `case tg_table_name when 'products' then
  -- v_row.company_id ...` cannot work: plpgsql resolves every field reference
  -- in a CASE expression, including branches it will not take, so reading
  -- company_id for a `companies` row raises 42703 even though that branch is
  -- dead. Measured -- it failed every assertion in 201 and 420 on the first
  -- run. jsonb's `->>` returns NULL for an absent key instead of raising,
  -- which is exactly the polymorphism this needs.
  v_json      jsonb;
begin
  -- THE RI-CASCADE GUARD (T066). A tenant delete cascades into every dimension
  -- and would fire this trigger for each row, marking snapshots stale on the
  -- way out -- pointless work inside a cascade, and the snapshots are being
  -- deleted anyway. Both halves are required: depth > 1 says the statement was
  -- issued BY another trigger (the FK's own RI cascade) rather than by a
  -- caller, and the missing-tenant test confines the exemption to a tenant
  -- that is actually being destroyed, so an ordinary cascade WITHIN a live
  -- tenant still invalidates.
  --
  -- Same mechanism 0009 uses for the audit append-only exemption. Unlike
  -- app.tg_market_data_audit, the depth test IS sound here: that one is an
  -- AFTER trigger whose cascaded events are queued onto the outer statement
  -- and observe depth 1, while this one reads depth in the same statement.
  if tg_op = 'DELETE' then
    v_row := old;
  else
    v_row := new;
  end if;
  v_json   := pg_catalog.to_jsonb(v_row);
  v_tenant := (v_json ->> 'tenant_id')::uuid;

  if pg_catalog.pg_trigger_depth() > 1
     and not exists (select 1 from public.tenants t where t.id = v_tenant) then
    return null;
  end if;

  -- The crossing table of contract §7.
  --
  -- fx_rates FIRST, because it has no approved boundary to cross. It is
  -- review-exempt (spec 004 §4.12) and its rows are consumed the moment they
  -- are inserted -- v_prices_base_currency reads them regardless of
  -- review_state -- so ANY write to it moves every converted figure and must
  -- invalidate. Requiring `approved` here, as the other dimensions do, made a
  -- rate insert invalidate nothing at all: fx_rates rows are born at draft and
  -- stay there, so the crossing test was never satisfied and a retroactive
  -- rate change would have left every base-currency figure falsely fresh.
  -- Caught by 201 assertion 12.
  if tg_table_name = 'fx_rates' then
    v_crossed := true;
  elsif tg_op = 'INSERT' then
    v_crossed := new.review_state = 'approved';
  elsif tg_op = 'DELETE' then
    v_crossed := old.review_state = 'approved';
  else
    v_crossed :=
      -- into approved, or away from it (FR-019, incl. reopen_review)
      (old.review_state is distinct from new.review_state
       and (old.review_state = 'approved' or new.review_state = 'approved'))
      -- an approved row edited and still approved: the value changed, so the
      -- figure did (FR-020, allow_with_audit)
      or (old.review_state = 'approved' and new.review_state = 'approved'
          and pg_catalog.to_jsonb(old) - 'updated_at'
              is distinct from pg_catalog.to_jsonb(new) - 'updated_at');
    -- updated_at is excluded because app.tg_set_updated_at changes it on every
    -- update: without the exclusion any touch of an approved row would look
    -- like a value change and invalidate.
  end if;

  if not v_crossed then
    return null;
  end if;

  -- Resolve the company this row belongs to, which is the grain invalidation
  -- matches on. Each dimension reaches it by its own chain; a row with no
  -- company (a region-subject share, a location with no operator) invalidates
  -- tenant-wide, because nothing narrower can be said about it.
  if tg_table_name = 'companies' then
    v_company := (v_json ->> 'id')::uuid;
  elsif tg_table_name = 'fx_rates' then
    -- Tenant-wide by nature: a rate belongs to the tenant, not to a company,
    -- so a null company_id here is what matches every snapshot's tenant-wide
    -- dependency row.
    v_company := null;
  elsif tg_table_name = 'market_share' then
    v_company := coalesce(
      (v_json ->> 'subject_company_id')::uuid,
      (select p.company_id from public.products p
        where p.tenant_id = v_tenant
          and p.id = (v_json ->> 'subject_product_id')::uuid));
  elsif v_json ? 'company_id' then
    -- products, headcount, locations: the company is on the row itself.
    v_company := (v_json ->> 'company_id')::uuid;
  else
    -- features, prices and the rest of the product's children: through the
    -- product to its company.
    v_company := (select p.company_id from public.products p
                   where p.tenant_id = v_tenant
                     and p.id = (v_json ->> 'product_id')::uuid);
  end if;

  perform app.invalidate_analysis_snapshots(v_tenant, v_dimension, v_company);
  return null;
end $fn$;

-- Attach per dimension, mapping each table to the app.analysis_dimension value
-- it feeds. `features` feeds product_feature (which company holds which
-- feature) rather than `feature` (the tenant's dictionary), because the
-- figure that moves is the matrix cell.
do $do$
declare
  r record;
begin
  for r in
    select * from (values
      ('companies',    'company'),
      ('products',     'product'),
      ('features',     'product_feature'),
      ('prices',       'price'),
      ('market_share', 'market_share'),
      ('locations',    'location'),
      ('fx_rates',     'fx_rate')
    ) as t(tbl, dim)
  loop
    execute pg_catalog.format(
      'create trigger tg_%s_analysis_invalidate
         after insert or update or delete on public.%I
         for each row execute function app.tg_analysis_invalidate(%L)',
      r.tbl, r.tbl, r.dim);
  end loop;
end $do$;

-- The two tenants columns that move every figure while moving no filter_hash
-- (contract §7). Neither is part of the filter set, so every snapshot would
-- otherwise stay fresh while resting on the old setting.
create or replace function app.tg_analysis_invalidate_tenant_settings() returns trigger
language plpgsql security definer set search_path = '' as $fn$
begin
  if pg_catalog.pg_trigger_depth() > 1
     and not exists (select 1 from public.tenants t where t.id = new.id) then
    return null;
  end if;
  perform app.invalidate_analysis_snapshots_all(new.id);
  return null;
end $fn$;

create trigger tg_tenants_analysis_invalidate
  after update of timezone, base_currency on public.tenants
  for each row
  when (old.timezone is distinct from new.timezone
        or old.base_currency is distinct from new.base_currency)
  execute function app.tg_analysis_invalidate_tenant_settings();

-- ---------------------------------------------------------------------------
-- Grants (contract §5 rule 1a).
-- ---------------------------------------------------------------------------
-- BOTH invalidation entry points are trigger-only and get NO grant to any
-- client role: each takes a tenant id and stales that tenant's snapshots, so
-- an `authenticated` EXECUTE on either would be a cross-tenant invalidation
-- primitive -- any member could stale another tenant's figures and enqueue
-- work for it. Postgres does not check EXECUTE on a function invoked by a
-- trigger, so their real callers need no grant.
revoke all on function app.invalidate_analysis_snapshots(uuid, app.analysis_dimension, uuid) from public;
revoke all on function app.invalidate_analysis_snapshots_all(uuid) from public;
revoke all on function app.tg_analysis_invalidate() from public;
revoke all on function app.tg_analysis_invalidate_tenant_settings() from public;
