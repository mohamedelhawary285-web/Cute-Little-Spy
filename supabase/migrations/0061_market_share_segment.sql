-- Migration 61 -- spec 015 T012: market-share segments (data-model.md §3-§4,
-- §10; contracts/sql-interface.md §2-§3; research R1, R6, R7).
--
-- Four things, all in one file because they are one concern:
--
--   1. `market_share.category_id`: a share can name a segment (a product
--      category). Null means an overall share, so every existing row stays
--      valid without reclassification.
--   2. The Viewer rule on `product_categories` extended to approved shares.
--   3. `app.analysis_comparison` applies `product_category_id` to products,
--      features and prices, and uses OVERALL shares only -- a segment share is
--      never mixed into the overall figure.
--   4. `app.analysis_executive` names our largest segment, falling back to the
--      overall share labelled as such. `app.analysis_dep_pairs` and
--      `app.analysis_compute` gain the R2 views.
--
-- The two R1 aggregates change what they RETURN, so every saved `comparison`
-- and `executive_dashboard` snapshot is deleted in this same file, exactly as
-- 0048 did: a snapshot is a cache, and serving a payload computed by the old
-- definition as fresh would present an old figure as a new one. They are
-- recomputed on the next request.

-- ---------------------------------------------------------------------------
-- 1. market_share.category_id (data-model §4 MarketShare.category_id)
-- ---------------------------------------------------------------------------
alter table public.market_share
  add column category_id uuid null;

-- Composite FK (house rule 3). NO ACTION, like products.category_id: a category
-- is never deleted on its own, only with its tenant.
alter table public.market_share
  add constraint market_share_tenant_category_fkey
  foreign key (tenant_id, category_id)
  references public.product_categories (tenant_id, id);

-- A segment share must name a company: a product or region subject has no
-- segment, and a share of a segment is by definition a company's share of it.
alter table public.market_share
  add constraint market_share_category_subject_chk
  check (category_id is null or subject_company_id is not null);

create index market_share_tenant_category_idx
  on public.market_share (tenant_id, category_id) where category_id is not null;

comment on column public.market_share.category_id is
  'The product category (segment) this share is of, or null for an overall '
  'share. Allowed only with a company subject.';

-- The API resolves a `category` text through app.resolve_product_category and
-- stores the id, so the column joins the client write grants (never review_state).
grant insert (category_id), update (category_id) on public.market_share to authenticated;

-- The approved view must see the new column -- `select ms.*` expands at CREATE
-- time and does not track columns added later (0035 records the same trap).
create or replace view public.v_approved_market_share with (security_invoker = true) as
  select ms.* from public.market_share ms
   left join public.companies sc
     on sc.tenant_id = ms.tenant_id and sc.id = ms.subject_company_id
   left join public.products sp
     on sp.tenant_id = ms.tenant_id and sp.id = ms.subject_product_id
   left join public.companies spc
     on spc.tenant_id = sp.tenant_id and spc.id = sp.company_id
   where ms.review_state = 'approved'
     and (ms.subject_company_id is null or sc.archived_at is null)
     and (ms.subject_product_id is null or spc.archived_at is null);

-- ---------------------------------------------------------------------------
-- 2. The Viewer rule on product_categories, extended to approved shares
-- ---------------------------------------------------------------------------
-- data-model §3: "A Viewer sees a category only if an approved product or an
-- approved market share record uses it." 0059 carried the approved-product
-- half; the share half needs category_id, which is why it lands here. The
-- market_share subquery is itself under that table's Viewer policy and states
-- the approved test explicitly anyway -- neither layer assumes the other.
drop policy product_categories_select on public.product_categories;
create policy product_categories_select on public.product_categories
  for select to authenticated
  using (
    app.is_member(tenant_id)
    and (
      not app.has_role(tenant_id, array['viewer']::app.member_role[])
      or exists (
        select 1 from public.products p
         where p.tenant_id = product_categories.tenant_id
           and p.category_id = product_categories.id
           and p.review_state = 'approved'
      )
      or exists (
        select 1 from public.market_share ms
         where ms.tenant_id = product_categories.tenant_id
           and ms.category_id = product_categories.id
           and ms.review_state = 'approved'
      )
    )
  );

