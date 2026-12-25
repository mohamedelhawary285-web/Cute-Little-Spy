-- pgTAP: market-share segments -- spec 015 T006, data-model.md §3-§4, §10,
-- contracts/sql-interface.md §2, contracts/http-api.md §4.
--
-- A segment IS a product category. This file asserts the rules that keep it
-- honest:
--
--   * a segment share is allowed only with a company subject;
--   * overall shares (no category) and segment shares are never mixed in one
--     figure -- the R1 comparison reports overall shares only;
--   * `product_category_id` narrows the products, features and prices in the
--     comparison;
--   * the dashboard names our largest segment, and falls back to the overall
--     share -- labelled -- when there is no segment share;
--   * a Viewer sees a category used only by an approved share, and not one
--     used only by an unapproved share.

begin;
select plan(25);

select tests.create_user('own@ms.example')  as owner  \gset
select tests.create_user('view@ms.example') as viewer \gset
select tests.create_tenant('ms-acme') as acme \gset
select tests.join(:'acme', :'owner',  'owner');
select tests.join(:'acme', :'viewer', 'viewer');

select tests.act_as_operator();
insert into public.companies (tenant_id, kind, name, method) values
  (:'acme', 'own',        'Our Co',   'manual'),
  (:'acme', 'competitor', 'Rival Co', 'manual');
select id as own_co   from public.companies where tenant_id = :'acme' and kind = 'own' \gset
select id as rival_co from public.companies where tenant_id = :'acme' and kind = 'competitor' \gset
update public.companies set review_state = 'approved' where tenant_id = :'acme';
insert into public.fx_rates (tenant_id, currency, rate_to_base, valid_from, method)
  values (:'acme', 'SAR', 1, '2026-01-01', 'manual');

insert into public.products (tenant_id, company_id, sku, name, category, method) values
  (:'acme', :'own_co', 'MS-A', 'Product A', 'Alpha', 'manual'),
  (:'acme', :'own_co', 'MS-B', 'Product B', 'Beta',  'manual');
select id as prod_a from public.products where sku = 'MS-A' \gset
select id as prod_b from public.products where sku = 'MS-B' \gset
update public.products set review_state = 'approved' where tenant_id = :'acme';

insert into public.prices (tenant_id, product_id, amount, currency, effective_from, method) values
  (:'acme', :'prod_a', 100, 'SAR', '2026-12-05', 'manual'),
  (:'acme', :'prod_b', 300, 'SAR', '2026-12-05', 'manual');
update public.prices set review_state = 'approved' where tenant_id = :'acme';

insert into public.features (tenant_id, product_id, name, method) values
  (:'acme', :'prod_a', 'Feature A', 'manual'),
  (:'acme', :'prod_b', 'Feature B', 'manual');
update public.features set review_state = 'approved' where tenant_id = :'acme';

select id as cat_a from public.product_categories where match_key = app.category_key('Alpha') \gset
select id as cat_b from public.product_categories where match_key = app.category_key('Beta')  \gset

-- Our own shares: an overall one and a segment one in the same period, so
-- "never mixed" is observable; plus an overall share in November for the
-- dashboard's fallback.
insert into public.market_share (tenant_id, value, period, subject_company_id, category_id, method) values
  (:'acme', 0.30, '2026-12', :'own_co',   null,    'manual'),
  (:'acme', 0.50, '2026-12', :'own_co',   :'cat_a', 'manual'),
  (:'acme', 0.20, '2026-12', :'rival_co', null,    'manual'),
  (:'acme', 0.40, '2026-11', :'own_co',   null,    'manual');
update public.market_share set review_state = 'approved' where tenant_id = :'acme';

-- Gamma exists only because a share named it in text: the resolve function is
-- the second writer of product_categories (the product trigger is the first).
select app.resolve_product_category(:'acme', ' Gamma ') as cat_g \gset
insert into public.market_share (tenant_id, value, period, subject_company_id, category_id, method)
  values (:'acme', 0.10, '2026-12', :'rival_co', :'cat_g', 'manual');

-- The filter sets: all categories, then Alpha only, then November.
select jsonb_build_object(
  'competitor_ids', jsonb_build_array(:'rival_co'),
  'granularity', 'month', 'period_start', '2026-12-01',
  'region_id', null, 'product_category_id', null, 'project_id', null)::text as f_all \gset
