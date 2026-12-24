-- pgTAP: sales estimates -- spec 015 T022, data-model.md §5, §9-§10,
-- contracts/sql-interface.md §4-§5, contracts/http-api.md §1.
--
-- `sales_estimates` holds branch-level or unit-level figures -- never a
-- company revenue figure (research R4). This file asserts every rule of
-- data-model §5, the tenant isolation and the Field Supervisor refusal, and
-- each registration point of contracts/sql-interface.md §5: the domain value,
-- the four guards, the narrowed select policy, an approved view, a review-queue
-- branch and grants that omit review_state.

begin;
select plan(36);

select tests.create_user('own@se.example') as owner \gset
select tests.create_user('view@se.example') as viewer \gset
select tests.create_user('fs@se.example') as field_sup \gset
select tests.create_tenant('se-acme') as acme \gset
select tests.create_tenant('se-beta') as beta \gset
select tests.join(:'acme', :'owner',     'owner');
select tests.join(:'acme', :'viewer',    'viewer');
select tests.join(:'acme', :'field_sup', 'field_supervisor');

select tests.act_as_operator();
insert into public.companies (tenant_id, kind, name, method) values
  (:'acme', 'competitor', 'SE Co',     'manual'),
  (:'acme', 'competitor', 'SE Other',  'manual'),
  (:'acme', 'competitor', 'SE Old',    'manual');
select id as co      from public.companies where tenant_id = :'acme' and name = 'SE Co'    \gset
select id as co2     from public.companies where tenant_id = :'acme' and name = 'SE Other' \gset
select id as co_old  from public.companies where tenant_id = :'acme' and name = 'SE Old'   \gset

insert into public.products (tenant_id, company_id, sku, name, method) values
  (:'acme', :'co',  'SE-P1', 'SE Product',    'manual'),
  (:'acme', :'co2', 'SE-P2', 'Other Product', 'manual');
select id as prod  from public.products where sku = 'SE-P1' \gset
select id as prod2 from public.products where sku = 'SE-P2' \gset

insert into public.regions (tenant_id, name_en, name_ar, country)
  values (:'acme', 'SE Region', 'منطقة', 'SA');
select id as region from public.regions where tenant_id = :'acme' \gset

insert into public.locations (tenant_id, region_id, company_id, name, country, method) values
  (:'acme', :'region', :'co',  'SE Branch',    'SA', 'manual'),
  (:'acme', :'region', :'co2', 'Other Branch', 'SA', 'manual');
select id as loc  from public.locations where name = 'SE Branch' \gset
select id as loc2 from public.locations where name = 'Other Branch' \gset

-- ---------------------------------------------------------------------------
-- 1-4. the columns of data-model §5, and the required ones
-- ---------------------------------------------------------------------------
select columns_are('public', 'sales_estimates',
  array['id','tenant_id','company_id','product_id','location_id','period','value',
        'currency','units','basis','review_state','method','confidence',
        'source_upload_id','source_locator','created_at','updated_at'],
  'sales_estimates has exactly the data-model §5 columns');
select col_not_null('public', 'sales_estimates', 'company_id',
  'company_id is required');
select col_not_null('public', 'sales_estimates', 'basis',
  'basis is required -- there is no default');
select col_not_null('public', 'sales_estimates', 'period',
  'period is required');

-- ---------------------------------------------------------------------------
-- 5-6. the detail rule: a product, a branch or units
-- ---------------------------------------------------------------------------
select throws_ok(
  format($$insert into public.sales_estimates
             (tenant_id, company_id, period, value, currency, basis, method)
           values (%L, %L, '2026-01', 10, 'SAR', 'reported', 'manual')$$,
         :'acme', :'co'),
  '23514', null,
  'a company total with no product, branch or units is refused (it is revenue)');
select lives_ok(
  format($$insert into public.sales_estimates
             (tenant_id, company_id, units, period, value, currency, basis, method)
           values (%L, %L, 5, '2026-01', 10, 'SAR', 'reported', 'manual')$$,
         :'acme', :'co'),
  'units alone are enough detail');

-- ---------------------------------------------------------------------------
-- 7-10. the same-company rule on product and branch
-- ---------------------------------------------------------------------------
select throws_ok(
  format($$insert into public.sales_estimates
             (tenant_id, company_id, product_id, period, value, currency, basis, method)
           values (%L, %L, %L, '2026-01', 1, 'SAR', 'reported', 'manual')$$,
         :'acme', :'co', :'prod2'),
  '23503', null,
  'a product of another company is refused');
select throws_ok(
  format($$insert into public.sales_estimates
             (tenant_id, company_id, location_id, period, value, currency, basis, method)
           values (%L, %L, %L, '2026-01', 1, 'SAR', 'reported', 'manual')$$,
         :'acme', :'co', :'loc2'),
  '23503', null,
  'a branch of another company is refused');
