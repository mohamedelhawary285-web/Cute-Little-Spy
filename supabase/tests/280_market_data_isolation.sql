-- pgTAP: cross-tenant isolation across every market-data table — T020, US7,
-- FR-002, FR-003, US7 sc.4, data-model.md §8.
--
-- Same discipline as 030_isolation.sql: tenant B holds a real row in every
-- market-data table, so every zero below is a withheld row, not an absent one;
-- the role switch is asserted before any negative is trusted; and a lookup by
-- id is compared against "does not exist" (byte-identical emptiness, FR-003).

begin;
select plan(44);

-- ---------------------------------------------------------------------------
-- Fixtures: tenant B gets a row in every market-data table, built by its own
-- owner so every insert passes RLS honestly.
-- ---------------------------------------------------------------------------
select tests.create_user('alice@md7-a.example') as alice_id \gset
select tests.create_user('bob@md7-b.example')   as bob_id   \gset
select tests.create_tenant('md7-a', 'active')   as tenant_a \gset
select tests.create_tenant('md7-b', 'active')   as tenant_b \gset
select tests.join(:'tenant_a', :'alice_id', 'owner');
select tests.join(:'tenant_b', :'bob_id',   'owner');

select tests.authenticate_as('bob@md7-b.example');
insert into public.regions (tenant_id, name_en, name_ar, country)
  values (:'tenant_b', 'B Region', 'منطقة ب', 'SA');
select id as b_region from public.regions where tenant_id = :'tenant_b' limit 1 \gset
insert into public.companies (tenant_id, kind, name, method)
  values (:'tenant_b', 'own', 'B Co', 'manual');
select id as b_company from public.companies where tenant_id = :'tenant_b' limit 1 \gset
insert into public.products (tenant_id, company_id, sku, name, method)
  values (:'tenant_b', :'b_company', 'B-SKU', 'B Widget', 'manual');
select id as b_product from public.products where tenant_id = :'tenant_b' limit 1 \gset
insert into public.features (tenant_id, product_id, name, method)
  values (:'tenant_b', :'b_product', 'B feature', 'manual');
select id as b_feature from public.features where tenant_id = :'tenant_b' limit 1 \gset
insert into public.prices (tenant_id, product_id, amount, currency, effective_from, method)
  values (:'tenant_b', :'b_product', 10.00, 'SAR', current_date, 'manual');
select id as b_price from public.prices where tenant_id = :'tenant_b' limit 1 \gset
insert into public.revenue (tenant_id, product_id, amount, currency, period, method)
  values (:'tenant_b', :'b_product', 100.00, 'SAR', '2026-Q1', 'manual');
select id as b_revenue from public.revenue where tenant_id = :'tenant_b' limit 1 \gset
insert into public.market_share (tenant_id, value, period, subject_product_id, method)
  values (:'tenant_b', 0.4, '2026-Q1', :'b_product', 'manual');
select id as b_share from public.market_share where tenant_id = :'tenant_b' limit 1 \gset
insert into public.reviews (tenant_id, product_id, rating, title, method)
  values (:'tenant_b', :'b_product', 3, 'B review', 'manual');
select id as b_review from public.reviews where tenant_id = :'tenant_b' limit 1 \gset
insert into public.messaging (tenant_id, product_id, channel, content, method)
  values (:'tenant_b', :'b_product', 'retail', 'B copy', 'manual');
select id as b_message from public.messaging where tenant_id = :'tenant_b' limit 1 \gset
insert into public.headcount (tenant_id, company_id, count, as_of, method)
  values (:'tenant_b', :'b_company', 5, current_date, 'manual');
select id as b_headcount from public.headcount where tenant_id = :'tenant_b' limit 1 \gset
insert into public.locations (tenant_id, region_id, name, country, method)
  values (:'tenant_b', :'b_region', 'B Store', 'SA', 'manual');
select id as b_location from public.locations where tenant_id = :'tenant_b' limit 1 \gset
insert into public.store_images (tenant_id, product_id, url, method)
  values (:'tenant_b', :'b_product', 'https://cdn.example/b.jpg', 'manual');
select id as b_image from public.store_images where tenant_id = :'tenant_b' limit 1 \gset
-- 0055: an fx_rates write by a client role names the base it expects.
select set_config('app.expected_base_currency',
  (select base_currency from public.tenants where id = :'tenant_b'), true) as _ \gset
insert into public.fx_rates (tenant_id, currency, rate_to_base, valid_from, method)
  values (:'tenant_b', 'USD', 3.75, current_date, 'manual');
