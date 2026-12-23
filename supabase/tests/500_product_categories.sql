-- pgTAP: product categories -- spec 015 T004, research R1, data-model.md §3-§4.
--
-- The category table exists so the uuid filter `product_category_id` (already
-- in the filter set and the snapshot hash) names something, and so "Snacks",
-- "snacks " and "SNACKS" are one segment. This file asserts:
--
--   * spelling variants share one category, named by the first spelling seen (V1);
--   * the backfill invariant: every product with a category is linked to the
--     category of its cleaned key, and a blank category is linked to none;
--   * clients may read but never write the table;
--   * tenant isolation, in both directions;
--   * a Viewer does not see a category used only by unapproved products, and
--     does see it once a product using it is approved (data-model §3).

begin;
select plan(25);

select tests.create_user('own@pc.example')  as owner  \gset
select tests.create_user('view@pc.example') as viewer \gset
select tests.create_tenant('pc-acme') as acme \gset
select tests.create_tenant('pc-beta') as beta \gset
select tests.join(:'acme', :'owner',  'owner');
select tests.join(:'acme', :'viewer', 'viewer');

select tests.act_as_operator();
insert into public.companies (tenant_id, kind, name, method)
  values (:'acme', 'own', 'PC Co', 'manual');
select id as company from public.companies where tenant_id = :'acme' \gset

-- ---------------------------------------------------------------------------
-- V1: three spellings of one category, plus a null and a blank one
-- ---------------------------------------------------------------------------
insert into public.products (tenant_id, company_id, sku, name, category, method)
  values (:'acme', :'company', 'PC-1', 'P1', 'Snacks',  'manual'),
         (:'acme', :'company', 'PC-2', 'P2', 'snacks ', 'manual'),
         (:'acme', :'company', 'PC-3', 'P3', 'SNACKS',  'manual'),
         (:'acme', :'company', 'PC-4', 'P4', null,      'manual'),
         (:'acme', :'company', 'PC-5', 'P5', '   ',     'manual');

select is((select count(*) from public.product_categories where tenant_id = :'acme'),
          1::bigint,
          'the three spellings share ONE category (V1)');
select is((select name from public.product_categories where tenant_id = :'acme'),
          'Snacks',
          'and it is named by the first spelling seen');
select is((select count(distinct category_id) from public.products
            where tenant_id = :'acme' and sku like 'PC-%' and category_id is not null),
          1::bigint,
          'all three products point at that one category');
select is((select category_id from public.products where sku = 'PC-4'),
          null::uuid,
          'a null category sets no category_id');
select is((select category_id from public.products where sku = 'PC-5'),
          null::uuid,
          'a blank category sets no category_id either');
select is(app.category_key(' Snacks '), app.category_key('SNACKS'),
          'app.category_key normalises case and spacing to one key');
select is(app.category_key('   '), null::text,
          'and a blank name has no key');

-- Review finding: whitespace is COLLAPSED before trimming. Trimming first
-- leaves a tab (btrim removes spaces only), which the collapse then turns
-- into a trailing space -- a second key for the same category.
select is(app.category_key(E'Snacks\t'), app.category_key('Snacks'),
          'a trailing tab is not a second category');
select is(app.category_key(E'\t'), null::text,
          'a name of only tabs has no key');
select is(app.category_key(E'\u00a0'), null::text,
          'nor does a name of only non-breaking spaces');

insert into public.products (tenant_id, company_id, sku, name, category, method)
  values (:'acme', :'company', 'PC-6', 'P6', E'  Chips\t', 'manual'),
         (:'acme', :'company', 'PC-7', 'P7', E'Snacks\t', 'manual');
select is((select name from public.product_categories
            where tenant_id = :'acme' and match_key = app.category_key('Chips')),
          'Chips',
          'the display name is collapsed and trimmed too, keeping its letter case');
select is((select category_id from public.products where sku = 'PC-7'),
          (select id from public.product_categories
            where tenant_id = :'acme' and match_key = app.category_key('Snacks')),
          'and a tab-suffixed spelling links to the same category');

-- ---------------------------------------------------------------------------
-- Tenant isolation: the key is unique PER TENANT, so the same spelling in a
-- second tenant is a second row -- and invisible from the first.
-- ---------------------------------------------------------------------------
select tests.act_as_operator();
insert into public.companies (tenant_id, kind, name, method)
  values (:'beta', 'own', 'Beta Co', 'manual');
