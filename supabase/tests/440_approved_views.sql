-- pgTAP: the approved views and v_prices_base_currency — spec 005 T013,
-- FR-012 / FR-013 / SC-002 / SC-006.
--
-- This is the file spec 010 leans on. Every figure in the product is an
-- aggregate over these views, and FR-018 there says a figure derives from
-- approved, non-archived data "by any code path". So the assertions are
-- population assertions: a record is seeded in EVERY non-approved state, plus
-- an approved record belonging to an archived company, and each view is
-- required to contain exactly the approved non-archived rows and nothing else.
--
-- States are set here by updating review_state from the operator context,
-- which holds the column privilege the new guard tests for. That is
-- deliberate: 420_transition_matrix.sql proves the machine, and driving seven
-- states through the full transition dance here would test it a second time
-- while making the population under test hard to read.

begin;
select plan(13);

select tests.create_user('own@av.example') as owner \gset
select tests.create_tenant('av-acme') as acme \gset
select tests.join(:'acme', :'owner', 'owner');

-- ---------------------------------------------------------------------------
-- Two companies: one live, one archived. Both APPROVED -- archiving is not an
-- un-approval, which is the distinction these views have to honour.
-- ---------------------------------------------------------------------------
select tests.act_as_operator();
insert into public.companies (tenant_id, kind, name, method)
  values (:'acme', 'own', 'Live Co', 'manual');
insert into public.companies (tenant_id, kind, name, method)
  values (:'acme', 'competitor', 'Archived Co', 'manual');
update public.companies set review_state = 'approved' where tenant_id = :'acme';
select id as live_co from public.companies where name = 'Live Co' \gset
select id as arch_co from public.companies where name = 'Archived Co' \gset
update public.companies set archived_at = now() where id = :'arch_co';

-- One product under each, both approved.
insert into public.products (tenant_id, company_id, sku, name, method)
  values (:'acme', :'live_co', 'SKU-L', 'Live Product', 'manual'),
         (:'acme', :'arch_co', 'SKU-A', 'Archived Product', 'manual');
update public.products set review_state = 'approved' where tenant_id = :'acme';
select id as live_prod from public.products where sku = 'SKU-L' \gset
select id as arch_prod from public.products where sku = 'SKU-A' \gset

-- ---------------------------------------------------------------------------
-- 1-2. companies: the archived one is excluded though still approved; a
-- non-approved one is excluded too.
-- ---------------------------------------------------------------------------
select is((select count(*) from public.v_approved_companies where tenant_id = :'acme'),
          1::bigint,
          'v_approved_companies holds the live company only -- the archived one is '
          'still approved and still excluded');
select is((select review_state::text from public.companies where id = :'arch_co'),
          'approved',
          'and archiving did NOT change its review_state: it is not an un-approval');

-- ---------------------------------------------------------------------------
-- 3. products: the archived company's product is excluded through the chain,
-- although the product itself is approved and not archived.
-- ---------------------------------------------------------------------------
select is((select count(*) from public.v_approved_products where tenant_id = :'acme'),
          1::bigint,
          'v_approved_products excludes the archived company''s product via the chain');

-- ---------------------------------------------------------------------------
-- 4-7. prices: one row in EVERY state under the live product, plus an
-- approved row under the archived company's product. Only the approved,
-- non-archived one may appear.
-- ---------------------------------------------------------------------------
insert into public.prices (tenant_id, product_id, amount, currency, effective_from, method)
  values (:'acme', :'live_prod', 10, 'USD', '2026-03-01', 'manual'),   -- approved
         (:'acme', :'live_prod', 20, 'USD', '2026-03-02', 'manual'),   -- draft
         (:'acme', :'live_prod', 30, 'USD', '2026-03-03', 'manual'),   -- submitted
         (:'acme', :'live_prod', 40, 'USD', '2026-03-04', 'manual'),   -- under_review
         (:'acme', :'live_prod', 50, 'USD', '2026-03-05', 'manual'),   -- correction_requested
         (:'acme', :'live_prod', 60, 'USD', '2026-03-06', 'manual'),   -- resubmitted
         (:'acme', :'live_prod', 70, 'USD', '2026-03-07', 'manual'),   -- rejected
         (:'acme', :'arch_prod', 80, 'USD', '2026-03-08', 'manual');   -- approved, archived co
