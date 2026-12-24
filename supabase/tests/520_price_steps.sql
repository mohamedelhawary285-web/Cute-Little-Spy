-- pgTAP: the current price of a product, the one before it and the change --
-- spec 015 T095, US12, FR-062 to FR-066 (migration 0063).
--
-- Dates are relative to the tenant's own today, never to a fixed day, so no
-- case here expires.

begin;
select plan(43);

select tests.create_tenant('ps-acme', 'active') as t \gset
select tests.create_tenant('ps-other', 'active') as other \gset
select tests.create_tenant('ps-east', 'active') as east \gset
select tests.create_tenant('ps-west', 'active') as west \gset
select tests.create_user('an@ps.example') as an \gset
select tests.create_user('vi@ps.example') as vi \gset
select tests.create_user('ot@ps.example') as ot \gset
select tests.join(:'t', :'an', 'analyst');
select tests.join(:'t', :'vi', 'viewer');
select tests.join(:'east', :'an', 'analyst');
select tests.join(:'west', :'an', 'analyst');
select tests.join(:'other', :'ot', 'owner');
-- 26 hours apart, so their dates always differ.
update public.tenants set timezone = 'Pacific/Kiritimati' where id = :'east';
update public.tenants set timezone = 'Etc/GMT+12' where id = :'west';

insert into public.companies (tenant_id, kind, name, country, method, review_state)
  values (:'t', 'competitor', 'Steps', 'SA', 'manual', 'approved') returning id as c \gset
insert into public.companies (tenant_id, kind, name, country, method, review_state, archived_at)
  values (:'t', 'competitor', 'Gone', 'SA', 'manual', 'approved', now()) returning id as c_arch \gset

create function pg_temp.product(p_tenant uuid, p_company uuid, p_sku text) returns uuid
language sql as $$
  insert into public.products (tenant_id, company_id, name, sku, method, review_state)
  values (p_tenant, p_company, p_sku, p_sku, 'manual', 'approved') returning id $$;
create function pg_temp.price(p_tenant uuid, p_product uuid, p_amount numeric, p_day date,
                              p_currency text default 'SAR', p_state text default 'approved',
                              p_recorded timestamptz default now()) returns uuid
language sql as $$
  insert into public.prices (tenant_id, product_id, amount, currency, effective_from,
                             method, review_state, created_at)
  values (p_tenant, p_product, p_amount, p_currency, p_day, 'manual',
          p_state::app.review_state, p_recorded) returning id $$;

select (now() at time zone timezone)::date as today from public.tenants where id = :'t' \gset

-- ---------------------------------------------------------------------------
-- 1-8. shape and grants
-- ---------------------------------------------------------------------------
select enum_has_labels('app', 'price_source_kind',
  array['store_visit','website','campaign','flyer','other'],
  'a price can say where it was seen');
select col_type_is('public', 'prices', 'source_kind', 'app.price_source_kind',
  'the price carries it');
select col_is_null('public', 'prices', 'source_kind', 'and older prices may leave it empty');
select ok(has_column_privilege('authenticated', 'public.prices', 'source_kind', 'INSERT')
      and has_column_privilege('authenticated', 'public.prices', 'source_kind', 'UPDATE'),
  'an editor may write it');
select ok((select 'security_invoker=true' = any (reloptions) from pg_catalog.pg_class
            where oid = 'public.v_approved_price_steps'::regclass)
      and (select 'security_invoker=true' = any (reloptions) from pg_catalog.pg_class
            where oid = 'public.v_approved_prices'::regclass),
  'both price views run with the rights of the person reading');
select ok(not has_table_privilege('anon', 'public.v_approved_price_steps', 'SELECT'),
  'a visitor cannot read the price steps');
select ok(has_table_privilege('authenticated', 'public.v_approved_price_steps', 'SELECT')
      and not has_table_privilege('authenticated', 'public.v_approved_price_steps',
                                  'INSERT, UPDATE, DELETE'),
  'a signed-in user can read them and not write them');