select jsonb_build_object(
  'competitor_ids', jsonb_build_array(:'rival_co'),
  'granularity', 'month', 'period_start', '2026-12-01',
  'region_id', null, 'product_category_id', :'cat_a', 'project_id', null)::text as f_a \gset
select jsonb_build_object(
  'competitor_ids', jsonb_build_array(:'rival_co'),
  'granularity', 'month', 'period_start', '2026-11-01',
  'region_id', null, 'product_category_id', null, 'project_id', null)::text as f_nov \gset

-- ---------------------------------------------------------------------------
-- 0. the unconvertible count follows the category filter (review finding)
-- ---------------------------------------------------------------------------
-- A price with NO rate at its date is unconvertible. It belongs to Beta, so it
-- is counted with no category chosen and not counted when Alpha is chosen.
insert into public.prices
  (tenant_id, product_id, amount, currency, effective_from, method, review_state)
  values (:'acme', :'prod_b', 50, 'USD', '2026-12-06', 'manual', 'approved');
select is(app.analysis_unconvertible_prices(:'acme', :'f_all'::jsonb), 1,
          'the unconvertible count names the price with no rate');
select is(app.analysis_unconvertible_prices(:'acme', :'f_a'::jsonb), 0,
          'and with a category chosen it counts only that category''s prices');

-- ---------------------------------------------------------------------------
-- 1. overall and segment shares never mix in the comparison
-- ---------------------------------------------------------------------------
select is(
  ((app.analysis_comparison(:'acme', :'f_all'::jsonb)
      -> 'market_share' -> :'own_co') ->> 'share_pct')::numeric,
  30.00::numeric,
  'the comparison reports the OVERALL share, never the segment one (30, not 50)');

-- ---------------------------------------------------------------------------
-- 2. a segment share needs a company subject
-- ---------------------------------------------------------------------------
select throws_ok(
  format($$insert into public.market_share
             (tenant_id, value, period, subject_product_id, category_id, method)
           values (%L, 0.1, '2026-12', %L, %L, 'manual')$$,
         :'acme', :'prod_a', :'cat_a'),
  '23514', null,
  'a segment share with a product subject is refused (market_share_category_subject_chk)');

-- ---------------------------------------------------------------------------
-- 3-5. the category filter narrows prices, features and products
-- ---------------------------------------------------------------------------
select is(
  ((app.analysis_comparison(:'acme', :'f_a'::jsonb)
      -> 'prices' -> :'own_co') ->> 'avg')::numeric,
  100.00::numeric,
  'the category filter narrows prices to that category''s products (100, not 200)');
select is(jsonb_array_length(app.analysis_comparison(:'acme', :'f_a'::jsonb) -> 'features'),
          1::integer,
          'and the feature matrix to that category''s products (one row, not two)');
select is(app.analysis_comparison(:'acme', :'f_a'::jsonb)
            #>> '{features,0,feature_id}',
          'Feature A',
          'the surviving feature row is the Alpha product''s');
select is((app.analysis_comparison(:'acme', :'f_a'::jsonb)
             -> 'record_counts' ->> 'prices')::bigint,
          1::bigint,
          'and the price record count follows the same narrowing');

-- ---------------------------------------------------------------------------
-- 6-8. the dashboard names the largest segment
-- ---------------------------------------------------------------------------
select is(app.analysis_executive(:'acme', :'f_all'::jsonb)
            #>> '{own_share_largest_segment,segment}',
          'Alpha',
          'the dashboard names our largest segment');