update public.prices set review_state = 'approved'            where amount in (10, 80);
update public.prices set review_state = 'submitted'            where amount = 30;
update public.prices set review_state = 'under_review'         where amount = 40;
update public.prices set review_state = 'correction_requested' where amount = 50;
update public.prices set review_state = 'resubmitted'          where amount = 60;
update public.prices set review_state = 'rejected'             where amount = 70;

select is((select count(*) from public.v_approved_prices where tenant_id = :'acme'),
          1::bigint,
          'v_approved_prices holds exactly one row: seven states and an archived '
          'company contribute nothing (SC-002)');
select is((select amount from public.v_approved_prices where tenant_id = :'acme'),
          10::numeric,
          'and it is the approved row under the live company');
select is((select count(*) from public.v_approved_prices
            where tenant_id = :'acme' and amount = 80),
          0::bigint,
          'the approved price under the ARCHIVED company is absent');
select is((select count(*) from public.prices where tenant_id = :'acme'),
          8::bigint,
          'while all eight rows are still in the base table -- the views filter, '
          'they do not delete');

-- ---------------------------------------------------------------------------
-- 8-11. v_prices_base_currency: conversion at each price's OWN effective
-- date (FR-013), and exclusion when no rate is effective (research R5).
-- ---------------------------------------------------------------------------
-- Two rates for USD and the base anchor. The tenant's base is SAR, so the
-- SAR row must be exactly 1 or tg_fx_rates_base_is_one refuses it.
insert into public.fx_rates (tenant_id, currency, rate_to_base, valid_from, method)
  values (:'acme', 'SAR', 1,    '2026-01-01', 'manual'),
         (:'acme', 'USD', 3.75, '2026-01-01', 'manual'),
         (:'acme', 'USD', 4.00, '2026-06-01', 'manual');

select is((select rate from public.v_prices_base_currency where amount = 10),
          3.75::numeric,
          'a price dated 2026-03-01 converts at the rate effective THEN, not the latest');
select is((select base_amount from public.v_prices_base_currency where amount = 10),
          37.50::numeric,
          'and base_amount is amount * that rate');

-- A second approved price after the rate change, to show the two prices use
-- different rates in the same view -- which is what SC-006 asks for.
insert into public.prices (tenant_id, product_id, amount, currency, effective_from, method)
  values (:'acme', :'live_prod', 11, 'USD', '2026-07-01', 'manual');
update public.prices set review_state = 'approved' where amount = 11;
select is((select rate from public.v_prices_base_currency where amount = 11),
          4.00::numeric,
          'a price after the change converts at the new rate, in the same view (SC-006)');

-- A price in a currency with no rate at all is EXCLUDED, not zeroed: zeroing
-- would be silently wrong money, and spec 010 counts this difference as its
-- unconvertible-prices figure.
insert into public.prices (tenant_id, product_id, amount, currency, effective_from, method)
  values (:'acme', :'live_prod', 99, 'EUR', '2026-03-01', 'manual');
update public.prices set review_state = 'approved' where amount = 99;
select is((select count(*) from public.v_prices_base_currency where amount = 99),
          0::bigint,
          'a price with no effective rate is excluded from the converted view, not zeroed');

-- ---------------------------------------------------------------------------
-- 12. a price dated BEFORE the earliest rate is excluded too: the lookup is
-- open-ended forward, never backward.
-- ---------------------------------------------------------------------------
insert into public.prices (tenant_id, product_id, amount, currency, effective_from, method)
  values (:'acme', :'live_prod', 12, 'USD', '2025-12-01', 'manual');
update public.prices set review_state = 'approved' where amount = 12;
select is((select count(*) from public.v_prices_base_currency where amount = 12),
          0::bigint,
          'a price predating every rate is excluded -- the lookup never reaches forward in time');

-- ---------------------------------------------------------------------------
-- 13. every approved view is security_invoker. A security_definer view here
-- would read as its owner and hand every tenant's approved rows to anyone
-- holding the SELECT grant -- a tenant-isolation hole in the shape of a
-- convenience.
-- ---------------------------------------------------------------------------
select is((select count(*) from pg_class c
             join pg_namespace n on n.oid = c.relnamespace
            where n.nspname = 'public' and c.relkind = 'v'
              and c.relname like 'v_%'
              and not coalesce((select option_value = 'true'
                                  from pg_options_to_table(c.reloptions)
                                 where option_name = 'security_invoker'), false)),
          0::bigint,
          'every v_* view is security_invoker, so isolation comes from the base '
          'tables'' policies in the caller''s own session');

select * from finish();
rollback;
