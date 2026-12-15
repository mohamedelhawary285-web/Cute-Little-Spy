-- pgTAP: fx_rates — T013/T014. RLS, immutability, the
-- (tenant_id, currency, valid_from) uniqueness, the rate bounds, and the
-- base-currency anchor (a row whose currency = tenants.base_currency must
-- carry rate_to_base = 1), from both sides: an fx_rates write, and a
-- tenants.base_currency change that would stand a rate on its head.
-- Fields per data-model.md §4.12.

begin;
select plan(17);

select tests.create_user('own@mdf.example') as owner \gset
select tests.create_tenant('mdf-acme', 'active') as acme \gset
select tests.join(:'acme', :'owner', 'owner');
select tests.authenticate_as('own@mdf.example');
select base_currency as base from public.tenants where id = :'acme' \gset
-- 0055: an fx_rates write by a client role names the base it expects.
select set_config('app.expected_base_currency', :'base', true) as _ \gset

-- ---------------------------------------------------------------------------
-- 1. four conventions-named policies
-- ---------------------------------------------------------------------------
select is((select count(*) from pg_policies
            where schemaname = 'public' and tablename = 'fx_rates'
              and policyname in ('fx_rates_select','fx_rates_insert',
                                 'fx_rates_update','fx_rates_delete')
              and roles = array['authenticated']::name[]),
          4::bigint,
          'fx_rates carries exactly four conventions-named policies');

-- ---------------------------------------------------------------------------
-- 2-6. the uniqueness and the value bounds
-- ---------------------------------------------------------------------------
select lives_ok(
  format($$insert into public.fx_rates (tenant_id, currency, rate_to_base, valid_from, method)
          values (%L, 'USD', 3.75, current_date, 'manual')$$, :'acme'),
  'a rate for a non-base currency is created');
select throws_ok(
  format($$insert into public.fx_rates (tenant_id, currency, rate_to_base, valid_from, method)
          values (%L, 'USD', 3.80, current_date, 'manual')$$, :'acme'),
  '23505'::char(5), NULL::text,
  'a second rate for the same (tenant, currency, valid_from) is refused (duplicate_fx_rate)'::text);
select throws_ok(
  format($$insert into public.fx_rates (tenant_id, currency, rate_to_base, valid_from, method)
          values (%L, 'usd', 3.75, current_date, 'manual')$$, :'acme'),
  '23514'::char(5), NULL::text,
  'currency must match ^[A-Z]{3}$');
select throws_ok(
  format($$insert into public.fx_rates (tenant_id, currency, rate_to_base, valid_from, method)
          values (%L, 'EUR', 0, current_date, 'manual')$$, :'acme'),
  '23514'::char(5), NULL::text,
  'rate_to_base = 0 is refused (positive and finite)');
select throws_ok(
  format($$insert into public.fx_rates (tenant_id, currency, rate_to_base, valid_from, method)
          values (%L, 'EUR', 'Infinity', current_date, 'manual')$$, :'acme'),
  '23514'::char(5), NULL::text,
  'an infinite rate is refused (numeric accepts Infinity; the bound is what rejects it)');

-- ---------------------------------------------------------------------------
-- 7. the base-currency anchor: rate_to_base = 1, enforced by the trigger
-- ---------------------------------------------------------------------------
select throws_ok(
  format($$insert into public.fx_rates (tenant_id, currency, rate_to_base, valid_from, method)
          values (%L, %L, 2.0, current_date, 'manual')$$, :'acme', :'base'),
  '23514'::char(5), NULL::text,
  'the base-currency row must carry rate_to_base = 1 (tg_fx_rates_base_is_one)');
select lives_ok(
  format($$insert into public.fx_rates (tenant_id, currency, rate_to_base, valid_from, method)
          values (%L, %L, 1, current_date, 'manual')$$, :'acme', :'base'),
  'the base-currency row at exactly 1 is accepted');

