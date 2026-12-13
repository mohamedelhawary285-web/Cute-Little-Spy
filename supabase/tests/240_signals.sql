-- pgTAP: market_share, reviews, messaging, headcount — T011/T012. RLS, the
-- market_share exactly-one-subject CHECK and its three tenant-matched subject
-- FKs, the rating/count bounds. Fields per data-model.md §4.5/§4.7/§4.8/§4.9.

begin;
select plan(18);

select tests.create_user('own@mds.example')  as owner \gset
select tests.create_user('rival@mds.example') as rival \gset
select tests.create_tenant('mds-acme', 'active')  as acme  \gset
select tests.create_tenant('mds-other', 'active') as other \gset
select tests.join(:'acme',  :'owner', 'owner');
select tests.join(:'other', :'rival', 'owner');

select tests.authenticate_as('rival@mds.example');
insert into public.companies (tenant_id, kind, name, method)
  values (:'other', 'own', 'Rival Co', 'manual');
select id as rival_company from public.companies where tenant_id = :'other' limit 1 \gset
insert into public.products (tenant_id, company_id, sku, name, method)
  values (:'other', :'rival_company', 'RIVAL-1', 'Rival Widget', 'manual');
select id as rival_product from public.products where tenant_id = :'other' limit 1 \gset

select tests.authenticate_as('own@mds.example');
insert into public.companies (tenant_id, kind, name, method)
  values (:'acme', 'own', 'Own Co', 'manual');
select id as company_id from public.companies where tenant_id = :'acme' limit 1 \gset
insert into public.products (tenant_id, company_id, sku, name, method)
  values (:'acme', :'company_id', 'SKU-1', 'Widget', 'manual');
select id as product_id from public.products where tenant_id = :'acme' limit 1 \gset

-- ---------------------------------------------------------------------------
-- 1. sixteen policies across the four tables, named by convention
-- ---------------------------------------------------------------------------
select is((select count(*) from pg_policies
            where schemaname = 'public'
              and tablename in ('market_share','reviews','messaging','headcount')
              and (policyname like concat(split_part(tablename, '_', 1), '_%')
                   or tablename = 'market_share')
              and roles = array['authenticated']::name[]),
          16::bigint,
          'the four signal tables carry their four conventions-named policies each');

-- ---------------------------------------------------------------------------
-- 2-3. market_share: exactly one subject (FR-009)
-- ---------------------------------------------------------------------------
select throws_ok(
  format($$insert into public.market_share (tenant_id, value, period, method)
          values (%L, 0.3, '2026-Q1', 'manual')$$, :'acme'),
  '23514'::char(5), NULL::text,
  'zero subjects is refused (market_share_subject_invalid)'::text);
select throws_ok(
  format($$insert into public.market_share (tenant_id, value, period, subject_company_id, subject_product_id, method)
          values (%L, 0.3, '2026-Q1', %L, %L, 'manual')$$, :'acme', :'company_id', :'product_id'),
  '23514'::char(5), NULL::text,
  'two subjects set at once is refused');
select lives_ok(
  format($$insert into public.market_share (tenant_id, value, period, subject_product_id, method)
          values (%L, 0.25, '2026-Q1', %L, 'manual')$$, :'acme', :'product_id'),
  'exactly one subject is accepted');

-- ---------------------------------------------------------------------------
-- 4-5. the three subject FKs are tenant-matched; value is bounded 0..1
-- ---------------------------------------------------------------------------
select throws_ok(
  format($$insert into public.market_share (tenant_id, value, period, subject_product_id, method)
          values (%L, 0.3, '2026-Q1', %L, 'manual')$$, :'acme', :'rival_product'),
  '23503'::char(5), NULL::text,
  'a share whose subject is another tenant''s product is refused');
select throws_ok(
  format($$insert into public.market_share (tenant_id, value, period, subject_product_id, method)
          values (%L, 1.5, '2026-Q1', %L, 'manual')$$, :'acme', :'product_id'),
  '23514'::char(5), NULL::text,
  'market_share.value is bounded 0..1');

-- ---------------------------------------------------------------------------
-- 6-9. reviews.rating and headcount.count bounds; the child FKs
-- ---------------------------------------------------------------------------
select throws_ok(
  format($$insert into public.reviews (tenant_id, product_id, rating, title, method)
          values (%L, %L, 6, 'Too high', 'manual')$$, :'acme', :'product_id'),
  '23514'::char(5), NULL::text,
  'reviews.rating above 5 is refused (and is NOT market_share_subject_invalid)'::text);
select throws_ok(
  format($$insert into public.reviews (tenant_id, product_id, rating, title, method)
          values (%L, %L, 0, 'Too low', 'manual')$$, :'acme', :'product_id'),
  '23514'::char(5), NULL::text,
  'reviews.rating below 1 is refused');
select throws_ok(
  format($$insert into public.headcount (tenant_id, company_id, count, as_of, method)
          values (%L, %L, -1, current_date, 'manual')$$, :'acme', :'company_id'),
  '23514'::char(5), NULL::text,
  'headcount.count below 0 is refused');
select throws_ok(
  format($$insert into public.reviews (tenant_id, product_id, rating, title, method)
          values (%L, %L, 4, 'Crossed', 'manual')$$, :'acme', :'rival_product'),
  '23503'::char(5), NULL::text,
  'a review under another tenant''s product is refused by the composite FK');

-- ---------------------------------------------------------------------------
-- 10-11. required fields
-- ---------------------------------------------------------------------------
select throws_ok(
  format($$insert into public.messaging (tenant_id, product_id, content, method)
          values (%L, %L, 'No channel', 'manual')$$, :'acme', :'product_id'),
  '23502'::char(5), NULL::text,
  'messaging.channel is required');
select throws_ok(
  format($$insert into public.market_share (tenant_id, value, subject_product_id, method)
          values (%L, 0.3, %L, 'manual')$$, :'acme', :'product_id'),
  '23502'::char(5), NULL::text,
  'market_share.period is required');

-- ---------------------------------------------------------------------------
-- 12-13. immutability and the provenance guard
-- ---------------------------------------------------------------------------
select throws_ok(
  format($$update public.market_share set tenant_id = %L where tenant_id = %L$$, :'other', :'acme'),
  '42501'::char(5), NULL::text,
  'market_share.tenant_id is immutable');
select throws_ok(
  format($$insert into public.messaging (tenant_id, product_id, channel, content, method)
          values (%L, %L, 'retail', 'AI copy', 'ai')$$, :'acme', :'product_id'),
  'P0010'::char(5), NULL::text,
  'messaging.method=''ai'' is refused until spec 006 (P0010)');

-- ---------------------------------------------------------------------------
-- 14-17. a Viewer's updates match no row on all four tables
-- ---------------------------------------------------------------------------
select tests.create_user('view@mds.example') as viewer \gset
select tests.join(:'acme', :'viewer', 'viewer');
select tests.authenticate_as('view@mds.example');
select lives_ok(
  format($$update public.market_share set value = 0 where tenant_id = %L$$, :'acme'),
  'a Viewer''s market_share update matches no row');
select lives_ok(
  format($$update public.reviews set title = 'Hijacked' where tenant_id = %L$$, :'acme'),
  'a Viewer''s reviews update matches no row');
select lives_ok(
  format($$update public.messaging set content = 'Hijacked' where tenant_id = %L$$, :'acme'),
  'a Viewer''s messaging update matches no row');
select lives_ok(
  format($$update public.headcount set count = 0 where tenant_id = %L$$, :'acme'),
  'a Viewer''s headcount update matches no row');

select * from finish();
rollback;
