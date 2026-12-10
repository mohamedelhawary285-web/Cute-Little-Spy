-- pgTAP: provenance integrity — T023, US7, data-model.md §2,
-- contracts/sql-interface.md §2 and §5, SC-001, US7 sc.1–3.
--
-- `method` is NOT NULL by schema and every accepted row carries 'manual' (with
-- a null source_upload_id) until spec 006 provides uploads; `mapped` and `ai`
-- are refused by app.tg_method_manual_only() with P0010 on EVERY market-data
-- table, so no unverifiable provenance can land. The five provenance CHECKs
-- are asserted as constraint definitions, since no `ai` row is writable yet.

begin;
select plan(38);

select tests.create_user('own@mda2.example') as owner \gset
select tests.create_tenant('mda2-acme', 'active') as acme \gset
select tests.join(:'acme', :'owner', 'owner');
select tests.authenticate_as('own@mda2.example');

insert into public.companies (tenant_id, kind, name, method)
  values (:'acme', 'own', 'Own Co', 'manual');
select id as company_id from public.companies where tenant_id = :'acme' limit 1 \gset
insert into public.products (tenant_id, company_id, sku, name, method)
  values (:'acme', :'company_id', 'A-SKU', 'A Widget', 'manual');
select id as product_id from public.products where tenant_id = :'acme' limit 1 \gset
insert into public.regions (tenant_id, name_en, name_ar, country)
  values (:'acme', 'A Region', 'منطقة أ', 'SA');
select id as region_id from public.regions where tenant_id = :'acme' limit 1 \gset

-- ---------------------------------------------------------------------------
-- 1-2. the honest path: a manual write with a null source_upload_id
-- ---------------------------------------------------------------------------
select lives_ok(
  format($$insert into public.prices (tenant_id, product_id, amount, currency, effective_from, method)
          values (%L, %L, 10.00, 'SAR', current_date, 'manual')$$, :'acme', :'product_id'),
  'a method=''manual'' write with a null source_upload_id succeeds');
select is((select method from public.prices where tenant_id = :'acme' limit 1),
          'manual',
          'and the row carries its method');

-- ---------------------------------------------------------------------------
-- 3-26. mapped and ai are refused on EVERY market-data table (P0010)
-- ---------------------------------------------------------------------------
select throws_ok(
  format($$insert into public.companies (tenant_id, kind, name, method)
          values (%L, 'competitor', 'M Co', 'mapped')$$, :'acme'),
  'P0010'::char(5), NULL::text, 'companies: method=''mapped'' refused (P0010)');
select throws_ok(
  format($$insert into public.companies (tenant_id, kind, name, method)
          values (%L, 'competitor', 'AI Co', 'ai')$$, :'acme'),
  'P0010'::char(5), NULL::text, 'companies: method=''ai'' refused (P0010)');
select throws_ok(
  format($$insert into public.products (tenant_id, company_id, sku, name, method)
          values (%L, %L, 'M-1', 'M Widget', 'mapped')$$, :'acme', :'company_id'),
  'P0010'::char(5), NULL::text, 'products: mapped refused');
select throws_ok(
  format($$insert into public.products (tenant_id, company_id, sku, name, method)
          values (%L, %L, 'AI-1', 'AI Widget', 'ai')$$, :'acme', :'company_id'),
  'P0010'::char(5), NULL::text, 'products: ai refused');
select throws_ok(
  format($$insert into public.features (tenant_id, product_id, name, method)
          values (%L, %L, 'M feature', 'mapped')$$, :'acme', :'product_id'),
  'P0010'::char(5), NULL::text, 'features: mapped refused');
select throws_ok(
  format($$insert into public.features (tenant_id, product_id, name, method)
          values (%L, %L, 'AI feature', 'ai')$$, :'acme', :'product_id'),
  'P0010'::char(5), NULL::text, 'features: ai refused');
select throws_ok(
  format($$insert into public.prices (tenant_id, product_id, amount, currency, effective_from, method)
          values (%L, %L, 5.00, 'SAR', current_date, 'mapped')$$, :'acme', :'product_id'),
  'P0010'::char(5), NULL::text, 'prices: mapped refused');
select throws_ok(
  format($$insert into public.prices (tenant_id, product_id, amount, currency, effective_from, method)
          values (%L, %L, 5.00, 'SAR', current_date, 'ai')$$, :'acme', :'product_id'),
  'P0010'::char(5), NULL::text, 'prices: ai refused');
select throws_ok(
  format($$insert into public.revenue (tenant_id, product_id, amount, currency, period, method)
          values (%L, %L, 10.00, 'SAR', '2026-Q1', 'mapped')$$, :'acme', :'product_id'),
  'P0010'::char(5), NULL::text, 'revenue: mapped refused');