select ok(not has_function_privilege('anon', 'app.tenant_today(uuid)', 'EXECUTE')
      and has_function_privilege('authenticated', 'app.tenant_today(uuid)', 'EXECUTE'),
  'only a signed-in user can ask for a tenant''s today');

-- ---------------------------------------------------------------------------
-- 9-12. today, in the tenant's own timezone
-- ---------------------------------------------------------------------------
insert into public.companies (tenant_id, kind, name, country, method, review_state)
  values (:'east', 'competitor', 'East', 'SA', 'manual', 'approved') returning id as c_e \gset
insert into public.companies (tenant_id, kind, name, country, method, review_state)
  values (:'west', 'competitor', 'West', 'SA', 'manual', 'approved') returning id as c_w \gset
select pg_temp.product(:'east', :'c_e', 'E') as p_e \gset
select pg_temp.product(:'west', :'c_w', 'W') as p_w \gset
select (now() at time zone 'Pacific/Kiritimati')::date as east_day \gset
select pg_temp.price(:'east', :'p_e', 5, :'east_day');
select pg_temp.price(:'west', :'p_w', 5, :'east_day');

select tests.authenticate_as('an@ps.example');
select is(app.tenant_today(:'east'), :'east_day'::date, 'today is the date in the tenant''s timezone');
select ok(app.tenant_today(:'west') < app.tenant_today(:'east'), 'and differs between two tenants');
select results_eq(
  format($$select is_current from public.v_approved_price_steps where product_id in (%L, %L)
            order by tenant_id = %L desc$$, :'p_e', :'p_w', :'east'),
  $$values (true), (false)$$,
  'a price that starts today there has not started where it is still yesterday');
select is(app.tenant_today(:'other'), null::date, 'another customer''s today is not told');
select tests.act_as_operator();

-- ---------------------------------------------------------------------------
-- 13-19. steps, a future price, and one start date twice
-- ---------------------------------------------------------------------------
select pg_temp.product(:'t', :'c', 'STEP') as p \gset
select pg_temp.price(:'t', :'p', 39.00, :'today'::date - 60);
select pg_temp.price(:'t', :'p', 44.00, :'today'::date - 10) as p44 \gset
select tests.authenticate_as('an@ps.example');
select results_eq(
  format($$select amount, previous_amount, previous_currency::text, change, change_pct, is_current
             from public.v_approved_price_steps where product_id = %L
            order by effective_from desc$$, :'p'),
  $$values (44.00, 39.00, 'SAR', 5.00, 12.8, true),
           (39.00, null::numeric, null::text, null::numeric, null::numeric, false)$$,
  'SAR 39 then SAR 44: the newer is current, up 5.00 and 12.8%');
select is((select company_id from public.v_approved_price_steps where id = :'p44'), :'c'::uuid,
  'a step names its company');
select tests.act_as_operator();

select pg_temp.price(:'t', :'p', 50.00, :'today'::date + 30) as p50 \gset
select tests.authenticate_as('an@ps.example');
select results_eq(
  format($$select amount, change, is_current from public.v_approved_price_steps
            where product_id = %L order by effective_from desc$$, :'p'),
  $$values (50.00, 6.00, false), (44.00, 5.00, true), (39.00, null::numeric, false)$$,
  'a price that starts later is in the history and is not the current one');
select tests.act_as_operator();

select pg_temp.product(:'t', :'c', 'TODAY') as p_today \gset
select pg_temp.price(:'t', :'p_today', 10, :'today'::date);
select is((select is_current from public.v_approved_price_steps where product_id = :'p_today'), true,
  'a price that starts today is current today');

select pg_temp.product(:'t', :'c', 'TIE') as p_tie \gset
select pg_temp.price(:'t', :'p_tie', 20, :'today'::date - 5, p_recorded => now() - interval '1 hour');
select pg_temp.price(:'t', :'p_tie', 21, :'today'::date - 5, p_recorded => now() - interval '3 hours');
select results_eq(
  format($$select amount, previous_amount, is_current from public.v_approved_price_steps
            where product_id = %L order by created_at desc$$, :'p_tie'),
  $$values (20::numeric, 21::numeric, true), (21::numeric, null::numeric, false)$$,
  'of two prices with one start date, the one recorded last is current');