select id as b_fx from public.fx_rates where tenant_id = :'tenant_b' limit 1 \gset

-- Tenant A also holds its own company, so the read-own positives below prove
-- isolation rather than a deny-everything policy.
select tests.authenticate_as('alice@md7-a.example');
insert into public.companies (tenant_id, kind, name, method)
  values (:'tenant_a', 'own', 'A Co', 'manual');
select id as a_company from public.companies where tenant_id = :'tenant_a' limit 1 \gset

-- ---------------------------------------------------------------------------
-- 1-12. an owner of tenant A sees none of tenant B's rows, per table
-- ---------------------------------------------------------------------------
select is(current_user::text, 'authenticated'::text, 'policies are engaged');
select is((select count(*) from public.companies    where tenant_id = :'tenant_b'), 0::bigint, 'B companies invisible');
select is((select count(*) from public.products     where tenant_id = :'tenant_b'), 0::bigint, 'B products invisible');
select is((select count(*) from public.features     where tenant_id = :'tenant_b'), 0::bigint, 'B features invisible');
select is((select count(*) from public.prices       where tenant_id = :'tenant_b'), 0::bigint, 'B prices invisible');
select is((select count(*) from public.revenue      where tenant_id = :'tenant_b'), 0::bigint, 'B revenue invisible');
select is((select count(*) from public.market_share where tenant_id = :'tenant_b'), 0::bigint, 'B market_share invisible');
select is((select count(*) from public.reviews      where tenant_id = :'tenant_b'), 0::bigint, 'B reviews invisible');
select is((select count(*) from public.messaging    where tenant_id = :'tenant_b'), 0::bigint, 'B messaging invisible');
select is((select count(*) from public.headcount    where tenant_id = :'tenant_b'), 0::bigint, 'B headcount invisible');
select is((select count(*) from public.locations    where tenant_id = :'tenant_b'), 0::bigint, 'B locations invisible');
select is((select count(*) from public.store_images where tenant_id = :'tenant_b'), 0::bigint, 'B store_images invisible');
select is((select count(*) from public.fx_rates     where tenant_id = :'tenant_b'), 0::bigint, 'B fx_rates invisible');

-- ---------------------------------------------------------------------------
-- 13-24. a lookup by id is indistinguishable from "does not exist" (FR-003)
-- ---------------------------------------------------------------------------
select is((select count(*) from public.companies    where id = :'b_company'),   0::bigint, 'companies: id lookup is empty');
select is((select count(*) from public.products     where id = :'b_product'),   0::bigint, 'products: id lookup is empty');
select is((select count(*) from public.features     where id = :'b_feature'),   0::bigint, 'features: id lookup is empty');
select is((select count(*) from public.prices       where id = :'b_price'),     0::bigint, 'prices: id lookup is empty');
select is((select count(*) from public.revenue      where id = :'b_revenue'),   0::bigint, 'revenue: id lookup is empty');
select is((select count(*) from public.market_share where id = :'b_share'),     0::bigint, 'market_share: id lookup is empty');
select is((select count(*) from public.reviews      where id = :'b_review'),    0::bigint, 'reviews: id lookup is empty');
select is((select count(*) from public.messaging    where id = :'b_message'),   0::bigint, 'messaging: id lookup is empty');
select is((select count(*) from public.headcount    where id = :'b_headcount'), 0::bigint, 'headcount: id lookup is empty');
select is((select count(*) from public.locations    where id = :'b_location'),  0::bigint, 'locations: id lookup is empty');
select is((select count(*) from public.store_images where id = :'b_image'),     0::bigint, 'store_images: id lookup is empty');
select is((select count(*) from public.fx_rates     where id = :'b_fx'),        0::bigint, 'fx_rates: id lookup is empty');

-- ---------------------------------------------------------------------------
-- 25-29. all five membership roles: read own (positive) and refused write
-- into tenant B — the insert policy's has_role cannot be satisfied for a
-- tenant the person does not belong to, whatever their role IN tenant A.
-- ---------------------------------------------------------------------------
select tests.create_user('admin@md7-a.example') as admin_id \gset
select tests.join(:'tenant_a', :'admin_id', 'admin');
select tests.create_user('analyst@md7-a.example') as analyst_id \gset
select tests.join(:'tenant_a', :'analyst_id', 'analyst');
select tests.create_user('fs@md7-a.example') as fs_id \gset
select tests.join(:'tenant_a', :'fs_id', 'field_supervisor');
select tests.create_user('viewer@md7-a.example') as viewer_id \gset
select tests.join(:'tenant_a', :'viewer_id', 'viewer');