-- ---------------------------------------------------------------------------
-- 3. app.analysis_comparison -- the category filter, overall shares only
-- ---------------------------------------------------------------------------
-- Body copied from 0036 (the live definition) and changed only as stated:
--   * `v_category` applies to the products behind features and prices, and to
--     the company product join of the matrix;
--   * the share CTE reads `category_id is null` rows only.
-- Everything else -- the suspended-tenant check, the period bounds, the
-- comparison set, the archived-column rule, the payload shape -- is untouched.
create or replace function app.analysis_comparison(
  p_tenant_id uuid,
  p_filters   jsonb
) returns jsonb
language plpgsql stable security invoker set search_path = '' as $fn$
declare
  v_range   tstzrange;
  v_period  text;
  v_region  uuid := (p_filters ->> 'region_id')::uuid;
  v_category uuid := (p_filters ->> 'product_category_id')::uuid;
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
  -- hang off a product and so are per-company by construction. The category
  -- filter narrows the products, so a feature of a product outside it is not
  -- a row.
  feature_names as (
    select distinct f.name
      from public.v_approved_features f
      join public.v_approved_products p
        on p.tenant_id = f.tenant_id and p.id = f.product_id
     where f.tenant_id = p_tenant_id and p.company_id = any (v_set)
       and (v_category is null or p.category_id = v_category)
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
       and (v_category is null or p.category_id = v_category)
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
       and (v_category is null or p.category_id = v_category)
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
  -- OVERALL shares only: a segment share is a different question and mixing
  -- the two would make "our share" mean two things in one figure (FR-022,
  -- data-model §10).
  share as (
    select ms.subject_company_id as company_id, ms.value
      from public.v_approved_market_share ms
     where ms.tenant_id = p_tenant_id
       and ms.subject_company_id = any (v_set)
       and ms.period = v_period
       and ms.category_id is null
  ),
  -- Presence is a COUNT of approved locations attributed to the company, in
  -- the filtered region and its descendants (FR-009, US13 scenario 5). No
  -- geometry: the locations map is R2. A category filter does not narrow it --
  -- a branch is not a product.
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
-- 3b. app.analysis_unconvertible_prices -- the category filter reaches the count
-- ---------------------------------------------------------------------------
-- Body copied from 0036 (the live definition) and changed only in one place:
-- each side of the set difference is narrowed to the products of the chosen
-- category when `product_category_id` is set. With no category the predicates
-- are null and the result is exactly 0036's.
--
-- The narrowing is an `exists` over products, guarded by the null test, not an
-- inner join: a price's product may be invisible to a Viewer (its own RLS),
-- and a join would then DROP that price and change the no-category answer.
-- Signature, security, search_path and grants are unchanged.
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
       and ((p_filters ->> 'product_category_id') is null
            or exists (select 1 from public.products p
                        where p.tenant_id = ap.tenant_id
                          and p.id = ap.product_id
                          and p.category_id =
                              (p_filters ->> 'product_category_id')::uuid))
  ),
  converted as (
    select bc.id from public.v_prices_base_currency bc, bounds b
     where bc.tenant_id = p_tenant_id
       and (bc.effective_from::timestamp at time zone 'UTC') <@ b.r
       and ((p_filters ->> 'product_category_id') is null
            or exists (select 1 from public.products p
                        where p.tenant_id = bc.tenant_id
                          and p.id = bc.product_id
                          and p.category_id =
                              (p_filters ->> 'product_category_id')::uuid))
  )
  select count(*)::integer from (
    select id from approved except select id from converted
  ) missing;
$fn$;

revoke all on function app.analysis_unconvertible_prices(uuid, jsonb) from public;
grant execute on function app.analysis_unconvertible_prices(uuid, jsonb)
  to authenticated, service_role;

