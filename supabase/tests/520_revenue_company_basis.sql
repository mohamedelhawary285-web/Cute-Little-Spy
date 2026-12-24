-- pgTAP: revenue company basis -- spec 015 T021, data-model.md Revenue §4,
-- §9-§10, research R3 and R5, contracts/sql-interface.md §4.
--
-- Revenue gains `company_id` (required, backfilled from the product),
-- `product_id` becomes nullable (a company-level figure names no product),
-- and `basis` says whether the figure is reported, estimated or observed.
-- This file asserts:
--
--   * a company-level row is stored and IS in the approved views -- the old
--     v_approved_revenue inner-joined products and dropped every one;
--   * a product row fills company_id from its product, and a mismatched pair
--     is refused by the named 23514 (company_mismatch);
--   * a product of another tenant is refused by the composite key;
--   * existing rows become `estimated` and every row carries its product's
--     company (the backfill invariant);
--   * conversion happens at the period's LAST day, and a row with no rate is
--     excluded, never zeroed;
--   * an archived company's revenue leaves the approved view.

begin;
select plan(21);

select tests.create_user('own@rv.example') as owner \gset
select tests.create_tenant('rv-acme') as acme \gset
select tests.create_tenant('rv-beta') as beta \gset
select tests.join(:'acme', :'owner', 'owner');

select tests.act_as_operator();
insert into public.companies (tenant_id, kind, name, method) values
  (:'acme', 'competitor', 'Rival Co',    'manual'),
  (:'acme', 'own',        'Our Co',      'manual'),
  (:'acme', 'competitor', 'Archived Co', 'manual');
select id as rival    from public.companies where tenant_id = :'acme' and name = 'Rival Co'    \gset
select id as own_co   from public.companies where tenant_id = :'acme' and name = 'Our Co'      \gset
select id as archived from public.companies where tenant_id = :'acme' and name = 'Archived Co' \gset

insert into public.products (tenant_id, company_id, sku, name, method) values
  (:'acme', :'rival',    'RV-1', 'RV Product',    'manual'),
  (:'acme', :'own_co',   'RV-2', 'Other Product', 'manual'),
  (:'acme', :'archived', 'RV-3', 'Archived Prod', 'manual');
select id as prod  from public.products where sku = 'RV-1' \gset
select id as prod2 from public.products where sku = 'RV-2' \gset
select id as prod3 from public.products where sku = 'RV-3' \gset

-- Another tenant's product, for the composite-key refusal.
insert into public.companies (tenant_id, kind, name, method)
  values (:'beta', 'competitor', 'Beta Co', 'manual');
select id as beta_co from public.companies where tenant_id = :'beta' \gset
insert into public.products (tenant_id, company_id, sku, name, method)
  values (:'beta', :'beta_co', 'B-1', 'Beta Product', 'manual');
select id as beta_prod from public.products where tenant_id = :'beta' \gset

-- ---------------------------------------------------------------------------
-- 1-4. the columns, and the old product_id requirement gone
-- ---------------------------------------------------------------------------
select has_column('public', 'revenue', 'company_id',
  'revenue carries company_id');
select has_column('public', 'revenue', 'basis',
  'revenue carries basis');
select is((select is_nullable from information_schema.columns
            where table_schema = 'public' and table_name = 'revenue'
              and column_name = 'product_id'),
          'YES',
          'revenue.product_id is nullable -- a company-level figure names no product');
select is((select is_nullable from information_schema.columns
            where table_schema = 'public' and table_name = 'revenue'
              and column_name = 'company_id'),
          'NO',
          'while company_id is required');

-- ---------------------------------------------------------------------------
-- 5-6. existing rows are `estimated` (the default), and nothing lost it
-- ---------------------------------------------------------------------------
-- Every row that exists -- including the one the fixture harness inserts --
-- carries a basis and a company: the backfill's invariant, read from the data.
select is((select count(*) from public.revenue where basis is null),
          0::bigint,
          'no revenue row is without a basis');
select is((select count(*) from public.revenue where company_id is null),
          0::bigint,
          'and none is without a company');

-- ---------------------------------------------------------------------------
-- 7-9. a product row fills its company; `basis` defaults to estimated
-- ---------------------------------------------------------------------------
select lives_ok(
  format($$insert into public.revenue (tenant_id, product_id, amount, currency, period, method)
          values (%L, %L, 100, 'USD', '2026-01', 'manual')$$, :'acme', :'prod'),
  'a product row inserts without naming a company');
select is((select company_id from public.revenue
            where tenant_id = :'acme' and product_id = :'prod'),
          :'rival'::uuid,
          'and company_id is filled from the product');
select is((select basis from public.revenue
            where tenant_id = :'acme' and product_id = :'prod'),
          'estimated'::app.figure_basis,
          'a row that names no basis is estimated');