select is((select count(*) from public.companies where tenant_id = :'tenant_a'), 1::bigint, 'the owner reads their own tenant''s company');
select tests.authenticate_as('admin@md7-a.example');
select is((select count(*) from public.companies where tenant_id = :'tenant_a'), 1::bigint, 'the admin reads it');
select throws_ok(
  format($$insert into public.companies (tenant_id, kind, name, method)
          values (%L, 'competitor', 'Injected', 'manual')$$, :'tenant_b'),
  '42501'::char(5), NULL::text, 'the admin cannot insert into tenant B');
select tests.authenticate_as('analyst@md7-a.example');
select is((select count(*) from public.companies where tenant_id = :'tenant_a'), 1::bigint, 'the analyst reads it');
select throws_ok(
  format($$insert into public.companies (tenant_id, kind, name, method)
          values (%L, 'competitor', 'Injected', 'manual')$$, :'tenant_b'),
  '42501'::char(5), NULL::text, 'the analyst cannot insert into tenant B');
select tests.authenticate_as('fs@md7-a.example');
select is((select count(*) from public.companies where tenant_id = :'tenant_a'), 0::bigint,
  'the field supervisor does not read it: it is a draft (0074, ADR 0020)');
select throws_ok(
  format($$insert into public.companies (tenant_id, kind, name, method)
          values (%L, 'competitor', 'Injected', 'manual')$$, :'tenant_b'),
  '42501'::char(5), NULL::text, 'the field supervisor cannot insert into tenant B');
select tests.authenticate_as('viewer@md7-a.example');
-- FLIPPED by spec 005 migration 0032, in the same change that narrowed the
-- policy. The tenant-A company is at `draft`, and roles-and-permissions.md §2
-- rule 3 makes draft, submitted and rejected records invisible to a Viewer.
-- This assertion previously expected 1 and so encoded the unenforced gap as
-- expected behaviour. 470_approved_only_reads.sql proves the positive half --
-- that a Viewer DOES read the same row once it is approved -- so the rule is
-- pinned in both directions rather than only as an absence.
select is((select count(*) from public.companies where tenant_id = :'tenant_a'), 0::bigint,
          'the viewer does NOT read a draft company (rule 3; spec 005 migration 0032)');
select throws_ok(
  format($$insert into public.companies (tenant_id, kind, name, method)
          values (%L, 'competitor', 'Injected', 'manual')$$, :'tenant_b'),
  '42501'::char(5), NULL::text, 'the viewer cannot insert into tenant B');

-- ---------------------------------------------------------------------------
-- 30-31. a blanket UPDATE as the owner is confined to their own tenant
-- ---------------------------------------------------------------------------
select tests.authenticate_as('alice@md7-a.example');
select lives_ok(
  $$update public.companies set name = 'Hijacked'$$,
  'a blanket update runs, and RLS confines it to the caller''s own tenant');
reset role;
select is((select name from public.companies where id = :'b_company'),
          'B Co',
          'tenant B''s company is untouched, read as the unfiltered setup role');
select tests.authenticate_as('alice@md7-a.example');

-- ---------------------------------------------------------------------------
-- 32-38. a blanket DELETE confined likewise, read back unfiltered
-- ---------------------------------------------------------------------------
select tests.authenticate_as('viewer@md7-a.example');
select lives_ok(
  $$delete from public.companies$$,
  'a Viewer''s blanket delete matches no row');
reset role;
select is((select count(*) from public.companies where tenant_id = :'tenant_b'),
          1::bigint, 'tenant B''s company still exists after the Viewer''s delete');
select is((select count(*) from public.companies where tenant_id = :'tenant_a'),
          1::bigint, 'and so does tenant A''s — the Viewer deletes nothing, anywhere');
select is((select count(*) from public.products where tenant_id = :'tenant_b'),
          1::bigint, 'B products untouched');
select is((select count(*) from public.locations where tenant_id = :'tenant_b'),
          1::bigint, 'B locations untouched');
select is((select count(*) from public.fx_rates where tenant_id = :'tenant_b'),
          1::bigint, 'B fx_rates untouched');
select is((select count(*) from public.prices where tenant_id = :'tenant_b'),
          1::bigint, 'B prices untouched');
select is((select count(*) from public.reviews where tenant_id = :'tenant_b'),
          1::bigint, 'B reviews untouched');

select * from finish();
rollback;
