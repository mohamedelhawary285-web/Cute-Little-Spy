-- pgTAP: tenant_id immutability across every market-data table — T021, US7,
-- FR-001, US7 sc.5. On every table, `update … set tenant_id = <other>` fails
-- with 42501 from app.tg_tenant_id_immutable().

begin;
select plan(12);

select tests.create_user('own@md8.example') as owner \gset
select tests.create_user('bob@md8b.example') as bob_id \gset
select tests.create_tenant('md8-a', 'active') as tenant_a \gset
select tests.create_tenant('md8-b', 'active') as tenant_b \gset
select tests.join(:'tenant_a', :'owner', 'owner');
select tests.join(:'tenant_b', :'bob_id', 'owner');

select tests.authenticate_as('bob@md8b.example');
insert into public.regions (tenant_id, name_en, name_ar, country)
  values (:'tenant_b', 'B Region', 'منطقة ب', 'SA');
select id as b_region from public.regions where tenant_id = :'tenant_b' limit 1 \gset

select tests.authenticate_as('own@md8.example');
insert into public.regions (tenant_id, name_en, name_ar, country)
  values (:'tenant_a', 'A Region', 'منطقة أ', 'SA');
select id as a_region from public.regions where tenant_id = :'tenant_a' limit 1 \gset
insert into public.companies (tenant_id, kind, name, method)
  values (:'tenant_a', 'own', 'A Co', 'manual');
select id as a_company from public.companies where tenant_id = :'tenant_a' limit 1 \gset
insert into public.products (tenant_id, company_id, sku, name, method)
  values (:'tenant_a', :'a_company', 'A-SKU', 'A Widget', 'manual');
select id as a_product from public.products where tenant_id = :'tenant_a' limit 1 \gset
insert into public.features (tenant_id, product_id, name, method)
  values (:'tenant_a', :'a_product', 'A feature', 'manual');
select id as a_feature from public.features where tenant_id = :'tenant_a' limit 1 \gset
insert into public.prices (tenant_id, product_id, amount, currency, effective_from, method)
  values (:'tenant_a', :'a_product', 10.00, 'SAR', current_date, 'manual');
select id as a_price from public.prices where tenant_id = :'tenant_a' limit 1 \gset
insert into public.revenue (tenant_id, product_id, amount, currency, period, method)
  values (:'tenant_a', :'a_product', 100.00, 'SAR', '2026-Q1', 'manual');
select id as a_revenue from public.revenue where tenant_id = :'tenant_a' limit 1 \gset
insert into public.market_share (tenant_id, value, period, subject_product_id, method)
  values (:'tenant_a', 0.4, '2026-Q1', :'a_product', 'manual');
select id as a_share from public.market_share where tenant_id = :'tenant_a' limit 1 \gset
insert into public.reviews (tenant_id, product_id, rating, title, method)
  values (:'tenant_a', :'a_product', 3, 'A review', 'manual');
select id as a_review from public.reviews where tenant_id = :'tenant_a' limit 1 \gset
insert into public.messaging (tenant_id, product_id, channel, content, method)
  values (:'tenant_a', :'a_product', 'retail', 'A copy', 'manual');
select id as a_message from public.messaging where tenant_id = :'tenant_a' limit 1 \gset
insert into public.headcount (tenant_id, company_id, count, as_of, method)
  values (:'tenant_a', :'a_company', 5, current_date, 'manual');
select id as a_headcount from public.headcount where tenant_id = :'tenant_a' limit 1 \gset
insert into public.locations (tenant_id, region_id, name, country, method)
  values (:'tenant_a', :'a_region', 'A Store', 'SA', 'manual');
select id as a_location from public.locations where tenant_id = :'tenant_a' limit 1 \gset
insert into public.store_images (tenant_id, product_id, url, method)
  values (:'tenant_a', :'a_product', 'https://cdn.example/a.jpg', 'manual');
select id as a_image from public.store_images where tenant_id = :'tenant_a' limit 1 \gset
-- 0055: an fx_rates write by a client role names the base it expects.
select set_config('app.expected_base_currency',
  (select base_currency from public.tenants where id = :'tenant_a'), true) as _ \gset
insert into public.fx_rates (tenant_id, currency, rate_to_base, valid_from, method)
  values (:'tenant_a', 'USD', 3.75, current_date, 'manual');
select id as a_fx from public.fx_rates where tenant_id = :'tenant_a' limit 1 \gset

-- Every table: moving the row to tenant B is refused. The location fixture
-- intentionally shares the region-shaped quirk: its tenant_id move is refused
-- before the composite FK could even be re-evaluated.
select throws_ok(
  format($$update public.companies set tenant_id = %L where tenant_id = %L$$, :'tenant_b', :'tenant_a'),
  '42501'::char(5), NULL::text, 'companies.tenant_id is immutable');
select throws_ok(
  format($$update public.products set tenant_id = %L where tenant_id = %L$$, :'tenant_b', :'tenant_a'),
  '42501'::char(5), NULL::text, 'products.tenant_id is immutable');
select throws_ok(
  format($$update public.features set tenant_id = %L where tenant_id = %L$$, :'tenant_b', :'tenant_a'),
  '42501'::char(5), NULL::text, 'features.tenant_id is immutable');
select throws_ok(
  format($$update public.prices set tenant_id = %L where tenant_id = %L$$, :'tenant_b', :'tenant_a'),
  '42501'::char(5), NULL::text, 'prices.tenant_id is immutable');
select throws_ok(
  format($$update public.revenue set tenant_id = %L where tenant_id = %L$$, :'tenant_b', :'tenant_a'),
  '42501'::char(5), NULL::text, 'revenue.tenant_id is immutable');
select throws_ok(
  format($$update public.market_share set tenant_id = %L where tenant_id = %L$$, :'tenant_b', :'tenant_a'),
  '42501'::char(5), NULL::text, 'market_share.tenant_id is immutable');
select throws_ok(
  format($$update public.reviews set tenant_id = %L where tenant_id = %L$$, :'tenant_b', :'tenant_a'),
  '42501'::char(5), NULL::text, 'reviews.tenant_id is immutable');
select throws_ok(
  format($$update public.messaging set tenant_id = %L where tenant_id = %L$$, :'tenant_b', :'tenant_a'),
  '42501'::char(5), NULL::text, 'messaging.tenant_id is immutable');
select throws_ok(
  format($$update public.headcount set tenant_id = %L where tenant_id = %L$$, :'tenant_b', :'tenant_a'),
  '42501'::char(5), NULL::text, 'headcount.tenant_id is immutable');
select throws_ok(
  format($$update public.locations set tenant_id = %L where tenant_id = %L$$, :'tenant_b', :'tenant_a'),
  '42501'::char(5), NULL::text, 'locations.tenant_id is immutable');
select throws_ok(
  format($$update public.store_images set tenant_id = %L where tenant_id = %L$$, :'tenant_b', :'tenant_a'),
  '42501'::char(5), NULL::text, 'store_images.tenant_id is immutable');
select throws_ok(
  format($$update public.fx_rates set tenant_id = %L where tenant_id = %L$$, :'tenant_b', :'tenant_a'),
  '42501'::char(5), NULL::text, 'fx_rates.tenant_id is immutable');

select * from finish();
rollback;