select throws_ok(
  format($$insert into public.revenue (tenant_id, product_id, amount, currency, period, method)
          values (%L, %L, 10.00, 'SAR', '2026-Q1', 'ai')$$, :'acme', :'product_id'),
  'P0010'::char(5), NULL::text, 'revenue: ai refused');
select throws_ok(
  format($$insert into public.market_share (tenant_id, value, period, subject_product_id, method)
          values (%L, 0.3, '2026-Q1', %L, 'mapped')$$, :'acme', :'product_id'),
  'P0010'::char(5), NULL::text, 'market_share: mapped refused');
select throws_ok(
  format($$insert into public.market_share (tenant_id, value, period, subject_product_id, method)
          values (%L, 0.3, '2026-Q1', %L, 'ai')$$, :'acme', :'product_id'),
  'P0010'::char(5), NULL::text, 'market_share: ai refused');
select throws_ok(
  format($$insert into public.reviews (tenant_id, product_id, rating, title, method)
          values (%L, %L, 4, 'M', 'mapped')$$, :'acme', :'product_id'),
  'P0010'::char(5), NULL::text, 'reviews: mapped refused');
select throws_ok(
  format($$insert into public.reviews (tenant_id, product_id, rating, title, method)
          values (%L, %L, 4, 'AI', 'ai')$$, :'acme', :'product_id'),
  'P0010'::char(5), NULL::text, 'reviews: ai refused');
select throws_ok(
  format($$insert into public.messaging (tenant_id, product_id, channel, content, method)
          values (%L, %L, 'retail', 'M', 'mapped')$$, :'acme', :'product_id'),
  'P0010'::char(5), NULL::text, 'messaging: mapped refused');
select throws_ok(
  format($$insert into public.messaging (tenant_id, product_id, channel, content, method)
          values (%L, %L, 'retail', 'AI', 'ai')$$, :'acme', :'product_id'),
  'P0010'::char(5), NULL::text, 'messaging: ai refused');
select throws_ok(
  format($$insert into public.headcount (tenant_id, company_id, count, as_of, method)
          values (%L, %L, 5, current_date, 'mapped')$$, :'acme', :'company_id'),
  'P0010'::char(5), NULL::text, 'headcount: mapped refused');
select throws_ok(
  format($$insert into public.headcount (tenant_id, company_id, count, as_of, method)
          values (%L, %L, 5, current_date, 'ai')$$, :'acme', :'company_id'),
  'P0010'::char(5), NULL::text, 'headcount: ai refused');
select throws_ok(
  format($$insert into public.locations (tenant_id, region_id, name, country, method)
          values (%L, %L, 'M Store', 'SA', 'mapped')$$, :'acme', :'region_id'),
  'P0010'::char(5), NULL::text, 'locations: mapped refused');
select throws_ok(
  format($$insert into public.locations (tenant_id, region_id, name, country, method)
          values (%L, %L, 'AI Store', 'SA', 'ai')$$, :'acme', :'region_id'),
  'P0010'::char(5), NULL::text, 'locations: ai refused');
select throws_ok(
  format($$insert into public.store_images (tenant_id, product_id, url, method)
          values (%L, %L, 'https://cdn.example/m.jpg', 'mapped')$$, :'acme', :'product_id'),
  'P0010'::char(5), NULL::text, 'store_images: mapped refused');
select throws_ok(
  format($$insert into public.store_images (tenant_id, product_id, url, method)
          values (%L, %L, 'https://cdn.example/ai.jpg', 'ai')$$, :'acme', :'product_id'),
  'P0010'::char(5), NULL::text, 'store_images: ai refused');
select throws_ok(
  format($$insert into public.fx_rates (tenant_id, currency, rate_to_base, valid_from, method)
          values (%L, 'EUR', 0.92, current_date, 'mapped')$$, :'acme'),
  'P0010'::char(5), NULL::text, 'fx_rates: mapped refused');
select throws_ok(
  format($$insert into public.fx_rates (tenant_id, currency, rate_to_base, valid_from, method)
          values (%L, 'EUR', 0.92, current_date, 'ai')$$, :'acme'),
  'P0010'::char(5), NULL::text, 'fx_rates: ai refused');

-- ---------------------------------------------------------------------------
-- 27-38. the five provenance CHECKs exist as constraint definitions per table
-- ---------------------------------------------------------------------------
select is((select count(*) from pg_constraint
            where conrelid = 'public.companies'::regclass
              and conname in ('companies_method_ai_confidence_chk',
                              'companies_method_non_ai_confidence_chk',
                              'companies_confidence_range_chk',
                              'companies_method_manual_upload_chk',
                              'companies_method_mapped_ai_upload_chk')),
          5::bigint, 'companies carries all five provenance CHECKs');