select is((select count(*) from (
             select product_id from public.v_approved_price_steps
              where tenant_id = :'t' and is_current
              group by product_id having count(*) > 1) d), 0::bigint,
  'no product has two current prices');

-- Recorded in the same instant as well: still one, and always the same one.
select pg_temp.product(:'t', :'c', 'SAME') as p_same \gset
select pg_temp.price(:'t', :'p_same', 1, :'today'::date - 5);
select pg_temp.price(:'t', :'p_same', 2, :'today'::date - 5);
select results_eq(
  format($$select id from public.v_approved_price_steps where product_id = %L and is_current$$, :'p_same'),
  format($$select id from public.prices where product_id = %L order by id desc limit 1$$, :'p_same'),
  'two prices recorded in one instant still give exactly one current price');

-- ---------------------------------------------------------------------------
-- 20-26. when no change can be calculated
-- ---------------------------------------------------------------------------
select pg_temp.product(:'t', :'c', 'FX') as p_fx \gset
select pg_temp.price(:'t', :'p_fx', 10, :'today'::date - 30, 'USD');
select pg_temp.price(:'t', :'p_fx', 40, :'today'::date - 20, 'SAR');
select pg_temp.price(:'t', :'p_fx', 42, :'today'::date - 10, 'SAR');
select results_eq(
  format($$select amount, currency::text, previous_amount, previous_currency::text, change, change_pct
             from public.v_approved_price_steps where product_id = %L order by effective_from$$, :'p_fx'),
  $$values (10::numeric, 'USD', null::numeric, null::text, null::numeric, null::numeric),
           (40, 'SAR', 10, 'USD', null, null),
           (42, 'SAR', 40, 'SAR', 2, 5.0)$$,
  'across two currencies both amounts are kept and no change is calculated');

select pg_temp.product(:'t', :'c', 'ZERO') as p_zero \gset
select pg_temp.price(:'t', :'p_zero', 0, :'today'::date - 20);
select pg_temp.price(:'t', :'p_zero', 7, :'today'::date - 10);
select results_eq(
  format($$select change, change_pct from public.v_approved_price_steps
            where product_id = %L and is_current$$, :'p_zero'),
  $$values (7::numeric, null::numeric)$$,
  'after a price of 0 the amount changes and there is no percentage');

select pg_temp.product(:'t', :'c', 'FLAT') as p_flat \gset
select pg_temp.price(:'t', :'p_flat', 7, :'today'::date - 20);
select pg_temp.price(:'t', :'p_flat', 7, :'today'::date - 10);
select results_eq(
  format($$select change, change_pct from public.v_approved_price_steps
            where product_id = %L and is_current$$, :'p_flat'),
  $$values (0::numeric, 0.0)$$, 'the same price again is a change of 0, not a missing one');

select pg_temp.product(:'t', :'c', 'DOWN') as p_down \gset
select pg_temp.price(:'t', :'p_down', 31, :'today'::date - 20);
select pg_temp.price(:'t', :'p_down', 28, :'today'::date - 10);
select results_eq(
  format($$select change, change_pct from public.v_approved_price_steps
            where product_id = %L and is_current$$, :'p_down'),
  $$values (-3::numeric, -9.7)$$, 'a fall is negative');

select pg_temp.product(:'t', :'c', 'NONE') as p_none \gset
select is_empty(
  format($$select 1 from public.v_approved_price_steps where product_id = %L$$, :'p_none'),
  'a product with no price has no step, and never a zero');

insert into public.prices (tenant_id, product_id, amount, currency, effective_from, method,
                           review_state, source_kind, source_locator)
  values (:'t', :'p_none', 3, 'SAR', :'today', 'manual', 'approved', 'store_visit', 'Olaya');
select results_eq(
  format($$select source_kind::text, source_locator from public.v_approved_price_steps
            where product_id = %L$$, :'p_none'),
  $$values ('store_visit', 'Olaya')$$, 'a step says where the price was seen');
