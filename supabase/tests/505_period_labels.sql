-- pgTAP: period labels -- spec 015 T005, research R2, data-model.md §8.
--
-- `app.period_label_range` is the single definition of what a period label is
-- (`YYYY`, `YYYY-Q1..4`, `YYYY-01..12`), and a trigger on market_share
-- validates NEW or CHANGED values only. `revenue` is parked (D68, A35) and
-- carries no such trigger: it stays as spec 004 made it. A trigger rather than a CHECK
-- is the point: an old row whose label does not fit must still move through
-- review, because rewriting old values would be guessing.

begin;
select plan(19);

select tests.create_user('own@pl.example') as owner \gset
select tests.create_tenant('pl-acme') as acme \gset
select tests.join(:'acme', :'owner', 'owner');

select tests.act_as_operator();
insert into public.companies (tenant_id, kind, name, method)
  values (:'acme', 'own', 'PL Co', 'manual');
select id as company from public.companies where tenant_id = :'acme' \gset
insert into public.products (tenant_id, company_id, sku, name, method)
  values (:'acme', :'company', 'PL-1', 'PL Product', 'manual');
select id as product from public.products where tenant_id = :'acme' \gset

-- ---------------------------------------------------------------------------
-- 1-3. the three label shapes are accepted on market_share
-- ---------------------------------------------------------------------------
select lives_ok(
  format($$insert into public.market_share (tenant_id, value, period, subject_company_id, method)
          values (%L, 0.1, '2026', %L, 'manual')$$, :'acme', :'company'),
  'a year label is accepted on market_share');
select lives_ok(
  format($$insert into public.market_share (tenant_id, value, period, subject_company_id, method)
          values (%L, 0.1, '2026-Q1', %L, 'manual')$$, :'acme', :'company'),
  'a quarter label is accepted on market_share');
select lives_ok(
  format($$insert into public.market_share (tenant_id, value, period, subject_company_id, method)
          values (%L, 0.1, '2026-01', %L, 'manual')$$, :'acme', :'company'),
  'a month label is accepted on market_share');
-- ---------------------------------------------------------------------------
-- 4-7. anything else is refused, by the named 23514
-- ---------------------------------------------------------------------------
select throws_ok(
  format($$insert into public.market_share (tenant_id, value, period, subject_company_id, method)
          values (%L, 0.1, 'Q1 2027', %L, 'manual')$$, :'acme', :'company'),
  '23514', null, 'a free-text period is refused on market_share (V4)');
select throws_ok(
  format($$insert into public.market_share (tenant_id, value, period, subject_company_id, method)
          values (%L, 0.1, '2026-13', %L, 'manual')$$, :'acme', :'company'),
  '23514', null, 'a thirteenth month is refused on market_share');
select throws_ok(
  format($$insert into public.market_share (tenant_id, value, period, subject_company_id, method)
          values (%L, 0.1, '2026-Q5', %L, 'manual')$$, :'acme', :'company'),
  '23514', null, 'a fifth quarter is refused on market_share');
select throws_ok(
  format($$insert into public.market_share (tenant_id, value, period, subject_company_id, method)
          values (%L, 0.1, '2026-1', %L, 'manual')$$, :'acme', :'company'),
  '23514', null, 'an unpadded month is refused on market_share');

-- ---------------------------------------------------------------------------
-- 8-9. the parked table is left exactly as spec 004 made it (T089)
-- ---------------------------------------------------------------------------
select lives_ok(
  format($$insert into public.revenue (tenant_id, product_id, amount, currency, period, method)
          values (%L, %L, 1, 'SAR', 'Q1 2027', 'manual')$$, :'acme', :'product'),
  'the parked revenue table still takes free text as its period');
select results_eq(
  $$select tgrelid::regclass::text from pg_catalog.pg_trigger
     where tgfoid = 'app.tg_period_label_valid()'::regprocedure and not tgisinternal$$,
  $$values ('market_share')$$,
  'only market_share carries the period-label trigger');

-- ---------------------------------------------------------------------------
-- 10-16. app.period_label_range: the date range, or null for non-labels
-- ---------------------------------------------------------------------------
select is(app.period_label_range('2026'), '[2026-01-01,2027-01-01)'::daterange,
          'a year label spans the calendar year');
select is(app.period_label_range('2026-Q2'), '[2026-04-01,2026-07-01)'::daterange,
          'a quarter label spans its three months');
select is(app.period_label_range('2026-12'), '[2026-12-01,2027-01-01)'::daterange,
          'a month label spans its month');
select is(app.period_label_range('Q1 2027'), null::daterange,
          'text that is not a label has no range');

-- Review finding: year 0000 is not a label. It must be answered as null (and
-- refused by the trigger's named 23514), never by a date-construction crash.
select is(app.period_label_range('0000'), null::daterange,
          'year 0000 has no range');
select is(app.period_label_range('0000-Q1'), null::daterange,
          'nor does quarter 0000-Q1');
select is(app.period_label_range('0000-01'), null::daterange,
          'nor month 0000-01');
select throws_ok(
  format($$insert into public.market_share (tenant_id, value, period, subject_company_id, method)
          values (%L, 0.1, '0000', %L, 'manual')$$, :'acme', :'company'),
  '23514', '0000 is not a period label (YYYY, YYYY-Qn or YYYY-MM)',
  'and the trigger refuses it with its named 23514');

-- ---------------------------------------------------------------------------
-- 18-19. an unchanged old value still moves through review; a change to it is
-- checked.
-- ---------------------------------------------------------------------------
-- A legacy row is simulated by disabling the guard for one insert -- exactly
-- the state the migration left existing rows in: the value is stored and no
-- one rewrites it.
select tests.act_as_operator();
alter table public.market_share disable trigger tg_market_share_period_label_valid;
insert into public.market_share (tenant_id, value, period, subject_company_id, method)
  values (:'acme', 0.2, 'Q1 2027', :'company', 'manual');
alter table public.market_share enable trigger tg_market_share_period_label_valid;

select lives_ok(
  format($$update public.market_share set review_state = 'submitted'
           where tenant_id = %L and period = 'Q1 2027'$$, :'acme'),
  'an unchanged old label still moves through review');
select throws_ok(
  format($$update public.market_share set period = 'Q1 2028'
           where tenant_id = %L and period = 'Q1 2027'$$, :'acme'),
  '23514', null, 'but CHANGING it to another non-label is refused');

select * from finish();
rollback;
