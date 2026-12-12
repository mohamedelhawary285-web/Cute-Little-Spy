-- pgTAP: nothing unapproved ever reaches a figure — spec 010 T053, US11,
-- FR-003, FR-006, FR-007, FR-008, FR-010, FR-018, SC-002, SC-004.
--
-- This is the file the product's central promise rests on. FR-018 says a
-- figure derives from approved, non-archived data "by any code path", and the
-- way to prove that is a population test: seed a record in EVERY non-approved
-- state and an approved record on an archived company, then require each
-- figure and its record_counts to equal the approved non-archived population
-- exactly.

begin;
select plan(15);

select tests.create_user('own@ao2.example') as owner \gset
select tests.create_tenant('ao2-acme') as acme \gset
select tests.join(:'acme', :'owner', 'owner');
select tests.act_as_operator();

-- Our company, one live competitor, one ARCHIVED competitor.
insert into public.companies (tenant_id, kind, name, method) values
  (:'acme', 'own',        'Us',       'manual'),
  (:'acme', 'competitor', 'Live Co',  'manual'),
  (:'acme', 'competitor', 'Arch Co',  'manual');
update public.companies set review_state = 'approved' where tenant_id = :'acme';
select id as us    from public.companies where name = 'Us' \gset
select id as live  from public.companies where name = 'Live Co' \gset
select id as arch  from public.companies where name = 'Arch Co' \gset
update public.companies set archived_at = now() where id = :'arch';

insert into public.products (tenant_id, company_id, sku, name, method) values
  (:'acme', :'us',   'S-US', 'P-Us',   'manual'),
  (:'acme', :'live', 'S-LV', 'P-Live', 'manual'),
  (:'acme', :'arch', 'S-AR', 'P-Arch', 'manual');
update public.products set review_state = 'approved' where tenant_id = :'acme';
select id as p_us   from public.products where sku = 'S-US' \gset
select id as p_live from public.products where sku = 'S-LV' \gset
select id as p_arch from public.products where sku = 'S-AR' \gset

insert into public.fx_rates (tenant_id, currency, rate_to_base, valid_from, method)
  values (:'acme', 'SAR', 1, '2026-01-01', 'manual'),
         (:'acme', 'USD', 4, '2026-01-01', 'manual');

-- PRICES: one approved per live company, one in EVERY non-approved state, and
-- one approved under the archived company.
insert into public.prices (tenant_id, product_id, amount, currency, effective_from, method) values
  (:'acme', :'p_us',   100, 'SAR', '2026-01-05', 'manual'),  -- approved
  (:'acme', :'p_live', 300, 'SAR', '2026-01-06', 'manual'),  -- approved
  (:'acme', :'p_arch', 999, 'SAR', '2026-01-07', 'manual'),  -- approved, archived co
  (:'acme', :'p_us',   111, 'SAR', '2026-01-08', 'manual'),  -- draft
  (:'acme', :'p_us',   222, 'SAR', '2026-01-09', 'manual'),  -- submitted
  (:'acme', :'p_us',   333, 'SAR', '2026-01-10', 'manual'),  -- under_review
  (:'acme', :'p_us',   444, 'SAR', '2026-01-11', 'manual'),  -- correction_requested
  (:'acme', :'p_us',   555, 'SAR', '2026-01-12', 'manual'),  -- resubmitted
  (:'acme', :'p_us',   666, 'SAR', '2026-01-13', 'manual'),  -- rejected
  (:'acme', :'p_us',    77, 'EUR', '2026-01-14', 'manual');  -- approved, NO rate
update public.prices set review_state = 'approved'            where amount in (100,300,999,77);
update public.prices set review_state = 'submitted'            where amount = 222;
update public.prices set review_state = 'under_review'         where amount = 333;
update public.prices set review_state = 'correction_requested' where amount = 444;
update public.prices set review_state = 'resubmitted'          where amount = 555;
update public.prices set review_state = 'rejected'             where amount = 666;

-- FEATURES: all three cell states, plus a non-approved record that must not
-- turn a not_known into a holds.
insert into public.features (tenant_id, product_id, name, method, holds) values
  (:'acme', :'p_us',   'Delivery', 'manual', true),
  (:'acme', :'p_live', 'Delivery', 'manual', false),
  (:'acme', :'p_us',   'Loyalty',  'manual', true),
  (:'acme', :'p_live', 'Loyalty',  'manual', true);   -- left DRAFT
update public.features set review_state = 'approved'
  where tenant_id = :'acme' and not (product_id = :'p_live' and name = 'Loyalty');

insert into public.market_share (tenant_id, value, period, subject_company_id, method)
  values (:'acme', 0.25, '2026-01', :'us', 'manual');
update public.market_share set review_state = 'approved' where tenant_id = :'acme';

insert into public.regions (tenant_id, name_en, name_ar, country)
  values (:'acme', 'Riyadh', 'الرياض', 'SA');
select id as region from public.regions where tenant_id = :'acme' \gset
insert into public.locations (tenant_id, region_id, name, country, method, company_id) values
  (:'acme', :'region', 'Store A', 'SA', 'manual', :'us'),
  (:'acme', :'region', 'Store B', 'SA', 'manual', :'us'),     -- left DRAFT
  (:'acme', :'region', 'Store C', 'SA', 'manual', :'live');
update public.locations set review_state = 'approved' where name in ('Store A', 'Store C');

\set filters '{"competitor_ids":["'
select format('{"competitor_ids":["%s","%s"],"granularity":"month","period_start":"2026-01-01","region_id":"%s"}',
              :'live', :'arch', :'region') as f \gset
