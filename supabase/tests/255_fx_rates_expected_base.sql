-- pgTAP: 0055 — every fx_rates write by a client role names the base currency
-- it expects (spec 004 data-model.md §4.12; contracts/http-api.md §FX rates).
-- No base named -> P0024 (expected_base_currency_required); a stale base ->
-- P0023 (base_currency_moved). Bound: authenticated (API + PostgREST) and
-- Not bound: the table owner, and the tenant-delete cascade.

begin;
select plan(20);

select tests.create_user('own@fxb.example') as owner \gset
select tests.create_user('view@fxb.example') as viewer \gset
select tests.create_tenant('fxb-acme', 'active') as acme \gset
select tests.join(:'acme', :'owner', 'owner');
select tests.join(:'acme', :'viewer', 'viewer');
select base_currency as base from public.tenants where id = :'acme' \gset

-- ---------------------------------------------------------------------------
-- 1-2. the trigger exists, fires last among the BEFORE guards
-- ---------------------------------------------------------------------------
select has_trigger('public', 'fx_rates', 'tg_fx_rates_zz_expected_base',
  'fx_rates carries the expected-base trigger');
select has_trigger('public', 'tenants', 'tg_tenants_base_currency_lock',
  'a base-currency change takes the same FX lock');

select tests.authenticate_as('own@fxb.example');

-- ---------------------------------------------------------------------------
-- 3-5. INSERT: none named, stale, current
-- ---------------------------------------------------------------------------
select throws_ok(
  format($$insert into public.fx_rates (tenant_id, currency, rate_to_base, valid_from, method)
          values (%L, 'EUR', 4.1, current_date, 'manual')$$, :'acme'),
  'P0024'::char(5), NULL::text,
  'an insert naming no base is refused (expected_base_currency_required)');

select set_config('app.expected_base_currency', 'ZZZ', true) as _ \gset
select throws_ok(
  format($$insert into public.fx_rates (tenant_id, currency, rate_to_base, valid_from, method)
          values (%L, 'EUR', 4.1, current_date, 'manual')$$, :'acme'),
  'P0023'::char(5), NULL::text,
  'an insert naming a stale base is refused (base_currency_moved)');

select set_config('app.expected_base_currency', lower(:'base'), true) as _ \gset
select lives_ok(
  format($$insert into public.fx_rates (tenant_id, currency, rate_to_base, valid_from, method)
          values (%L, 'EUR', 4.1, current_date, 'manual')$$, :'acme'),
  'an insert naming the current base (any case) is accepted');
select id as eur from public.fx_rates where tenant_id = :'acme' and currency = 'EUR' \gset

-- ---------------------------------------------------------------------------
-- 6-8. UPDATE and DELETE are bound the same way
-- ---------------------------------------------------------------------------
select set_config('app.expected_base_currency', '', true) as _ \gset
select throws_ok(
  format($$update public.fx_rates set rate_to_base = 4.2 where id = %L$$, :'eur'),
  'P0024'::char(5), NULL::text, 'an update naming no base is refused');
select throws_ok(
  format($$delete from public.fx_rates where id = %L$$, :'eur'),
  'P0024'::char(5), NULL::text, 'a delete naming no base is refused');
select is((select count(*) from public.fx_rates where id = :'eur'), 1::bigint,
  'the refused delete removed nothing');

-- ---------------------------------------------------------------------------
-- 9-10. the PostgREST path: X-Expected-Base-Currency via request.headers
-- ---------------------------------------------------------------------------
select set_config('request.headers', json_build_object('x-expected-base-currency', 'ZZZ')::text, true) as _ \gset
select throws_ok(
  format($$update public.fx_rates set rate_to_base = 4.2 where id = %L$$, :'eur'),
  'P0023'::char(5), NULL::text, 'a stale base in the request header is refused');
select set_config('request.headers', json_build_object('x-expected-base-currency', :'base')::text, true) as _ \gset
select lives_ok(
  format($$update public.fx_rates set rate_to_base = 4.2 where id = %L$$, :'eur'),
  'the current base in the request header is accepted');
select set_config('request.headers', '', true) as _ \gset

-- ---------------------------------------------------------------------------
-- 11. a non-writer still gets RLS's own refusal, not the base check's
-- ---------------------------------------------------------------------------
select tests.authenticate_as('view@fxb.example');
select throws_ok(
  format($$insert into public.fx_rates (tenant_id, currency, rate_to_base, valid_from, method)
          values (%L, 'GBP', 4.7, current_date, 'manual')$$, :'acme'),
  '42501'::char(5), NULL::text,
  'a viewer is refused by RLS (42501), whatever base it names');

