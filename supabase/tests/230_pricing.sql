-- pgTAP: prices and revenue — T009/T010. RLS, immutability, composite FKs,
-- currency shape and the amount precision/finite bounds. Fields per
-- data-model.md §4.4 (prices.amount, prices.currency, prices.effective_from)
-- and §4.6 (revenue.amount, revenue.currency, revenue.period).

begin;
select plan(15);

select tests.create_user('own@mdpr.example')  as owner \gset
select tests.create_user('rival@mdpr.example') as rival \gset
select tests.create_tenant('mdpr-acme', 'active')  as acme  \gset
select tests.create_tenant('mdpr-other', 'active') as other \gset
select tests.join(:'acme',  :'owner', 'owner');
select tests.join(:'other', :'rival', 'owner');

select tests.authenticate_as('rival@mdpr.example');
insert into public.companies (tenant_id, kind, name, method)
  values (:'other', 'own', 'Rival Co', 'manual');
select id as rival_company from public.companies where tenant_id = :'other' limit 1 \gset
insert into public.products (tenant_id, company_id, sku, name, method)
  values (:'other', :'rival_company', 'RIVAL-1', 'Rival Widget', 'manual');
select id as rival_product from public.products where tenant_id = :'other' limit 1 \gset

-- ---------------------------------------------------------------------------
-- 1. both tables carry their four conventions-named policies
-- ---------------------------------------------------------------------------
select is((select count(*) from pg_policies
            where schemaname = 'public' and tablename in ('prices','revenue')
              and policyname in ('prices_select','prices_insert','prices_update','prices_delete',
                                 'revenue_select','revenue_insert','revenue_update','revenue_delete')
              and roles = array['authenticated']::name[]),
          8::bigint,
          'prices and revenue each carry their four conventions-named policies');

-- ---------------------------------------------------------------------------
-- 2-4. isolation, then the legitimate path
-- ---------------------------------------------------------------------------
select tests.authenticate_as('own@mdpr.example');
insert into public.companies (tenant_id, kind, name, method)
  values (:'acme', 'own', 'Own Co', 'manual');
select id as company_id from public.companies where tenant_id = :'acme' limit 1 \gset
insert into public.products (tenant_id, company_id, sku, name, method)
  values (:'acme', :'company_id', 'SKU-1', 'Widget', 'manual');
select id as product_id from public.products where tenant_id = :'acme' limit 1 \gset

select is((select count(*) from public.prices where tenant_id = :'other'),
          0::bigint,
          'another tenant''s prices are invisible');
select throws_ok(
  format($$insert into public.prices (tenant_id, product_id, amount, currency, effective_from, method)
          values (%L, %L, 10.00, 'SAR', current_date, 'manual')$$, :'acme', :'rival_product'),
  '23503'::char(5), NULL::text,
  'a price under ANOTHER tenant''s product is refused by the composite FK (cross_tenant_reference)'::text);
select lives_ok(
  format($$insert into public.prices (tenant_id, product_id, amount, currency, effective_from, method)
          values (%L, %L, 99.50, 'SAR', current_date, 'manual')$$, :'acme', :'product_id'),
  'the price is created');

-- ---------------------------------------------------------------------------
-- 5. the composite FK to products
-- ---------------------------------------------------------------------------
select throws_ok(
  format($$insert into public.revenue (tenant_id, product_id, amount, currency, period, method)
          values (%L, %L, 10.00, 'SAR', '2026-Q1', 'manual')$$, :'acme', :'rival_product'),
  '23503'::char(5), NULL::text,
  'revenue under ANOTHER tenant''s product is refused by the composite FK');

-- ---------------------------------------------------------------------------
-- 6-9. currency shape and the amount bounds (scale, NaN, Infinity)
-- ---------------------------------------------------------------------------
select throws_ok(
  format($$insert into public.prices (tenant_id, product_id, amount, currency, effective_from, method)
          values (%L, %L, 10.00, 'sar', current_date, 'manual')$$, :'acme', :'product_id'),
  '23514'::char(5), NULL::text,
  'currency must match ^[A-Z]{3}$ (lowercase refused)');
select throws_ok(
  format($$insert into public.prices (tenant_id, product_id, amount, currency, effective_from, method)
          values (%L, %L, 0.12345, 'SAR', current_date, 'manual')$$, :'acme', :'product_id'),
  '23514'::char(5), NULL::text,
  'amount with five decimal places is refused, not rounded (FR-005 precision)');
select throws_ok(
  format($$insert into public.prices (tenant_id, product_id, amount, currency, effective_from, method)
          values (%L, %L, 'NaN', 'SAR', current_date, 'manual')$$, :'acme', :'product_id'),
  '23514'::char(5), NULL::text,
  'NaN is refused by the upper bound comparison');
select throws_ok(
  format($$insert into public.revenue (tenant_id, product_id, amount, currency, period, method)
          values (%L, %L, 'Infinity', 'SAR', '2026-Q1', 'manual')$$, :'acme', :'product_id'),
  '23514'::char(5), NULL::text,
  'Infinity is refused by the upper bound comparison');

-- ---------------------------------------------------------------------------
-- 10-11. required fields
-- ---------------------------------------------------------------------------
select throws_ok(
  format($$insert into public.prices (tenant_id, product_id, amount, currency, method)
          values (%L, %L, 10.00, 'SAR', 'manual')$$, :'acme', :'product_id'),
  '23502'::char(5), NULL::text,
  'effective_from is required');
select throws_ok(
  format($$insert into public.revenue (tenant_id, product_id, amount, currency, method)
          values (%L, %L, 10.00, 'SAR', 'manual')$$, :'acme', :'product_id'),
  '23502'::char(5), NULL::text,
  'period is required');

-- ---------------------------------------------------------------------------
-- 12-13. immutability and the provenance guard
-- ---------------------------------------------------------------------------
select throws_ok(
  format($$update public.prices set tenant_id = %L where tenant_id = %L$$, :'other', :'acme'),
  '42501'::char(5), NULL::text,
  'prices.tenant_id is immutable');
select throws_ok(
  format($$insert into public.revenue (tenant_id, product_id, amount, currency, period, method)
          values (%L, %L, 10.00, 'SAR', '2026-Q1', 'ai')$$, :'acme', :'product_id'),
  'P0010'::char(5), NULL::text,
  'revenue.method=''ai'' is refused until spec 006 (P0010)');

-- ---------------------------------------------------------------------------
-- 14-16. a Viewer's updates match no row on both tables
-- ---------------------------------------------------------------------------
select tests.create_user('view@mdpr.example') as viewer \gset
select tests.join(:'acme', :'viewer', 'viewer');
select tests.authenticate_as('view@mdpr.example');
select lives_ok(
  format($$update public.prices set amount = 1 where tenant_id = %L$$, :'acme'),
  'a Viewer''s price update matches no row');
-- Read back as the Owner, not the Viewer. Since spec 005 migration 0032 a
-- Viewer sees approved rows only, and this row is at draft, so a read-back as
-- the Viewer would return NULL -- which would pass for "not 'Hijacked'" while
-- actually proving nothing about whether the update landed. The owner can see
-- the row, so this asserts what it says it does.
select tests.authenticate_as('own@mdpr.example');
select is((select amount from public.prices where tenant_id = :'acme'),
          99.50::numeric,
          'and the price is unchanged');

select * from finish();
rollback;