-- ---------------------------------------------------------------------------
-- 8-10. the inverse anchor: a base_currency change cannot strand a bad rate.
-- USD sits at 3.75 from test 2 and the base row at 1 from test 7, which is the
-- whole setup. SET CONSTRAINTS ALL IMMEDIATE makes the deferred constraint fire
-- at end of statement, so the refusal happens inside throws_ok and rolls back
-- with its own queued event -- a savepoint here would also roll back pgTAP's
-- recorded results.
-- ---------------------------------------------------------------------------
set constraints all immediate;
select throws_ok(
  format($$update public.tenants set base_currency = 'USD' where id = %L$$, :'acme'),
  '23514'::char(5), NULL::text,
  'switching base_currency onto a currency whose rate is not 1 is refused (tg_tenants_base_currency_fx_consistent)'::text);
select lives_ok(
  format($$update public.tenants set base_currency = 'EUR' where id = %L$$, :'acme'),
  'switching base_currency to a currency with no fx_rates row is accepted');
select is((select count(*) from pg_constraint
            where conname = 'tg_tenants_base_currency_fx_consistent'
              and condeferrable and condeferred),
          1::bigint,
          'the guard is deferrable initially deferred, so a coordinated re-base may order its statements either way');

-- Restore the base so the rest of the file reads as written: with base = EUR a
-- later EUR insert would trip the base-is-one trigger (a BEFORE trigger, which
-- runs ahead of the NOT NULL check) and raise 23514 where test 11 expects
-- 23502. The SAR row is still at 1, so the restore itself passes.
update public.tenants set base_currency = :'base' where id = :'acme';
set constraints all deferred;

-- ---------------------------------------------------------------------------
-- 11-14. required field, immutability, provenance guard
-- ---------------------------------------------------------------------------
select throws_ok(
  format($$insert into public.fx_rates (tenant_id, currency, rate_to_base, method)
          values (%L, 'EUR', 0.92, 'manual')$$, :'acme'),
  '23502'::char(5), NULL::text,
  'valid_from is required');
select tests.create_user('rival@mdf.example') as rival \gset
select tests.create_tenant('mdf-other', 'active') as other \gset
select tests.join(:'other', :'rival', 'owner');
select throws_ok(
  format($$update public.fx_rates set tenant_id = %L where tenant_id = %L$$, :'other', :'acme'),
  '42501'::char(5), NULL::text,
  'fx_rates.tenant_id is immutable');
select throws_ok(
  format($$insert into public.fx_rates (tenant_id, currency, rate_to_base, valid_from, method)
          values (%L, 'EUR', 0.92, current_date, 'ai')$$, :'acme'),
  'P0010'::char(5), NULL::text,
  'fx_rates.method=''ai'' is refused until spec 006 (P0010)');

-- ---------------------------------------------------------------------------
-- 15-17. a Viewer's update matches no row
-- ---------------------------------------------------------------------------
select tests.create_user('view@mdf.example') as viewer \gset
select tests.join(:'acme', :'viewer', 'viewer');
select tests.authenticate_as('view@mdf.example');
select lives_ok(
  format($$update public.fx_rates set rate_to_base = 2 where tenant_id = %L$$, :'acme'),
  'a Viewer''s fx_rates update matches no row');
select is((select count(*) from public.fx_rates where tenant_id = :'acme' and rate_to_base = 2),
          0::bigint,
          'and no rate was changed');

-- Back as the owner (audit_log_select is owner-or-admin; a Viewer sees no
-- audit rows at all) to read the trail. Two inserts were audited — the USD
-- rate and the base-currency row; every other statement in this file was
-- refused before it could commit anything.
select tests.authenticate_as('own@mdf.example');
select is((select count(*) from public.audit_log
            where tenant_id = :'acme' and action like 'market_data.%'
              and entity_type = 'fx_rates'),
          2::bigint,
          'exactly two audited writes (the two accepted inserts), none from the Viewer');

select * from finish();
rollback;