-- ---------------------------------------------------------------------------
-- 4. app.analysis_executive -- the largest segment, and its fallback
-- ---------------------------------------------------------------------------
-- Body copied from 0036 and changed only in item 6 (data-model §10):
--
--   largest segment  the segment with OUR highest approved share in the
--                    period; ties go to the name in alphabetical order.
--   fallback         the overall share, with `segment` null and `overall` true.
--
-- The segment is read from v_approved_market_share directly rather than from
-- the comparison's output, because the comparison deliberately reports overall
-- shares only (item 3 above) -- deriving a segment figure from it would be
-- mixing the two. The fallback value IS the comparison's overall figure, so a
-- KPI and the figure behind it cannot disagree (FR-017).
create or replace function app.analysis_executive(
  p_tenant_id uuid,
  p_filters   jsonb
) returns jsonb
language plpgsql stable security invoker set search_path = '' as $fn$
declare
  v_cmp    jsonb;
  v_own    uuid;
  v_period text;
  v_segment_shares bigint;
begin
  v_cmp := app.analysis_comparison(p_tenant_id, p_filters);
  select c.id into v_own
    from public.v_approved_companies c
   where c.tenant_id = p_tenant_id and c.kind = 'own';
  v_period := to_char((p_filters ->> 'period_start')::date,
                case (p_filters ->> 'granularity')
                  when 'year'    then 'YYYY'
                  when 'quarter' then 'YYYY"-Q"Q'
                  else 'YYYY-MM'
                end);

  -- The segment shares the dashboard shows are records too (FR-010): every
  -- approved segment share (category_id not null) of a company in the
  -- comparison set, for the same period. The comparison reports overall shares
  -- only, so this is read from the approved view directly -- the same source
  -- item 6 reads the largest segment from. An archived company is not in the
  -- comparison set, so its shares are not counted.
  select count(*) into v_segment_shares
    from public.v_approved_market_share ms
   where ms.tenant_id = p_tenant_id
     and ms.period = v_period
     and ms.category_id is not null
     and ms.subject_company_id in (
           select (c.value ->> 'company_id')::uuid
             from pg_catalog.jsonb_array_elements(v_cmp -> 'companies') c
            where not (c.value ->> 'archived')::boolean);

  -- The nine of FR-016 / contracts/http-api.md 5, under the contract's own
  -- names (C17), with item 6 per data-model §10.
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
               + coalesce((v_cmp -> 'record_counts' ->> 'presence')::bigint, 0)
               + v_segment_shares,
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
    -- 6. Our share in the largest segment, or the overall share labelled.
    'own_share_largest_segment', (
      with largest as (
        select pc.name as segment, ms.value
          from public.v_approved_market_share ms
          join public.product_categories pc
            on pc.tenant_id = ms.tenant_id and pc.id = ms.category_id
         where ms.tenant_id = p_tenant_id
           and ms.subject_company_id = v_own
           and ms.period = v_period
           and ms.category_id is not null
         order by ms.value desc, pc.name
         limit 1
      )
      select coalesce(
        (select pg_catalog.jsonb_build_object(
                  'value', round(l.value * 100, 2), 'segment', l.segment,
                  'overall', false, 'link', '/app/comparison')
           from largest l),
        pg_catalog.jsonb_build_object(
          'value', v_cmp -> 'market_share' -> v_own::text -> 'share_pct',
          'segment', null, 'overall', true, 'link', '/app/comparison'))),
    -- 7. Our approved locations against the tracked competitors' TOTAL: a pair,
    -- not one number, so neither half is inferred from the other.
    'own_vs_competitor_locations', pg_catalog.jsonb_build_object(
        'own', (v_cmp -> 'presence' -> v_own::text -> 'locations'),
        'competitors', (select coalesce(sum((p.value ->> 'locations')::bigint), 0)
                          from pg_catalog.jsonb_each(v_cmp -> 'presence') p
                         where v_own is null or p.key <> v_own::text),
        'link', '/app/comparison'),
    -- 8. A way through to the review queue. `count` is null BY CONTRACT.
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
    -- Envelope fields, not KPIs (contract 3).
    'unconvertible_prices', app.analysis_unconvertible_prices(p_tenant_id, p_filters),
    -- The comparison's counts, with the segment shares added to market_share:
    -- the dashboard's share figures include the segments it names, so their
    -- provenance must too.
    'record_counts', pg_catalog.jsonb_set(
        v_cmp -> 'record_counts', '{market_share}',
        pg_catalog.to_jsonb(
          coalesce((v_cmp -> 'record_counts' ->> 'market_share')::bigint, 0)
          + v_segment_shares)));