select is((app.analysis_executive(:'acme', :'f_all'::jsonb)
             #>> '{own_share_largest_segment,value}')::numeric,
          50.00::numeric,
          'with our share in that segment as the figure');
select is((app.analysis_executive(:'acme', :'f_all'::jsonb)
             #>> '{own_share_largest_segment,overall}')::boolean,
          false,
          'and marks it as a segment, not an overall share');

-- ---------------------------------------------------------------------------
-- 8b. the dashboard counts the segment shares it shows (FR-010)
-- ---------------------------------------------------------------------------
-- December holds three approved company shares: ours overall, ours in Alpha and
-- the rival's overall. The rival's Gamma share is still a draft.
select is((app.analysis_executive(:'acme', :'f_all'::jsonb)
             #>> '{record_counts,market_share}')::bigint,
          3::bigint,
          'the dashboard counts overall AND segment shares behind its figures');
select is((app.analysis_executive(:'acme', :'f_all'::jsonb)
             #>> '{approved_records_added,value}')::bigint,
          5::bigint,
          'and so does records added: two convertible prices and three shares');
select is((app.analysis_comparison(:'acme', :'f_all'::jsonb)
             #>> '{record_counts,market_share}')::bigint,
          2::bigint,
          'while the comparison still counts overall shares only');

-- ---------------------------------------------------------------------------
-- 8c. nothing of the parked views is left (T089, D68)
-- ---------------------------------------------------------------------------
-- Exact sets, not a list of banned names: any value added without a table or
-- an aggregate behind it fails here, whatever it is called.
select enum_has_labels('app', 'analysis_view_kind',
          array['comparison', 'executive_dashboard'],
          'the only saved views are the comparison and the dashboard');
select enum_has_labels('app', 'analysis_dimension',
          array['company', 'product', 'feature', 'product_feature',
                'price', 'market_share', 'location', 'fx_rate'],
          'and a saved view depends only on what those two read');
select is((select count(*) from pg_catalog.pg_type t
             join pg_catalog.pg_namespace n on n.oid = t.typnamespace
            where n.nspname = 'app' and t.typname like 'figure%'),
          0::bigint,
          'the type for how a revenue figure was obtained is gone');
select enum_has_labels('app', 'promotion_mechanic',
          array['discount', 'bundle', 'gift', 'other'],
          'the promotion types of US2 stay');
-- Every aggregate the dispatcher can name must exist. It runs the name through
-- EXECUTE, so a missing function would otherwise be found only by a user.
select is(
  (select count(*)
     from (select distinct m[1] as fn
             from pg_catalog.pg_proc p,
                  pg_catalog.regexp_matches(p.prosrc, 'app\.analysis_[a-z_]+', 'g') as m
            where p.oid = 'app.analysis_compute(uuid,app.analysis_view_kind,jsonb)'::regprocedure) x
    where not exists (
      select 1 from pg_catalog.pg_proc f
        join pg_catalog.pg_namespace n on n.oid = f.pronamespace
       where n.nspname || '.' || f.proname = x.fn)),
  0::bigint,
  'analysis_compute names no aggregate that does not exist');
-- Our own company's rows still come from the same dependency table.
select is(
  (select count(*) from app.analysis_dep_pairs('executive_dashboard',
     pg_catalog.jsonb_build_object('competitor_ids',
       pg_catalog.jsonb_build_array(:'own_co'))) where company_id = :'own_co'),
  6::bigint,
  'the dashboard keeps its six per-company dependencies');

-- ---------------------------------------------------------------------------
-- 9-11. the fallback: no segment share, the overall share labelled as such
-- ---------------------------------------------------------------------------
select is((app.analysis_executive(:'acme', :'f_nov'::jsonb)
             #>> '{own_share_largest_segment,value}')::numeric,
          40.00::numeric,
          'with no segment share the dashboard shows the overall share');
select is(app.analysis_executive(:'acme', :'f_nov'::jsonb)
            #>> '{own_share_largest_segment,segment}',
          null::text,
          'and names no segment');
select is((app.analysis_executive(:'acme', :'f_nov'::jsonb)
             #>> '{own_share_largest_segment,overall}')::boolean,
          true,
          'because it is labelled as the overall share');

-- ---------------------------------------------------------------------------
-- 12-13. the Viewer sees a category only when an approved share uses it
-- ---------------------------------------------------------------------------
select tests.authenticate_as('view@ms.example');
select is((select count(*) from public.product_categories where id = :'cat_g'),
          0::bigint,
          'a Viewer does not see a category used only by an unapproved share');

select tests.act_as_operator();
update public.market_share set review_state = 'approved' where category_id = :'cat_g';
select tests.authenticate_as('view@ms.example');
select is((select count(*) from public.product_categories where id = :'cat_g'),
          1::bigint,
          'and sees it once the share using it is approved');

select * from finish();
rollback;