select is((select count(*) from pg_constraint
            where conrelid = 'public.sales_estimates'::regclass
              and conname in ('sales_estimates_product_same_company_fkey',
                              'sales_estimates_location_same_company_fkey')),
          2::bigint,
          'both cross-company keys are named *_same_company_* -- so the API maps them to company_mismatch');
select lives_ok(
  format($$insert into public.sales_estimates
             (tenant_id, company_id, product_id, location_id, period, value, currency, basis, method)
           values (%L, %L, %L, %L, '2026-01', 10, 'SAR', 'reported', 'manual')$$,
         :'acme', :'co', :'prod', :'loc'),
  'a product and a branch of the named company are accepted together');

-- ---------------------------------------------------------------------------
-- 11-14. value, units, currency and period
-- ---------------------------------------------------------------------------
select throws_ok(
  format($$insert into public.sales_estimates
             (tenant_id, company_id, units, period, value, currency, basis, method)
           values (%L, %L, 1, '2026-01', -1, 'SAR', 'reported', 'manual')$$,
         :'acme', :'co'),
  '23514', null, 'a negative value is refused');
select throws_ok(
  format($$insert into public.sales_estimates
             (tenant_id, company_id, units, period, value, currency, basis, method)
           values (%L, %L, 1, '2026-01', 1.00001, 'SAR', 'reported', 'manual')$$,
         :'acme', :'co'),
  '23514', null, 'a value with five decimal places is refused, never rounded');
select throws_ok(
  format($$insert into public.sales_estimates
             (tenant_id, company_id, units, period, value, currency, basis, method)
           values (%L, %L, 1, '2026-01', 1, 'sar', 'reported', 'manual')$$,
         :'acme', :'co'),
  '23514', null, 'a lower-case currency is refused');
select throws_ok(
  format($$insert into public.sales_estimates
             (tenant_id, company_id, units, period, value, currency, basis, method)
           values (%L, %L, 1, 'Q1 2027', 1, 'SAR', 'reported', 'manual')$$,
         :'acme', :'co'),
  '23514', 'Q1 2027 is not a period label (YYYY, YYYY-Qn or YYYY-MM)',
  'a free-text period is refused by the named period-label trigger (V4)');

-- ---------------------------------------------------------------------------
-- 15-16. the guards are attached
-- ---------------------------------------------------------------------------
select has_trigger('public', 'sales_estimates', 'tg_sales_estimates_review_state_immutable',
  'sales_estimates carries the review_state guard');
select has_trigger('public', 'sales_estimates', 'tg_sales_estimates_reviewed_row_lock',
  'and the under-review row lock');

-- ---------------------------------------------------------------------------
-- 17-20. isolation and the role rules
-- ---------------------------------------------------------------------------
insert into public.companies (tenant_id, kind, name, method)
  values (:'beta', 'competitor', 'Beta Co', 'manual');
insert into public.sales_estimates
  (tenant_id, company_id, units, period, value, currency, basis, method)
  select :'beta', id, 1, '2026-01', 1, 'SAR', 'reported', 'manual'
    from public.companies where tenant_id = :'beta';
select tests.authenticate_as('own@se.example');
select is((select count(*) from public.sales_estimates where tenant_id = :'beta'),
          0::bigint,
          'an acme Owner sees no sales estimate of the other tenant');
select isnt((select count(*) from public.sales_estimates where tenant_id = :'acme'),
          0::bigint,
          'while the same Owner does see acme''s own');

select tests.authenticate_as('fs@se.example');
select is((select count(*) from public.sales_estimates where tenant_id = :'acme'),
          0::bigint,
          'a Field Supervisor sees no sales estimate at all (V19)');

-- A draft and an approved row, to tell a Viewer's two answers apart.
select tests.act_as_operator();
insert into public.sales_estimates
  (tenant_id, company_id, units, period, value, currency, basis, method)
  values (:'acme', :'co', 2, '2026-02', 20, 'AED', 'estimated', 'manual');
select id as approved_row from public.sales_estimates
  where tenant_id = :'acme' and period = '2026-02' \gset
update public.sales_estimates set review_state = 'approved' where id = :'approved_row';
insert into public.sales_estimates
  (tenant_id, company_id, units, period, value, currency, basis, method)
  values (:'acme', :'co', 3, '2026-03', 30, 'SAR', 'estimated', 'manual');
select tests.authenticate_as('view@se.example');
select is((select count(*) from public.sales_estimates where id = :'approved_row'),
          1::bigint,
          'a Viewer sees the approved row');
select is((select count(*) from public.sales_estimates where period = '2026-03'),
          0::bigint,
          'and not the draft one');