end $fn$;

-- ---------------------------------------------------------------------------
-- 5. app.analysis_dep_pairs -- dependencies per view (contract §3)
-- ---------------------------------------------------------------------------
-- Derived from the filter set alone and never from the data, exactly as
-- before; only the per-view dimension lists are new. Our own company is still
-- added by app.analysis_compute, which has the tenant id this signature does
-- not carry.
create or replace function app.analysis_dep_pairs(
  p_view_kind app.analysis_view_kind,
  p_filters   jsonb,
  out dimension  app.analysis_dimension,
  out company_id uuid
) returns setof record
language sql immutable security invoker set search_path = '' as $fn$
  with per_company as (
    select unnest((case p_view_kind
      when 'comparison'         then array['company','product','product_feature',
                                           'price','market_share','location']
      when 'executive_dashboard' then array['company','product','product_feature',
                                           'price','market_share','location']
      when 'price_positioning'  then array['company','product','price']
      when 'market_share'       then array['company','market_share']
      when 'trends'             then array['company','product','price','market_share',
                                           'headcount','review','revenue']
      when 'branch_map'         then array['company','location']
      when 'positioning_map'    then array['company','product','product_feature',
                                           'price','market_share','headcount',
                                           'review','revenue','location']
      else array[]::text[]     -- gaps: every dependency is tenant-wide
    end)::app.analysis_dimension[]) as dimension
  ),
  tenant_wide as (
    select unnest((case p_view_kind
      when 'price_positioning' then array['fx_rate']
      when 'trends'            then array['fx_rate']
      when 'positioning_map'   then array['fx_rate']
      -- market_share reads shares and companies, branch_map locations and
      -- companies: both per-company only, no tenant-wide dimension (contract
      -- §3). An explicit empty list, not the else branch.
      when 'market_share'      then array[]::text[]
      when 'branch_map'        then array[]::text[]
      when 'gaps'              then array['company','product','product_feature',
                                           'price','location','fx_rate']
      else array['feature','fx_rate']   -- comparison, executive_dashboard
    end)::app.analysis_dimension[]) as dimension
  )
  select d.dimension, c.company_id
    from per_company d
    cross join (select distinct (e.v::uuid) as company_id
                  from pg_catalog.jsonb_array_elements_text(
                         coalesce(p_filters -> 'competitor_ids', '[]'::jsonb)) as e(v)) c
  union all
  select d.dimension, null::uuid from tenant_wide d;
$fn$;