select results_eq(
  format($$select source_kind::text from public.v_approved_prices where product_id = %L$$, :'p_none'),
  $$values ('store_visit')$$, 'and so does the approved price itself');

-- ---------------------------------------------------------------------------
-- 27-36. approved only, for every state
-- ---------------------------------------------------------------------------
select pg_temp.product(:'t', :'c', 'STATES') as p_st \gset
select pg_temp.price(:'t', :'p_st', 100, :'today'::date - 90) as p100 \gset
select is((select count(*) from public.v_approved_price_steps where product_id = :'p_st'), 1::bigint,
  'one approved price is one step');
select pg_temp.price(:'t', :'p_st', 200, :'today'::date - 1, 'SAR', s)
  from unnest(array['draft','submitted','under_review','correction_requested',
                    'resubmitted','rejected']) s;
select tests.authenticate_as('an@ps.example');
select is((select count(*) from public.prices where product_id = :'p_st' and review_state = s::app.review_state),
          1::bigint, 'an editor can see the ' || s || ' price')
  from unnest(array['draft','submitted','under_review','correction_requested',
                    'resubmitted','rejected']) s;
select results_eq(
  format($$select amount, previous_amount, is_current from public.v_approved_price_steps
            where product_id = %L$$, :'p_st'),
  $$values (100::numeric, null::numeric, true)$$,
  'and none of the six is a step, a current price or a previous one');
select tests.act_as_operator();

-- A current price that loses its approval gives way to the one before it.
update public.prices set review_state = 'under_review' where id = :'p44';
select results_eq(
  format($$select amount, is_current from public.v_approved_price_steps
            where product_id = %L order by effective_from desc$$, :'p'),
  $$values (50.00, false), (39.00, true)$$,
  'when the current price loses its approval, the one before it is current again');
select is((select previous_amount from public.v_approved_price_steps where id = :'p50'), 39.00,
  'and the next one now follows that one');

-- ---------------------------------------------------------------------------
-- 37-43. archived, other roles, other customers
-- ---------------------------------------------------------------------------
select pg_temp.product(:'t', :'c_arch', 'ARCH') as p_arch \gset
select pg_temp.price(:'t', :'p_arch', 5, :'today'::date - 5);
select is_empty(
  format($$select 1 from public.v_approved_price_steps where product_id = %L$$, :'p_arch'),
  'an archived company has no price steps');

select tests.authenticate_as('vi@ps.example');
select results_eq(
  format($$select amount, change, is_current from public.v_approved_price_steps
            where product_id = %L and is_current$$, :'p_down'),
  $$values (28::numeric, -3::numeric, true)$$, 'a Viewer reads the same step');
select throws_ok(
  format($$insert into public.prices (tenant_id, product_id, amount, currency, effective_from, method, source_kind)
           values (%L, %L, 1, 'SAR', current_date, 'manual', 'flyer')$$, :'t', :'p'),
  '42501'::char(5), NULL::text, 'and cannot add a price'::text);
select tests.authenticate_as('ot@ps.example');
select is((select count(*) from public.v_approved_price_steps where tenant_id = :'t'), 0::bigint,
  'another customer sees no step');
select is((select count(*) from public.v_approved_price_steps), 0::bigint,
  'nor any when they ask without a filter');
select tests.authenticate_as('an@ps.example');
select lives_ok(
  format($$insert into public.prices (tenant_id, product_id, amount, currency, effective_from, method, source_kind)
           values (%L, %L, 1, 'SAR', current_date, 'manual', 'flyer')$$, :'t', :'p'),
  'an Analyst adds a price with its source');
select throws_ok(
  format($$insert into public.prices (tenant_id, product_id, amount, currency, effective_from, method, source_kind)
           values (%L, %L, 1, 'SAR', current_date, 'manual', 'rumour')$$, :'t', :'p'),
  '22P02'::char(5), NULL::text, 'a source outside the list is refused'::text);

select * from finish();
rollback;
