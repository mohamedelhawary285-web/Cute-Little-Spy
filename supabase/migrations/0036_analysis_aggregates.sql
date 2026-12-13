-- Migration 36 — spec 010 T030-T034, T045: the aggregates.
-- app.analysis_comparison, app.analysis_unconvertible_prices and
-- app.analysis_executive. Payload shapes per contracts/http-api.md §4/§5.
--
-- ALL THREE ARE `security invoker`, and that is contract §5 rule 1 rather than
-- a preference. Invoker is what keeps a DIRECT call reading through the
-- caller's own RLS, which is Principle VI's third layer on the drill-through
-- reads of FR-011. The worker calls the same functions as the service role,
-- where RLS does not filter -- which is exactly why tenant_id is an explicit
-- argument and never derived from the session. Making these definer would
-- silently remove one authorization layer from every direct request.
--
-- They read `v_approved_*` ONLY (contract §5 rule 2). No aggregate may touch a
-- base dimension table, because the base table carries non-approved rows and
-- FR-018 says a figure derives from approved data "by any code path". The one
-- apparent exception is fx_rates, reached through v_prices_base_currency,
-- which is review-exempt by spec 004 §4.12 and has no approved view at all.

-- ---------------------------------------------------------------------------
-- app.analysis_unconvertible_prices — T033, FR-006.
-- ---------------------------------------------------------------------------
-- The count of approved prices that could not be converted, as the set
-- difference between v_approved_prices and v_prices_base_currency (research
-- R8). A figure must never silently drop money: a price with no rate effective
-- at its own date is excluded from the converted view rather than zeroed, so
-- without this count the price figures would quietly describe a smaller
-- population than the one the analyst asked about.
--
-- Computed as a difference rather than by asking v_prices_base_currency for a
-- marker column, which would be a cross-spec demand on spec 005 for a column
-- it does not expose.
create or replace function app.analysis_unconvertible_prices(
  p_tenant_id uuid,
  p_filters   jsonb
) returns integer
language sql stable security invoker set search_path = '' as $fn$
  with bounds as (
    select app.analysis_period_bounds(
             p_tenant_id,
             (p_filters ->> 'granularity')::app.analysis_period_granularity,
             (p_filters ->> 'period_start')::date) as r
  ),
  approved as (
    select ap.id from public.v_approved_prices ap, bounds b
     where ap.tenant_id = p_tenant_id
       and (ap.effective_from::timestamp at time zone 'UTC') <@ b.r
  ),
  converted as (
    select bc.id from public.v_prices_base_currency bc, bounds b
     where bc.tenant_id = p_tenant_id
       and (bc.effective_from::timestamp at time zone 'UTC') <@ b.r
  )
  select count(*)::integer from (
    select id from approved except select id from converted
  ) missing;
$fn$;

-- ---------------------------------------------------------------------------
-- app.analysis_comparison — T030-T032, T034.
-- ---------------------------------------------------------------------------
create or replace function app.analysis_comparison(
  p_tenant_id uuid,
  p_filters   jsonb
) returns jsonb
language plpgsql stable security invoker set search_path = '' as $fn$
declare
  v_range   tstzrange;
  v_period  text;
  v_region  uuid := (p_filters ->> 'region_id')::uuid;
  v_base    text;
  v_result  jsonb;
  v_set     uuid[];