-- ---------------------------------------------------------------------------
-- 6. app.analysis_compute -- dispatch the six new views
-- ---------------------------------------------------------------------------
-- Body copied from 0043 (the live definition) and changed only in two places:
--
--   * the dispatch gains the six R2 views. Their aggregates land in later
--     migrations (0065-0068); plpgsql resolves a called function at RUN time,
--     so creating the branches now keeps one function instead of one per
--     story. No route reaches these views yet.
--   * OUR OWN COMPANY's dependency rows now come from analysis_dep_pairs
--     itself -- called with a filter set naming our company -- rather than a
--     second hard-coded dimension list that had to be kept in step with it
--     (contract §2: "adds our own company's rows from the same table, not from
--     a second hard-coded list").
--
-- The caller guard, the suspended-tenant check, the register-before-read order,
-- the cold-registration gate and the stale_gen test are untouched.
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
  v_fn       text;
begin
  -- 1. THE CALLER GUARD, keyed on the ROLE (migration 40).
  if not app.is_trusted_execution() then
    if not app.has_role(p_tenant_id,
           array['owner','admin','analyst','viewer']::app.member_role[]) then
      raise exception 'analysis_compute: no analysis access in tenant %', p_tenant_id
        using errcode = '42501';
    end if;
  end if;

  -- 2. FR-021: a suspended tenant's figures are neither computed nor served.
  if not exists (select 1 from public.tenants t
                  where t.id = p_tenant_id and t.status = 'active') then
    raise exception 'analysis_compute: tenant % is not active', p_tenant_id
      using errcode = 'P0021';
  end if;

  v_hash := app.analysis_filter_hash(p_filters);

  -- 3. REGISTER BEFORE READ (T017c, contract §5 rule 6; migration 43 for the
  -- visibility half).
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

  insert into public.analysis_snapshot_deps (tenant_id, snapshot_id, dimension, company_id)
  select p_tenant_id, v_snap, d.dimension, d.company_id
    from app.analysis_dep_pairs(p_view_kind, p_filters) d
      on conflict do nothing;

  get diagnostics v_new_deps = row_count;
  if v_new_deps > 0 then
    v_may_publish := false;
  end if;

  -- OUR OWN COMPANY's dependency rows, from the same dep_pairs table: call it
  -- with a filter set naming our company and keep exactly its per-company
  -- pairs. Read from the BASE table (not v_approved_companies) because an own
  -- company not yet approved must still invalidate the snapshot when it
  -- becomes approved. For the gaps view every pair is tenant-wide, so this
  -- adds nothing -- correctly, since gaps covers all competitors regardless.
  select c.id into v_own
    from public.companies c
   where c.tenant_id = p_tenant_id and c.kind = 'own';

  if v_own is not null then
    insert into public.analysis_snapshot_deps (tenant_id, snapshot_id, dimension, company_id)
    select p_tenant_id, v_snap, d.dimension, v_own
      from app.analysis_dep_pairs(
             p_view_kind,
             pg_catalog.jsonb_set(p_filters, '{competitor_ids}',
                                  pg_catalog.jsonb_build_array(v_own), true)) d
     where d.company_id = v_own
        on conflict do nothing;

    get diagnostics v_new_deps = row_count;
    if v_new_deps > 0 then
      v_may_publish := false;
    end if;
  end if;

  -- 4. Only now read the aggregate.
  --
  -- The function name is mapped in a CASE over the enum and then EXECUTEd,
  -- rather than called directly in a CASE expression. PL/pgSQL plans the whole
  -- expression on first execution, so a direct call would resolve EVERY
  -- branch's function -- including the R2 aggregates that later migrations
  -- (0065-0068) add -- and this migration would fail on a function that does
  -- not exist yet. The name is a constant from a closed CASE over an enum, so
  -- the format is not an injection point; a value with no branch raises here.
  v_fn := case p_view_kind
            when 'comparison'          then 'app.analysis_comparison'
            when 'executive_dashboard' then 'app.analysis_executive'
            when 'price_positioning'   then 'app.analysis_price_positioning'
            when 'market_share'        then 'app.analysis_market_share'
            when 'trends'              then 'app.analysis_trends'
            when 'branch_map'          then 'app.analysis_branch_map'
            when 'positioning_map'     then 'app.analysis_positioning_map'
            when 'gaps'                then 'app.analysis_gaps'
          end;
  if v_fn is null then
    raise exception 'analysis_compute: no aggregate for view %', p_view_kind;
  end if;
  execute pg_catalog.format('select %s($1, $2)', v_fn)
     into v_payload
    using p_tenant_id, p_filters;
  v_ms := greatest(0, (pg_catalog.date_part(
            'epoch', pg_catalog.clock_timestamp() - v_started) * 1000)::integer);

  -- 5. Publish only if the registration this compute relies on was already
  -- visible to everyone else before the aggregate ran (migration 43).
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

-- ---------------------------------------------------------------------------
-- 7. Delete the saved R1 snapshots whose payload shape changed
-- ---------------------------------------------------------------------------
-- Same reasoning as 0048, and the same idempotence: a snapshot is a cache. The
-- dependency rows cascade with each snapshot; the next request recomputes
-- them.
delete from public.analysis_snapshots
 where view_kind in ('comparison', 'executive_dashboard');