-- ---------------------------------------------------------------------------
-- 21-26. registration: the domain, the queue, the approved view and its
-- conversion
-- ---------------------------------------------------------------------------
select tests.act_as_operator();
select lives_ok($$select 'sales_estimates'::app.reviewable_dimension$$,
  'the reviewable_dimension domain accepts sales_estimates');
insert into public.sales_estimates
  (tenant_id, company_id, units, period, value, currency, basis, method, review_state)
  values (:'acme', :'co', 1, '2026-04', 1, 'SAR', 'reported', 'manual', 'submitted');
select is((select count(*) from public.v_review_queue
            where tenant_id = :'acme' and entity_type = 'sales_estimates'),
          1::bigint,
          'v_review_queue has a sales_estimates branch');
select has_view('public', 'v_approved_sales_estimates',
  'an approved view is registered');
select is((select count(*) from public.v_sales_base_currency where id = :'approved_row'),
          0::bigint,
          'a figure in a currency with no rate is excluded -- not zeroed');

insert into public.fx_rates (tenant_id, currency, rate_to_base, valid_from, method) values
  (:'acme', 'AED', 2.0, '2026-01-20', 'manual'),
  (:'acme', 'AED', 5.0, '2026-03-01', 'manual');
select is((select base_amount from public.v_sales_base_currency where id = :'approved_row'),
          40::numeric,
          'conversion uses the rate of the period''s last day (2.0 on 2026-02-28, not 5.0 from March)');

-- ---------------------------------------------------------------------------
-- 27. the archived company leaves the approved view
-- ---------------------------------------------------------------------------
update public.companies set archived_at = now() where id = :'co_old';
insert into public.sales_estimates
  (tenant_id, company_id, units, period, value, currency, basis, method, review_state)
  values (:'acme', :'co_old', 1, '2026-05', 1, 'SAR', 'reported', 'manual', 'approved');
select is((select count(*) from public.v_approved_sales_estimates
            where company_id = :'co_old'),
          0::bigint,
          'an archived company''s approved estimate is not in the approved view');

-- ---------------------------------------------------------------------------
-- 28-35. policies and grants
-- ---------------------------------------------------------------------------
select policies_are('public', 'sales_estimates',
  array['sales_estimates_select','sales_estimates_insert',
        'sales_estimates_update','sales_estimates_delete'],
  'sales_estimates has exactly the four conventional policies');
select is((select count(*) from pg_policies
            where schemaname = 'public' and tablename = 'sales_estimates'
              and policyname = 'sales_estimates_select'
              and qual like '%field_supervisor%'),
          1::bigint,
          'the select policy refuses Field Supervisors explicitly');
select is((select count(*) from information_schema.column_privileges
            where table_schema = 'public' and table_name = 'sales_estimates'
              and column_name = 'review_state'
              and grantee in ('anon','authenticated','service_role')
              and privilege_type in ('INSERT','UPDATE')),
          0::bigint,
          'review_state carries no write grant for any client role');
select is((select count(*) from information_schema.column_privileges
            where table_schema = 'public' and table_name = 'sales_estimates'
              and grantee = 'authenticated' and privilege_type = 'INSERT'
              and column_name in ('company_id','product_id','location_id','period',
                                  'value','currency','units','basis')),
          8::bigint,
          'authenticated may insert every data column');
select is((select count(*) from information_schema.column_privileges
            where table_schema = 'public' and table_name = 'sales_estimates'
              and grantee = 'authenticated' and privilege_type = 'UPDATE'
              and column_name = 'company_id'),
          0::bigint,
          'company_id is create-only -- no update grant');
select has_index('public', 'products', 'products_tenant_company_id_key',
  'products has the (tenant, company, id) key the composite FK needs');
select has_index('public', 'locations', 'locations_tenant_company_id_key',
  'locations has the (tenant, company, id) key too');
select is((select count(*) from pg_constraint
            where conrelid = 'public.sales_estimates'::regclass
              and conname in ('sales_estimates_method_ai_confidence_chk',
                              'sales_estimates_method_non_ai_confidence_chk',
                              'sales_estimates_confidence_range_chk',
                              'sales_estimates_method_manual_upload_chk',
                              'sales_estimates_method_mapped_ai_upload_chk')),
          5::bigint,
          'sales_estimates carries all five provenance CHECKs');

select tests.authenticate_as('fs@se.example');
select throws_ok(
  format($$insert into public.sales_estimates
             (tenant_id, company_id, units, period, value, currency, basis, method)
           values (%L, %L, 1, '2026-06', 1, 'SAR', 'reported', 'manual')$$,
         :'acme', :'co'),
  '42501', null,
  'a Field Supervisor cannot insert a sales estimate either');
select tests.act_as_operator();

select * from finish();
rollback;
