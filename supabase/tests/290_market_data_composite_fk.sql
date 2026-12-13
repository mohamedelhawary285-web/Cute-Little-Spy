-- pgTAP: tenant-matched composite FKs — T022, US7, FR-004. Every child
-- reference carries the tenant: a row pointing at ANOTHER tenant's parent is
-- refused with 23503 (cross_tenant_reference 422 via the §8 map), whatever
-- the parent's own visibility.

begin;
select plan(13);

select tests.create_user('own@md9.example') as owner \gset
select tests.create_user('bob@md9b.example') as bob_id \gset
select tests.create_tenant('md9-a', 'active') as tenant_a \gset
select tests.create_tenant('md9-b', 'active') as tenant_b \gset
select tests.join(:'tenant_a', :'owner', 'owner');
select tests.join(:'tenant_b', :'bob_id', 'owner');

-- Tenant B's parent ids, captured while they are legitimately visible.
select tests.authenticate_as('bob@md9b.example');
insert into public.regions (tenant_id, name_en, name_ar, country)
  values (:'tenant_b', 'B Region', 'منطقة ب', 'SA');
select id as b_region from public.regions where tenant_id = :'tenant_b' limit 1 \gset
insert into public.companies (tenant_id, kind, name, method)
  values (:'tenant_b', 'own', 'B Co', 'manual');
select id as b_company from public.companies where tenant_id = :'tenant_b' limit 1 \gset
insert into public.products (tenant_id, company_id, sku, name, method)
  values (:'tenant_b', :'b_company', 'B-SKU', 'B Widget', 'manual');
select id as b_product from public.products where tenant_id = :'tenant_b' limit 1 \gset

-- Tenant A's own chain, so the negatives below are crosses and not simply
-- missing parents.
select tests.authenticate_as('own@md9.example');
insert into public.companies (tenant_id, kind, name, method)
  values (:'tenant_a', 'own', 'A Co', 'manual');
select id as a_company from public.companies where tenant_id = :'tenant_a' limit 1 \gset
insert into public.products (tenant_id, company_id, sku, name, method)
  values (:'tenant_a', :'a_company', 'A-SKU', 'A Widget', 'manual');
select id as a_product from public.products where tenant_id = :'tenant_a' limit 1 \gset
insert into public.regions (tenant_id, name_en, name_ar, country)
  values (:'tenant_a', 'A Region', 'منطقة أ', 'SA');
select id as a_region from public.regions where tenant_id = :'tenant_a' limit 1 \gset

-- Every composite FK, crossed:
select throws_ok(
  format($$insert into public.products (tenant_id, company_id, sku, name, method)
          values (%L, %L, 'X-1', 'Crossed', 'manual')$$, :'tenant_a', :'b_company'),
  '23503'::char(5), NULL::text, 'products → another tenant''s company');
select throws_ok(
  format($$insert into public.features (tenant_id, product_id, name, method)
          values (%L, %L, 'Crossed', 'manual')$$, :'tenant_a', :'b_product'),
  '23503'::char(5), NULL::text, 'features → another tenant''s product');
select throws_ok(
  format($$insert into public.prices (tenant_id, product_id, amount, currency, effective_from, method)
          values (%L, %L, 10.00, 'SAR', current_date, 'manual')$$, :'tenant_a', :'b_product'),
  '23503'::char(5), NULL::text, 'prices → another tenant''s product');
select throws_ok(
  format($$insert into public.revenue (tenant_id, product_id, amount, currency, period, method)
          values (%L, %L, 10.00, 'SAR', '2026-Q1', 'manual')$$, :'tenant_a', :'b_product'),
  '23503'::char(5), NULL::text, 'revenue → another tenant''s product');
select throws_ok(
  format($$insert into public.reviews (tenant_id, product_id, rating, title, method)
          values (%L, %L, 4, 'Crossed', 'manual')$$, :'tenant_a', :'b_product'),
  '23503'::char(5), NULL::text, 'reviews → another tenant''s product');
select throws_ok(
  format($$insert into public.messaging (tenant_id, product_id, channel, content, method)
          values (%L, %L, 'retail', 'Crossed', 'manual')$$, :'tenant_a', :'b_product'),
  '23503'::char(5), NULL::text, 'messaging → another tenant''s product');
select throws_ok(
  format($$insert into public.store_images (tenant_id, product_id, url, method)
          values (%L, %L, 'https://cdn.example/x.jpg', 'manual')$$, :'tenant_a', :'b_product'),
  '23503'::char(5), NULL::text, 'store_images → another tenant''s product');
select throws_ok(
  format($$insert into public.headcount (tenant_id, company_id, count, as_of, method)
          values (%L, %L, 5, current_date, 'manual')$$, :'tenant_a', :'b_company'),
  '23503'::char(5), NULL::text, 'headcount → another tenant''s company');
select throws_ok(
  format($$insert into public.market_share (tenant_id, value, period, subject_company_id, method)
          values (%L, 0.3, '2026-Q1', %L, 'manual')$$, :'tenant_a', :'b_company'),
  '23503'::char(5), NULL::text, 'market_share subject_company → another tenant''s company');
select throws_ok(
  format($$insert into public.market_share (tenant_id, value, period, subject_product_id, method)
          values (%L, 0.3, '2026-Q1', %L, 'manual')$$, :'tenant_a', :'b_product'),
  '23503'::char(5), NULL::text, 'market_share subject_product → another tenant''s product');
select throws_ok(
  format($$insert into public.market_share (tenant_id, value, period, subject_region_id, method)
          values (%L, 0.3, '2026-Q1', %L, 'manual')$$, :'tenant_a', :'b_region'),
  '23503'::char(5), NULL::text, 'market_share subject_region → another tenant''s region');
select throws_ok(
  format($$insert into public.locations (tenant_id, region_id, name, country, method)
          values (%L, %L, 'Crossed', 'SA', 'manual')$$, :'tenant_a', :'b_region'),
  '23503'::char(5), NULL::text, 'locations → another tenant''s region');

-- And the honest control: the same inserts against the tenant's OWN parents
-- succeed, so the refusals above are isolation and not a broken schema.
select lives_ok(
  format($$insert into public.prices (tenant_id, product_id, amount, currency, effective_from, method)
          values (%L, %L, 10.00, 'SAR', current_date, 'manual')$$, :'tenant_a', :'a_product'),
  'the same insert against the tenant''s own product succeeds');

select * from finish();
rollback;