select app.analysis_comparison(:'acme', :'f'::jsonb) as cmp \gset

-- ---------------------------------------------------------------------------
-- 1-4. prices: only the two approved, live-company rows contribute
-- ---------------------------------------------------------------------------
select is((:'cmp'::jsonb -> 'record_counts' ->> 'prices')::int, 2,
          'six non-approved prices, an archived company''s price and an unconvertible '
          'one all contribute nothing (SC-002)');
select is((:'cmp'::jsonb -> 'prices' -> :'us' ->> 'avg')::numeric, 100::numeric,
          'our average is the approved row alone, not polluted by the six pending ones');
select is((:'cmp'::jsonb -> 'prices' -> :'live' ->> 'avg')::numeric, 300::numeric,
          'and the competitor''s is its own approved row');
-- The index is against the comparison set's average of the per-company
-- averages: (100 + 300) / 2 = 200, so 100 indexes at 50 and 300 at 150.
select is((:'cmp'::jsonb -> 'prices' -> :'us' ->> 'index')::numeric, 50.0::numeric,
          'the index is against the comparison set''s average, 100 = average (FR-007)');

-- ---------------------------------------------------------------------------
-- 5. the unconvertible count (FR-006): the EUR price is approved but has no
-- rate, so it is counted rather than silently dropped.
-- ---------------------------------------------------------------------------
select is(app.analysis_unconvertible_prices(:'acme', :'f'::jsonb), 1,
          'the approved price with no effective rate is COUNTED, not dropped (FR-006)');

-- ---------------------------------------------------------------------------
-- 6-9. the three feature cell states, each distinct (FR-003)
-- ---------------------------------------------------------------------------
select is((select c.obj -> 'cells' ->> :'us'
             from pg_catalog.jsonb_array_elements(:'cmp'::jsonb -> 'features') as c(obj)
            where c.obj ->> 'feature_id' = 'Delivery'),
          'holds', 'a record with holds = true reads as holds');
select is((select c.obj -> 'cells' ->> :'live'
             from pg_catalog.jsonb_array_elements(:'cmp'::jsonb -> 'features') as c(obj)
            where c.obj ->> 'feature_id' = 'Delivery'),
          'does_not_hold',
          'a record with holds = false reads as does_not_hold -- only a RECORD may '
          'say this (spec.md line 205)');
select is((select c.obj -> 'cells' ->> :'live'
             from pg_catalog.jsonb_array_elements(:'cmp'::jsonb -> 'features') as c(obj)
            where c.obj ->> 'feature_id' = 'Loyalty'),
          'not_known',
          'a DRAFT record leaves the cell not_known -- it does not leak in as holds');
select is((select c.obj ->> 'own_position'
             from pg_catalog.jsonb_array_elements(:'cmp'::jsonb -> 'features') as c(obj)
            where c.obj ->> 'feature_id' = 'Delivery'),
          'leads', 'own_position reads leads where only we hold the feature (FR-004)');

-- ---------------------------------------------------------------------------
-- 10-11. market share's negative half (FR-008)
-- ---------------------------------------------------------------------------
select is((:'cmp'::jsonb -> 'market_share' -> :'us' ->> 'share_pct')::numeric, 25.00::numeric,
          'our approved share is reported');
select ok(not (:'cmp'::jsonb -> 'market_share' -> :'live') ? 'share_pct',
          'a company with no approved share has NO share_pct key at all -- never 0, '
          'never inferred (FR-008)');

-- ---------------------------------------------------------------------------
-- 12. presence counts approved attributed locations only (FR-009)
-- ---------------------------------------------------------------------------
select is((:'cmp'::jsonb -> 'presence' -> :'us' ->> 'locations')::int, 1,
          'the draft location is not counted -- presence is approved rows only');

-- ---------------------------------------------------------------------------
-- 13. the archived company keeps its column with archived: true and empty
-- figures, so the screen can say why rather than silently shrinking.
-- ---------------------------------------------------------------------------
select is((select c.obj ->> 'archived'
             from pg_catalog.jsonb_array_elements(:'cmp'::jsonb -> 'companies') as c(obj)
            where c.obj ->> 'company_id' = :'arch'),
          'true',
          'the archived competitor keeps its column, marked archived (Edge Cases)');

-- ---------------------------------------------------------------------------
-- 14. FR-017 structurally: the executive KPIs read the comparison's own
-- output, so a KPI and the figure behind it cannot disagree.
-- ---------------------------------------------------------------------------
-- Copied straight through: the KPI IS the comparison's own figure. The key is
-- `own_price_index` since C17 -- it was `our_price_avg`, a tile FR-016 never
-- named, against a figure FR-016 never asked for.
select is((app.analysis_executive(:'acme', :'f'::jsonb)
             -> 'own_price_index' ->> 'value')::numeric,
          (:'cmp'::jsonb -> 'prices' -> :'us' ->> 'index')::numeric,
          'the price-index KPI equals the comparison figure behind it (FR-017)');

-- Derived, not copied: FR-016 items 4 and 5 are counts OVER the comparison's
-- feature rows, so this is the harder half of FR-017 -- a KPI computed from the
-- comparison's output still cannot disagree with the matrix the user reads.
select is((app.analysis_executive(:'acme', :'f'::jsonb)
             -> 'features_leading' ->> 'value')::bigint,
          (select count(*)
             from pg_catalog.jsonb_array_elements(:'cmp'::jsonb -> 'features') as f(obj)
            where f.obj ->> 'own_position' = 'leads'),
          'the features-leading KPI counts the same rows the matrix shows (FR-017)');

select * from finish();
rollback;