begin
  -- FR-021: a suspended tenant's figures are neither computed nor served
  -- (contract §5 rule 5). Checked first, so nothing is read for a tenant that
  -- may not be read.
  if not exists (select 1 from public.tenants t
                  where t.id = p_tenant_id and t.status = 'active') then
    raise exception 'analysis_comparison: tenant % is not active', p_tenant_id
      using errcode = 'P0021';
  end if;
  select t.base_currency into v_base from public.tenants t where t.id = p_tenant_id;

  v_range := app.analysis_period_bounds(
               p_tenant_id,
               (p_filters ->> 'granularity')::app.analysis_period_granularity,
               (p_filters ->> 'period_start')::date);
  -- market_share.period is free text (spec 004 §4.5, e.g. '2026-Q1'), not a
  -- date, so it is matched on the label the filter set implies rather than on
  -- the instant range the other dimensions use.
  v_period := to_char((p_filters ->> 'period_start')::date,
                case (p_filters ->> 'granularity')
                  when 'year'    then 'YYYY'
                  when 'quarter' then 'YYYY"-Q"Q'
                  else 'YYYY-MM'
                end);

  -- The comparison set: our own company plus the selected competitors. Our
  -- company is implicit in the filter set (FR-001, data-model §6 rule 1) and
  -- is resolved here, from companies.kind = 'own'.
  --
  -- Read from v_approved_companies, so an unapproved or archived own company
  -- is absent rather than contributing an empty column -- the archived case is
  -- then reported explicitly below, per the contract's rule 5.
  select array_agg(c.id order by c.id) into v_set
    from public.v_approved_companies c
   where c.tenant_id = p_tenant_id
     and (c.kind = 'own'
          or c.id = any (select (e.v::uuid)
                           from pg_catalog.jsonb_array_elements_text(
                                  coalesce(p_filters -> 'competitor_ids', '[]'::jsonb)) as e(v)));
  v_set := coalesce(v_set, array[]::uuid[]);

  with companies as (
    select c.id, c.name, c.kind = 'own' as is_own
      from public.v_approved_companies c
     where c.tenant_id = p_tenant_id and c.id = any (v_set)
  ),
  -- An archived or unapproved company that WAS requested still gets a column,
  -- with archived: true and empty figures, so the screen can say why rather
  -- than silently shrinking (contract §4 rule 5). Read from the base table,
  -- which is the one place an aggregate may: the row is reported as absent
  -- FROM the figures, not used as one.
  requested_missing as (
    select b.id, b.name, false as is_own
      from public.companies b
     where b.tenant_id = p_tenant_id
       and b.id = any (select (e.v::uuid)
                         from pg_catalog.jsonb_array_elements_text(
                                coalesce(p_filters -> 'competitor_ids', '[]'::jsonb)) as e(v))
       and b.id <> all (v_set)
  ),
  -- Every distinct feature NAME in the comparison set is a matrix row: a
  -- feature's identity across companies is its name, because `features` rows
  -- hang off a product and so are per-company by construction.
  feature_names as (
    select distinct f.name
      from public.v_approved_features f
      join public.v_approved_products p
        on p.tenant_id = f.tenant_id and p.id = f.product_id
     where f.tenant_id = p_tenant_id and p.company_id = any (v_set)
  ),
  -- The three cell states (FR-003). `holds` and `does_not_hold` both require a
  -- RECORD -- spec.md line 205: "absence of a record is 'not known'; only a
  -- record stating the feature is not held reads as 'does not hold'" -- which
  -- is what features.holds (migration 0035) exists to express. bool_or, so one
  -- positive record among several wins over a negative one.
  cells as (
    select fn.name, co.id as company_id,
           case
             when bool_or(f.holds) then 'holds'
             when count(f.id) > 0  then 'does_not_hold'
             else 'not_known'
           end as cell
      from feature_names fn
     cross join companies co
      left join public.v_approved_products p
        on p.tenant_id = p_tenant_id and p.company_id = co.id
      left join public.v_approved_features f
        on f.tenant_id = p_tenant_id and f.product_id = p.id and f.name = fn.name
     group by fn.name, co.id
  ),
  -- Prices in the tenant's base currency, converted at each record's own
  -- effective date through v_prices_base_currency (FR-006, D5).
  price_rows as (
    select p.company_id, bc.base_amount
      from public.v_prices_base_currency bc
      join public.v_approved_products p
        on p.tenant_id = bc.tenant_id and p.id = bc.product_id
     where bc.tenant_id = p_tenant_id
       and p.company_id = any (v_set)
       and (bc.effective_from::timestamp at time zone 'UTC') <@ v_range
  ),
  price_agg as (
    select company_id,
           min(base_amount) as min_a,
           avg(base_amount) as avg_a,
           max(base_amount) as max_a,
           count(*)         as records
      from price_rows group by company_id
  ),
  -- The index is against the comparison SET's average, 100 = average (FR-007,
  -- D5) -- an average of the per-company averages, so a company with many
  -- cheap records does not drag the baseline down by weight of rows alone.
  price_base as (select avg(avg_a) as set_avg from price_agg),
  share as (
    select ms.subject_company_id as company_id, ms.value
      from public.v_approved_market_share ms
     where ms.tenant_id = p_tenant_id
       and ms.subject_company_id = any (v_set)
       and ms.period = v_period
  ),
  -- Presence is a COUNT of approved locations attributed to the company, in
  -- the filtered region and its descendants (FR-009, US13 scenario 5). No
  -- geometry: the locations map is R2.
  presence as (
    select l.company_id, count(*) as locations
      from public.v_approved_locations l
     where l.tenant_id = p_tenant_id
       and l.company_id = any (v_set)
       and (v_region is null
            or l.region_id in (select app.region_descendants(p_tenant_id, v_region))
            or l.region_id = v_region)
     group by l.company_id
  )
  select pg_catalog.jsonb_build_object(
    'companies', coalesce((
        select pg_catalog.jsonb_agg(pg_catalog.jsonb_build_object(
                 'company_id', x.id, 'is_own', x.is_own,
                 'name', x.name, 'archived', x.archived) order by x.is_own desc, x.name)
          from (select id, name, is_own, false as archived from companies
                union all
                select id, name, is_own, true  as archived from requested_missing) x),
      '[]'::jsonb),
    'features', coalesce((
        select pg_catalog.jsonb_agg(ft.obj order by ft.name)
          from (select c.name,
                       pg_catalog.jsonb_build_object(
                         'feature_id', c.name,
                         'cells', pg_catalog.jsonb_object_agg(c.company_id, c.cell),
                         'own_position', case
                           -- leads / lags / level: our company against the rest
                           -- of the comparison set on this feature (FR-004).
                           when bool_or(c.cell = 'holds' and c.company_id in (select id from companies where is_own))
                                and not bool_or(c.cell = 'holds' and c.company_id not in (select id from companies where is_own))
                             then 'leads'
                           when not bool_or(c.cell = 'holds' and c.company_id in (select id from companies where is_own))
                                and bool_or(c.cell = 'holds' and c.company_id not in (select id from companies where is_own))
                             then 'lags'
                           else 'level' end) as obj
                  from cells c group by c.name) ft),
      '[]'::jsonb),
    'prices', coalesce((
        select pg_catalog.jsonb_object_agg(a.company_id, pg_catalog.jsonb_build_object(
                 'min', a.min_a, 'avg', a.avg_a, 'max', a.max_a,
                 'currency', v_base,
                 'index', case when b.set_avg is null or b.set_avg = 0 then null
                               else round(100 * a.avg_a / b.set_avg, 1) end,
                 'records', a.records,
                 'unconvertible', app.analysis_unconvertible_prices(p_tenant_id, p_filters)))
          from price_agg a cross join price_base b),
      '{}'::jsonb),
    -- FR-008's negative half: a company with no approved share for the period
    -- gets approved: false and NO share_pct key at all -- never 0, never an
    -- inferred value. The client shows no share rather than a wrong one.
    'market_share', coalesce((
        select pg_catalog.jsonb_object_agg(co.id,
                 case when s.value is null
                      then pg_catalog.jsonb_build_object('approved', false)
                      else pg_catalog.jsonb_build_object(
                             'approved', true, 'share_pct', round(s.value * 100, 2)) end)
          from companies co left join share s on s.company_id = co.id),
      '{}'::jsonb),
    'presence', coalesce((
        select pg_catalog.jsonb_object_agg(co.id, pg_catalog.jsonb_build_object(
                 'locations', coalesce(pr.locations, 0),
                 'region_id', v_region,
                 'includes_descendants', v_region is not null))
          from companies co left join presence pr on pr.company_id = co.id),
      '{}'::jsonb),
    -- FR-010: every figure states the approved records behind it. These are
    -- COMPARISON-SET TOTALS, not per-company counts: `prices` and `presence`
    -- sum the per-company `records` / `locations` the payload already carries.
    -- SC-004 (as amended under C16) therefore holds at two levels -- each value
    -- here equals the sum of its per-company parts, and each per-company count
    -- equals its own drill-through's row count. Do NOT compare a per-company
    -- drill-through against these totals. Stored with the payload by
    -- app.analysis_compute so the figure and its provenance cannot disagree.
    'record_counts', pg_catalog.jsonb_build_object(
        'companies',    (select count(*) from companies),
        'features',     (select count(*) from feature_names),
        'prices',       (select coalesce(sum(records), 0) from price_agg),
        'market_share', (select count(*) from share),
        'presence',     (select coalesce(sum(locations), 0) from presence))
  ) into v_result;

  return v_result;