-- ---------------------------------------------------------------------------
-- 17-18. the advisory lock is taken BEFORE any target row is locked (a
--        statement-level trigger), and a multi-row update still works
-- ---------------------------------------------------------------------------
select has_trigger('public', 'fx_rates', 'tg_fx_rates_aa_lock_first',
  'fx_rates takes the tenant FX lock at statement level, before row locks');
-- As the OWNER (the viewer from 11 is still signed in, and RLS would filter
-- the update to zero rows -- a no-op lives_ok would prove nothing), over two
-- rates, asserting both actually changed.
select tests.authenticate_as('own@fxb.example');
select set_config('app.expected_base_currency', :'base', true) as _ \gset
insert into public.fx_rates (tenant_id, currency, rate_to_base, valid_from, method)
  values (:'acme', 'JPY', 0.025, current_date, 'manual');
update public.fx_rates set source_locator = 'bulk' where tenant_id = :'acme';
select is(
  (select count(*) from public.fx_rates
    where tenant_id = :'acme' and source_locator = 'bulk'),
  2::bigint,
  'a multi-row update under the lock changes both rates');

-- ---------------------------------------------------------------------------
-- 19-20. the base-row anchor is re-checked AFTER the lock, against the same
--        base: with 0020's unlocked check switched off (this transaction
--        only), the post-lock check refuses a non-1 base rate on its own
-- ---------------------------------------------------------------------------
reset role;
alter table public.fx_rates disable trigger tg_fx_rates_base_is_one;
select tests.authenticate_as('own@fxb.example');
select set_config('app.expected_base_currency', :'base', true) as _ \gset
select throws_ok(
  format($$insert into public.fx_rates (tenant_id, currency, rate_to_base, valid_from, method)
          values (%L, %L, 2, current_date, 'manual')$$, :'acme', :'base'),
  '23514'::char(5), NULL::text,
  'a base-currency rate other than 1 is refused after the lock');
select lives_ok(
  format($$insert into public.fx_rates (tenant_id, currency, rate_to_base, valid_from, method)
          values (%L, %L, 1, current_date, 'manual')$$, :'acme', :'base'),
  'a base-currency rate of exactly 1 is accepted');
reset role;
alter table public.fx_rates enable trigger tg_fx_rates_base_is_one;
select tests.authenticate_as('own@fxb.example');

-- ---------------------------------------------------------------------------
-- 12. service_role holds no write grant on fx_rates at all (0020), so the
--     client roles that can write a rate are exactly the bound ones
-- ---------------------------------------------------------------------------
reset role;
set local role service_role;
select set_config('app.expected_base_currency', :'base', true) as _ \gset
select throws_ok(
  format($$insert into public.fx_rates (tenant_id, currency, rate_to_base, valid_from, method)
          values (%L, 'GBP', 4.7, current_date, 'manual')$$, :'acme'),
  '42501'::char(5), NULL::text, 'service_role cannot write a rate');

-- ---------------------------------------------------------------------------
-- 13. a base change moves the answer: the old base is now stale
-- ---------------------------------------------------------------------------
reset role;
select set_config('app.expected_base_currency', '', true) as _ \gset
delete from public.fx_rates where tenant_id = :'acme';
update public.tenants set base_currency = 'KWD' where id = :'acme';
select tests.authenticate_as('own@fxb.example');
select set_config('app.expected_base_currency', :'base', true) as _ \gset
select throws_ok(
  format($$insert into public.fx_rates (tenant_id, currency, rate_to_base, valid_from, method)
          values (%L, 'EUR', 4.1, current_date, 'manual')$$, :'acme'),
  'P0023'::char(5), NULL::text,
  'after a base change, a write naming the old base is refused');

-- ---------------------------------------------------------------------------
-- 14. the owner role (migrations, seed, operator SQL) is not bound
-- ---------------------------------------------------------------------------
reset role;
select set_config('app.expected_base_currency', '', true) as _ \gset
select lives_ok(
  format($$insert into public.fx_rates (tenant_id, currency, rate_to_base, valid_from, method)
          values (%L, 'EUR', 0.33, current_date, 'manual')$$, :'acme'),
  'the table owner writes without naming a base');

-- ---------------------------------------------------------------------------
-- 15-16. the tenant-delete cascade is exempt (FR-050)
-- ---------------------------------------------------------------------------
select lives_ok(
  format($$delete from public.tenants where id = %L$$, :'acme'),
  'a tenant holding rates can be deleted (the cascade names no base)');
select is((select count(*) from public.fx_rates where tenant_id = :'acme'), 0::bigint,
  'its rates went with it');

select * from finish();
rollback;