-- ---------------------------------------------------------------------------
-- 10-11. a mismatched pair is refused, by the named 23514
-- ---------------------------------------------------------------------------
select throws_ok(
  format($$insert into public.revenue
             (tenant_id, company_id, product_id, amount, currency, period, method)
           values (%L, %L, %L, 1, 'SAR', '2026-01', 'manual')$$,
         :'acme', :'own_co', :'prod'),
  '23514', 'revenue company does not match its product',
  'a product and a company that do not belong together are refused');

-- And an UPDATE that would create the same mismatch is refused too.
select throws_ok(
  format($$update public.revenue set company_id = %L
           where tenant_id = %L and product_id = %L$$,
         :'own_co', :'acme', :'prod'),
  '23514', 'revenue company does not match its product',
  'changing the company of a product row to another company is refused');

-- ---------------------------------------------------------------------------
-- 12. another tenant's product is refused by the composite key
-- ---------------------------------------------------------------------------
select throws_ok(
  format($$insert into public.revenue
             (tenant_id, product_id, amount, currency, period, method)
           values (%L, %L, 1, 'SAR', '2026-01', 'manual')$$,
         :'acme', :'beta_prod'),
  '23503', null,
  'a product of another tenant is refused');

-- ---------------------------------------------------------------------------
-- 13-14. a company-level row is stored and reaches the approved view
-- ---------------------------------------------------------------------------
select lives_ok(
  format($$insert into public.revenue
             (tenant_id, company_id, amount, currency, period, method)
           values (%L, %L, 50, 'SAR', '2026-01', 'manual')$$,
         :'acme', :'rival'),
  'a company-level row inserts with no product');
update public.revenue set review_state = 'approved' where tenant_id = :'acme';
select is((select count(*) from public.v_approved_revenue
            where tenant_id = :'acme' and product_id is null),
          1::bigint,
          'and v_approved_revenue includes it -- the old view joined products and dropped it');

-- ---------------------------------------------------------------------------
-- 15-18. conversion at the period's LAST day (research R5)
-- ---------------------------------------------------------------------------
insert into public.fx_rates (tenant_id, currency, rate_to_base, valid_from, method) values
  (:'acme', 'USD', 2.0, '2026-01-15', 'manual'),
  (:'acme', 'USD', 3.0, '2026-02-01', 'manual'),
  (:'acme', 'SAR', 1.0, '2026-01-01', 'manual');
select id as usd_rev from public.revenue
  where tenant_id = :'acme' and product_id = :'prod' \gset
select is((select base_amount from public.v_revenue_base_currency where id = :'usd_rev'),
          200::numeric,
          'the rate on the period''s last day converts the figure (2.0, not the 3.0 of February)');
select is((select rate from public.v_revenue_base_currency where id = :'usd_rev'),
          2.0::numeric,
          'and the rate used is reported beside it');

insert into public.revenue (tenant_id, company_id, amount, currency, period, method)
  values (:'acme', :'rival', 10, 'EUR', '2026-01', 'manual');
update public.revenue set review_state = 'approved' where tenant_id = :'acme';
select is((select count(*) from public.v_revenue_base_currency
            where tenant_id = :'acme' and currency = 'EUR'),
          0::bigint,
          'a row with no applicable rate is excluded, never zeroed');
insert into public.fx_rates (tenant_id, currency, rate_to_base, valid_from, method)
  values (:'acme', 'EUR', 4.0, '2026-01-31', 'manual');
select is((select base_amount from public.v_revenue_base_currency
            where tenant_id = :'acme' and currency = 'EUR'),
          40::numeric,
          'a rate effective ON the last day applies');

-- ---------------------------------------------------------------------------
-- 19-20. an archived company's revenue leaves the approved view
-- ---------------------------------------------------------------------------
insert into public.revenue (tenant_id, product_id, amount, currency, period, method)
  values (:'acme', :'prod3', 5, 'SAR', '2026-01', 'manual');
select id as archived_rev from public.revenue
  where tenant_id = :'acme' and product_id = :'prod3' \gset
update public.revenue set review_state = 'approved'
 where tenant_id = :'acme' and id = :'archived_rev';
select is((select count(*) from public.v_approved_revenue where id = :'archived_rev'),
          1::bigint,
          'an approved row of a live company is in the view');
update public.companies set archived_at = now() where id = :'archived';
select is((select count(*) from public.v_approved_revenue where id = :'archived_rev'),
          0::bigint,
          'and leaves it once its company is archived');

-- ---------------------------------------------------------------------------
-- 21. the backfill invariant: a product row names its product's company
-- ---------------------------------------------------------------------------
select is((select count(*) from public.revenue r
            join public.products p
              on p.tenant_id = r.tenant_id and p.id = r.product_id
            where r.company_id <> p.company_id),
          0::bigint,
          'every product-level revenue row names its product''s company');

select * from finish();
rollback;
