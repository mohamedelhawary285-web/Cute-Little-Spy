-- pgTAP: products and features — T007/T008. RLS, immutability, the composite
-- FKs, SKU uniqueness. Fields per data-model.md §4.2 (products.company_id,
-- products.sku, products.name, products.category) and §4.3 (features.product_id,
-- features.name).

begin;
select plan(15);

select tests.create_user('own@mdp.example')   as owner \gset
select tests.create_user('rival@mdp.example') as rival \gset
select tests.create_tenant('mdp-acme', 'active')  as acme  \gset
select tests.create_tenant('mdp-other', 'active') as other \gset
select tests.join(:'acme',  :'owner', 'owner');
select tests.join(:'other', :'rival', 'owner');

-- Both registries, so both tables' FKs can be exercised.
select tests.authenticate_as('rival@mdp.example');
insert into public.companies (tenant_id, kind, name, method)
  values (:'other', 'own', 'Rival Co', 'manual');
select id as rival_company from public.companies where tenant_id = :'other' limit 1 \gset
insert into public.products (tenant_id, company_id, sku, name, method)
  values (:'other', :'rival_company', 'RIVAL-1', 'Rival Widget', 'manual');
select id as rival_product from public.products where tenant_id = :'other' limit 1 \gset

-- ---------------------------------------------------------------------------
-- 1-2. exactly four policies per table, named by convention, TO authenticated
-- ---------------------------------------------------------------------------
select is((select count(*) from pg_policies
            where schemaname = 'public' and tablename in ('products','features')
              and policyname in ('products_select','products_insert','products_update','products_delete',
                                 'features_select','features_insert','features_update','features_delete')
              and roles = array['authenticated']::name[]),
          8::bigint,
          'products and features each carry their four conventions-named policies');

-- ---------------------------------------------------------------------------
-- 3-5. isolation: rival's rows invisible and unwritable from acme
-- ---------------------------------------------------------------------------
select tests.authenticate_as('own@mdp.example');
insert into public.companies (tenant_id, kind, name, method)
  values (:'acme', 'own', 'Own Co', 'manual');
select id as company_id from public.companies where tenant_id = :'acme' limit 1 \gset
select is((select count(*) from public.products where tenant_id = :'other'),
          0::bigint,
          'another tenant''s products are invisible');
select throws_ok(
  format($$insert into public.products (tenant_id, company_id, sku, name, method)
          values (%L, %L, 'SMUG-1', 'Smuggled', 'manual')$$, :'other', :'company_id'),
  '42501'::char(5), NULL::text,
  'a product under another tenant''s company is refused by the insert policy');

-- ---------------------------------------------------------------------------
-- 6-7. the legitimate path, and the composite FK to companies
-- ---------------------------------------------------------------------------
select lives_ok(
  format($$insert into public.products (tenant_id, company_id, sku, name, method)
          values (%L, %L, 'SKU-1', 'Widget', 'manual')$$, :'acme', :'company_id'),
  'the product is created under the own company');
select throws_ok(
  format($$insert into public.products (tenant_id, company_id, sku, name, method)
          values (%L, %L, 'X-1', 'Crossed', 'manual')$$, :'acme', :'rival_company'),
  '23503'::char(5), NULL::text,
  'a product under ANOTHER tenant''s company is refused by the composite FK (cross_tenant_reference)'::text);

-- ---------------------------------------------------------------------------
-- 8. the features composite FK to products
-- ---------------------------------------------------------------------------
select lives_ok(
  format($$insert into public.features (tenant_id, product_id, name, method)
          values (%L, %L, 'Wi-Fi', 'manual')$$, :'acme', (select id from public.products where tenant_id = :'acme' limit 1)),
  'the feature is created under the product');
select throws_ok(
  format($$insert into public.features (tenant_id, product_id, name, method)
          values (%L, %L, 'Crossed', 'manual')$$, :'acme', :'rival_product'),
  '23503'::char(5), NULL::text,
  'a feature under ANOTHER tenant''s product is refused by the composite FK');

-- ---------------------------------------------------------------------------
-- 9. SKU uniqueness within (tenant, company)
-- ---------------------------------------------------------------------------
select throws_ok(
  format($$insert into public.products (tenant_id, company_id, sku, name, method)
          values (%L, %L, 'SKU-1', 'Duplicate', 'manual')$$, :'acme', :'company_id'),
  '23505'::char(5), NULL::text,
  'a second product with the same sku under one company is refused (duplicate_sku)'::text);

-- ---------------------------------------------------------------------------
-- 10-13. immutability and provenance guards on both tables
-- ---------------------------------------------------------------------------
select throws_ok(
  format($$update public.products set tenant_id = %L where tenant_id = %L$$, :'other', :'acme'),
  '42501'::char(5), NULL::text,
  'products.tenant_id is immutable');
select throws_ok(
  format($$update public.features set tenant_id = %L where tenant_id = %L$$, :'other', :'acme'),
  '42501'::char(5), NULL::text,
  'features.tenant_id is immutable');
select throws_ok(
  format($$insert into public.products (tenant_id, company_id, sku, name, method)
          values (%L, %L, 'AI-1', 'AI Widget', 'ai')$$, :'acme', :'company_id'),
  'P0010'::char(5), NULL::text,
  'products.method=''ai'' is refused until spec 006 (P0010)');
select throws_ok(
  format($$insert into public.features (tenant_id, product_id, name, method, confidence)
          values (%L, %L, 'Confident', 'manual', 0.5)$$, :'acme',
         (select id from public.products where tenant_id = :'acme' limit 1)),
  '23514'::char(5), NULL::text,
  'features: method=''manual'' forces confidence to be null');

-- ---------------------------------------------------------------------------
-- 14. sku is required
-- ---------------------------------------------------------------------------
select throws_ok(
  format($$insert into public.products (tenant_id, company_id, name, method)
          values (%L, %L, 'No Sku', 'manual')$$, :'acme', :'company_id'),
  '23502'::char(5), NULL::text,
  'sku is required');

-- ---------------------------------------------------------------------------
-- 15-16. a Viewer's update matches no row on both tables
-- ---------------------------------------------------------------------------
select tests.create_user('view@mdp.example') as viewer \gset
select tests.join(:'acme', :'viewer', 'viewer');
select tests.authenticate_as('view@mdp.example');
select lives_ok(
  format($$update public.products set name = 'Hijacked' where tenant_id = %L$$, :'acme'),
  'a Viewer''s product update matches no row');
-- Read back as the Owner, not the Viewer. Since spec 005 migration 0032 a
-- Viewer sees approved rows only, and this row is at draft, so a read-back as
-- the Viewer would return NULL -- which would pass for "not 'Hijacked'" while
-- actually proving nothing about whether the update landed. The owner can see
-- the row, so this asserts what it says it does.
select tests.authenticate_as('own@mdp.example');
select is((select name from public.products where tenant_id = :'acme' and sku = 'SKU-1'),
          'Widget',
          'and the product is unchanged');

select * from finish();
rollback;