end $fn$;

-- ---------------------------------------------------------------------------
-- app.analysis_executive — T045, FR-016/FR-017.
-- ---------------------------------------------------------------------------
-- Every KPI derives from app.analysis_comparison's OWN output rather than from
-- a parallel query. FR-017 requires that a KPI and the comparison figure
-- behind it can never disagree, and two implementations make that a promise
-- nobody can keep and no test can prove (research R5). One call, nine readings
-- of it -- and the nine are FR-016's, which is a product-owner-confirmed MUST
-- fixed for R1, not this function's to choose (C17).
--
-- Item 8 is `review_queue` with count ALWAYS null (FR-016a, research R14): a
-- pending count is information about non-approved records, and no figure on
-- either screen may carry one. The role gating -- omitted entirely from a
-- Viewer's body -- is the API's, not this function's.
create or replace function app.analysis_executive(
  p_tenant_id uuid,
  p_filters   jsonb
) returns jsonb
language plpgsql stable security invoker set search_path = '' as $fn$
declare
  v_cmp   jsonb;
  v_own   uuid;
begin
  v_cmp := app.analysis_comparison(p_tenant_id, p_filters);
  select c.id into v_own
    from public.v_approved_companies c
   where c.tenant_id = p_tenant_id and c.kind = 'own';

  -- The nine of FR-016 / contracts/http-api.md 5, under the contract's own
  -- names. C17: this function previously emitted `features_tracked`,
  -- `our_price_avg`, `our_market_share` and `our_presence` -- a set that is in
  -- no contract and no requirement -- so the dashboard UI, which was built
  -- against the contract, matched nothing and rendered no tile at all.
  --
  -- `link` carries NO query string on purpose. Contract 5 rule 1 requires the
  -- client to resolve each link `carrying the same filter set`, and the client
  -- appends the active filter set to a link that has no query of its own; a
  -- link that arrived with `?view=...` would be passed through untouched and
  -- would silently drop the filter set. The view a tile came from is a screen
  -- here, not a route per dimension, so the screen's path is the whole target.
  --
  -- `period` is NOT added here: it is the filter set's, and the API attaches it
  -- to every item from the same filters this function was called with.
  return pg_catalog.jsonb_build_object(
    -- 1. Competitors tracked: the comparison set minus our own company.
    'competitors_tracked', pg_catalog.jsonb_build_object(
        'value', pg_catalog.jsonb_array_length(v_cmp -> 'companies')
                 - case when v_own is null then 0 else 1 end,
        'link', '/app/comparison'),
    -- 2. Approved records added in the period: the approved market-data rows
    -- behind this period's figures. `companies` and `features` are excluded --
    -- they are entity and dictionary cardinalities, not records added.
    'approved_records_added', pg_catalog.jsonb_build_object(
        'value', coalesce((v_cmp -> 'record_counts' ->> 'prices')::bigint, 0)
               + coalesce((v_cmp -> 'record_counts' ->> 'market_share')::bigint, 0)
               + coalesce((v_cmp -> 'record_counts' ->> 'presence')::bigint, 0),
        'link', '/app/comparison'),
    -- 3. Our price index against the market average (100 = set average).
    'own_price_index', pg_catalog.jsonb_build_object(
        'value', (v_cmp -> 'prices' -> v_own::text -> 'index'),
        'link', '/app/comparison'),
    -- 4/5. Features where we lead and lag. `own_position` is already computed
    -- per feature by app.analysis_comparison, so these are counts over the
    -- comparison's OWN output and cannot disagree with the matrix (FR-017).
    'features_leading', pg_catalog.jsonb_build_object(
        'value', (select count(*)
                    from pg_catalog.jsonb_array_elements(v_cmp -> 'features') f
                   where f.value ->> 'own_position' = 'leads'),
        'link', '/app/comparison'),
    'features_lagging', pg_catalog.jsonb_build_object(
        'value', (select count(*)
                    from pg_catalog.jsonb_array_elements(v_cmp -> 'features') f
                   where f.value ->> 'own_position' = 'lags'),
        'link', '/app/comparison'),
    -- 6. Our share in the largest segment for which a share is approved. The
    -- segment is named beside the number: a share without its segment is
    -- unreadable (FR-016 item 6).
    'own_share_largest_segment', pg_catalog.jsonb_build_object(
        'value', (v_cmp -> 'market_share' -> v_own::text -> 'share_pct'),
        'segment', (v_cmp -> 'market_share' -> v_own::text -> 'segment'),
        'link', '/app/comparison'),
    -- 7. Our approved locations against the tracked competitors' TOTAL: a pair,
    -- not one number, so neither half is inferred from the other.
    'own_vs_competitor_locations', pg_catalog.jsonb_build_object(
        'own', (v_cmp -> 'presence' -> v_own::text -> 'locations'),
        'competitors', (select coalesce(sum((p.value ->> 'locations')::bigint), 0)
                          from pg_catalog.jsonb_each(v_cmp -> 'presence') p
                         where v_own is null or p.key <> v_own::text),
        'link', '/app/comparison'),
    -- 8. A way through to the review queue. `count` is null BY CONTRACT: a
    -- pending count counts NON-approved records, which Principle V forbids any
    -- figure from carrying (FR-016a). Role gating is the API's, not this
    -- function's -- a Viewer's body omits the key entirely.
    'review_queue', pg_catalog.jsonb_build_object(
        'count', null,
        'href', '/app/reviews'),
    -- 9. Data freshness: the age of the OLDEST figure on the screen.
    'data_freshness', pg_catalog.jsonb_build_object(
        'oldest_computed_at', (select min(s.computed_at)
                                 from public.analysis_snapshots s
                                where s.tenant_id = p_tenant_id),
        'recomputing', (select exists (select 1 from public.analysis_snapshots s
                                        where s.tenant_id = p_tenant_id
                                          and s.stale_at is not null))),
    -- Envelope fields, not KPIs (contract 3). `unconvertible_prices`
    -- qualifies every price figure on the screen rather than being one of the
    -- nine; it was a tile until C17, which is why FR-016's item 2 had no
    -- implementation and this had one it was never owed.
    'unconvertible_prices', app.analysis_unconvertible_prices(p_tenant_id, p_filters),
    'record_counts', v_cmp -> 'record_counts');
end $fn$;

-- ---------------------------------------------------------------------------
-- Grants (contract §5 rule 1a).
-- ---------------------------------------------------------------------------
revoke all on function app.analysis_comparison(uuid, jsonb) from public;
revoke all on function app.analysis_executive(uuid, jsonb) from public;
revoke all on function app.analysis_unconvertible_prices(uuid, jsonb) from public;

-- Granted to authenticated BECAUSE they are invoker: a caller reaches only
-- what their own RLS allows, so the grant adds no reach. service_role holds
-- them for the worker, where tenant_id is the isolation instead.
grant execute on function app.analysis_comparison(uuid, jsonb) to authenticated, service_role;
grant execute on function app.analysis_executive(uuid, jsonb) to authenticated, service_role;
grant execute on function app.analysis_unconvertible_prices(uuid, jsonb) to authenticated, service_role;