select is((select count(*) from pg_constraint
            where conrelid = 'public.products'::regclass
              and conname in ('products_method_ai_confidence_chk',
                              'products_method_non_ai_confidence_chk',
                              'products_confidence_range_chk',
                              'products_method_manual_upload_chk',
                              'products_method_mapped_ai_upload_chk')),
          5::bigint, 'products carries all five provenance CHECKs');
select is((select count(*) from pg_constraint
            where conrelid = 'public.features'::regclass
              and conname in ('features_method_ai_confidence_chk',
                              'features_method_non_ai_confidence_chk',
                              'features_confidence_range_chk',
                              'features_method_manual_upload_chk',
                              'features_method_mapped_ai_upload_chk')),
          5::bigint, 'features carries all five provenance CHECKs');
select is((select count(*) from pg_constraint
            where conrelid = 'public.prices'::regclass
              and conname in ('prices_method_ai_confidence_chk',
                              'prices_method_non_ai_confidence_chk',
                              'prices_confidence_range_chk',
                              'prices_method_manual_upload_chk',
                              'prices_method_mapped_ai_upload_chk')),
          5::bigint, 'prices carries all five provenance CHECKs');
select is((select count(*) from pg_constraint
            where conrelid = 'public.revenue'::regclass
              and conname in ('revenue_method_ai_confidence_chk',
                              'revenue_method_non_ai_confidence_chk',
                              'revenue_confidence_range_chk',
                              'revenue_method_manual_upload_chk',
                              'revenue_method_mapped_ai_upload_chk')),
          5::bigint, 'revenue carries all five provenance CHECKs');
select is((select count(*) from pg_constraint
            where conrelid = 'public.market_share'::regclass
              and conname in ('market_share_method_ai_confidence_chk',
                              'market_share_method_non_ai_confidence_chk',
                              'market_share_confidence_range_chk',
                              'market_share_method_manual_upload_chk',
                              'market_share_method_mapped_ai_upload_chk')),
          5::bigint, 'market_share carries all five provenance CHECKs');
select is((select count(*) from pg_constraint
            where conrelid = 'public.reviews'::regclass
              and conname in ('reviews_method_ai_confidence_chk',
                              'reviews_method_non_ai_confidence_chk',
                              'reviews_confidence_range_chk',
                              'reviews_method_manual_upload_chk',
                              'reviews_method_mapped_ai_upload_chk')),
          5::bigint, 'reviews carries all five provenance CHECKs');
select is((select count(*) from pg_constraint
            where conrelid = 'public.messaging'::regclass
              and conname in ('messaging_method_ai_confidence_chk',
                              'messaging_method_non_ai_confidence_chk',
                              'messaging_confidence_range_chk',
                              'messaging_method_manual_upload_chk',
                              'messaging_method_mapped_ai_upload_chk')),
          5::bigint, 'messaging carries all five provenance CHECKs');
select is((select count(*) from pg_constraint
            where conrelid = 'public.headcount'::regclass
              and conname in ('headcount_method_ai_confidence_chk',
                              'headcount_method_non_ai_confidence_chk',
                              'headcount_confidence_range_chk',
                              'headcount_method_manual_upload_chk',
                              'headcount_method_mapped_ai_upload_chk')),
          5::bigint, 'headcount carries all five provenance CHECKs');
select is((select count(*) from pg_constraint
            where conrelid = 'public.locations'::regclass
              and conname in ('locations_method_ai_confidence_chk',
                              'locations_method_non_ai_confidence_chk',
                              'locations_confidence_range_chk',
                              'locations_method_manual_upload_chk',
                              'locations_method_mapped_ai_upload_chk')),
          5::bigint, 'locations carries all five provenance CHECKs');
select is((select count(*) from pg_constraint
            where conrelid = 'public.store_images'::regclass
              and conname in ('store_images_method_ai_confidence_chk',
                              'store_images_method_non_ai_confidence_chk',
                              'store_images_confidence_range_chk',
                              'store_images_method_manual_upload_chk',
                              'store_images_method_mapped_ai_upload_chk')),
          5::bigint, 'store_images carries all five provenance CHECKs');
select is((select count(*) from pg_constraint
            where conrelid = 'public.fx_rates'::regclass
              and conname in ('fx_rates_method_ai_confidence_chk',
                              'fx_rates_method_non_ai_confidence_chk',
                              'fx_rates_confidence_range_chk',
                              'fx_rates_method_manual_upload_chk',
                              'fx_rates_method_mapped_ai_upload_chk')),
          5::bigint, 'fx_rates carries all five provenance CHECKs');

select * from finish();
rollback;