select id as beta_company from public.companies where tenant_id = :'beta' \gset
insert into public.products (tenant_id, company_id, sku, name, category, method)
  values (:'beta', :'beta_company', 'B-1', 'B1', 'Snacks', 'manual');

select is((select count(*) from public.product_categories
            where match_key = app.category_key('Snacks')),
          2::bigint,
          'the same spelling in two tenants is two categories -- unique per tenant');

-- ---------------------------------------------------------------------------
-- The Viewer rule (data-model §3): a category is visible only if an approved
-- product or approved share uses it.
-- ---------------------------------------------------------------------------
select tests.authenticate_as('view@pc.example');
select is((select count(*) from public.product_categories where tenant_id = :'acme'),
          0::bigint,
          'a Viewer does not see a category used only by unapproved products');

select tests.act_as_operator();
update public.products set review_state = 'approved' where sku = 'PC-1';
select tests.authenticate_as('view@pc.example');
select is((select count(*) from public.product_categories where tenant_id = :'acme'),
          1::bigint,
          'and sees it once a product using it is approved');
select is((select count(*) from public.product_categories where tenant_id = :'beta'),
          0::bigint,
          'while the other tenant''s category stays invisible to them');

-- ---------------------------------------------------------------------------
-- No client writes: the trigger and app.resolve_product_category are the only
-- writers (data-model §3).
-- ---------------------------------------------------------------------------
select tests.act_as_operator();
select tests.authenticate_as('own@pc.example');
select throws_ok(
  format($$insert into public.product_categories (tenant_id, name, match_key)
          values (%L, 'Injected', 'injected')$$, :'acme'),
  '42501', null, 'an Owner cannot insert a category');
select throws_ok(
  format($$update public.product_categories set name = 'Renamed' where tenant_id = %L$$,
         :'acme'),
  '42501', null, 'nor update one');
select throws_ok(
  format($$delete from public.product_categories where tenant_id = %L$$, :'acme'),
  '42501', null, 'nor delete one');

-- ---------------------------------------------------------------------------
-- The backfill invariant (the migration populates products.category_id):
-- every categorised product matches the category of its cleaned key, and no
-- blank category carries one.
-- ---------------------------------------------------------------------------
select tests.act_as_operator();
select is((select count(*) from public.products p
            where p.category is not null and btrim(p.category) <> ''
              and (p.category_id is null
                   or p.category_id <> (select pc.id from public.product_categories pc
                                         where pc.tenant_id = p.tenant_id
                                           and pc.match_key = app.category_key(p.category)))),
          0::bigint,
          'every product with a category is linked to the category of its key');
select is((select count(*) from public.products p
            where (p.category is null or btrim(p.category) = '')
              and p.category_id is not null),
          0::bigint,
          'and a blank category is linked to none');
select is((select count(*) from information_schema.columns
            where table_schema = 'public' and table_name = 'product_categories'
              and column_name = 'review_state'),
          0::bigint,
          'product_categories is review-exempt -- it carries no review_state');

-- ---------------------------------------------------------------------------
-- Review finding: category_id is always recomputed from the category text,
-- even when a write names category_id itself (the approved-edit path does).
-- ---------------------------------------------------------------------------
insert into public.products (tenant_id, company_id, sku, name, category, method)
  values (:'acme', :'company', 'PC-8', 'P8', 'Other', 'manual');
select id as pc1 from public.products where sku = 'PC-1' \gset
select id as other_cat from public.product_categories
  where tenant_id = :'acme' and match_key = app.category_key('Other') \gset
select format('{"category_id": "%s"}', :'other_cat') as other_json \gset

select tests.authenticate_as('own@pc.example');
select lives_ok(
  format($$select app.edit_approved_record('products', %L, %L::jsonb, null)$$,
         :'pc1', :'other_json'),
  'an Owner edits an approved product through the approved-edit path');
select is((select category_id from public.products where sku = 'PC-1'),
          (select id from public.product_categories
            where tenant_id = :'acme' and match_key = app.category_key('Snacks')),
          'and category_id is recomputed from category, never taken from the body');
select is((select review_state from public.products where sku = 'PC-1'),
          'under_review'::app.review_state,
          'the edit did reach the row (the reopen policy moved it)');

select * from finish();
rollback;
