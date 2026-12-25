-- pgTAP: store_images — T017/T018. RLS, immutability, the composite FK to
-- products. Fields per data-model.md §4.11 (store_images.url,
-- store_images.alt_text, store_images.product_id). The binary lives in a
-- private Storage bucket introduced by spec 006; url is the reference only.

begin;
select plan(9);

select tests.create_user('own@mds2.example')  as owner \gset
select tests.create_user('rival@mds2.example') as rival \gset
select tests.create_tenant('mds2-acme', 'active')  as acme  \gset
select tests.create_tenant('mds2-other', 'active') as other \gset
select tests.join(:'acme',  :'owner', 'owner');
select tests.join(:'other', :'rival', 'owner');

select tests.authenticate_as('rival@mds2.example');
insert into public.companies (tenant_id, kind, name, method)
  values (:'other', 'own', 'Rival Co', 'manual');
select id as rival_company from public.companies where tenant_id = :'other' limit 1 \gset
insert into public.products (tenant_id, company_id, sku, name, method)
  values (:'other', :'rival_company', 'RIVAL-1', 'Rival Widget', 'manual');
select id as rival_product from public.products where tenant_id = :'other' limit 1 \gset

select tests.authenticate_as('own@mds2.example');
insert into public.companies (tenant_id, kind, name, method)
  values (:'acme', 'own', 'Own Co', 'manual');
select id as company_id from public.companies where tenant_id = :'acme' limit 1 \gset
insert into public.products (tenant_id, company_id, sku, name, method)
  values (:'acme', :'company_id', 'SKU-1', 'Widget', 'manual');
select id as product_id from public.products where tenant_id = :'acme' limit 1 \gset

-- ---------------------------------------------------------------------------
-- 1. four conventions-named policies
-- ---------------------------------------------------------------------------
select is((select count(*) from pg_policies
            where schemaname = 'public' and tablename = 'store_images'
              and policyname in ('store_images_select','store_images_insert',
                                 'store_images_update','store_images_delete')
              and roles = array['authenticated']::name[]),
          4::bigint,
          'store_images carries exactly four conventions-named policies');

-- ---------------------------------------------------------------------------
-- 2-3. isolation
-- ---------------------------------------------------------------------------
select is((select count(*) from public.store_images where tenant_id = :'other'),
          0::bigint,
          'another tenant''s store_images are invisible');
select throws_ok(
  format($$insert into public.store_images (tenant_id, product_id, url, method)
          values (%L, %L, 'https://cdn.example/x.jpg', 'manual')$$, :'acme', :'rival_product'),
  '23503'::char(5), NULL::text,
  'an image under ANOTHER tenant''s product is refused by the composite FK');

-- ---------------------------------------------------------------------------
-- 4-6. the legitimate path and column checks
-- ---------------------------------------------------------------------------
select lives_ok(
  format($$insert into public.store_images (tenant_id, product_id, url, alt_text, method)
          values (%L, %L, 'https://cdn.example/sku-1.jpg', 'Front', 'manual')$$,
         :'acme', :'product_id'),
  'the image reference is created');
select throws_ok(
  format($$insert into public.store_images (tenant_id, product_id, alt_text, method)
          values (%L, %L, 'No URL', 'manual')$$, :'acme', :'product_id'),
  '23514'::char(5), NULL::text,
  'a picture without an address or a stored file is refused (0064)');
select throws_ok(
  format($$insert into public.store_images (tenant_id, product_id, url, method)
          values (%L, %L, 'https://cdn.example/ai.jpg', 'ai')$$, :'acme', :'product_id'),
  'P0010'::char(5), NULL::text,
  'store_images.method=''ai'' is refused until spec 006 (P0010)');

-- ---------------------------------------------------------------------------
-- 7. immutability
-- ---------------------------------------------------------------------------
select throws_ok(
  format($$update public.store_images set tenant_id = %L where tenant_id = %L$$, :'other', :'acme'),
  '42501'::char(5), NULL::text,
  'store_images.tenant_id is immutable');

-- ---------------------------------------------------------------------------
-- 8-11. a Viewer's update matches no row
-- ---------------------------------------------------------------------------
select tests.create_user('view@mds2.example') as viewer \gset
select tests.join(:'acme', :'viewer', 'viewer');
select tests.authenticate_as('view@mds2.example');
select lives_ok(
  format($$update public.store_images set alt_text = 'Hijacked' where tenant_id = %L$$, :'acme'),
  'a Viewer''s store_images update matches no row');
-- Read back as the Owner: since spec 005 migration 0032 a Viewer sees approved
-- rows only, and this row is at draft, so a Viewer's read-back would return
-- NULL and pass for the wrong reason.
select tests.authenticate_as('own@mds2.example');
select is((select alt_text from public.store_images where tenant_id = :'acme'),
          'Front',
          'and the image reference is unchanged');

select * from finish();
rollback;
