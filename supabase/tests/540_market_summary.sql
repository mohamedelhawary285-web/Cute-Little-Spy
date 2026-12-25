-- pgTAP: the figures of the dashboard -- spec 015 T115, US14, FR-072, FR-073,
-- data-model.md §8 (migration 0067).
--
-- The month under test is March 2026, which is always in the past. Whatever
-- depends on today is relative to the tenant's own today.

begin;
select plan(53);

select tests.create_tenant('ms-acme', 'active') as t \gset
select tests.create_tenant('ms-news', 'active') as news \gset
select tests.create_tenant('ms-other', 'active') as other \gset
select tests.create_tenant('ms-east', 'active') as east \gset
select tests.create_tenant('ms-west', 'active') as west \gset
select tests.create_user('an@ms.example') as an \gset
select tests.create_user('ow@ms.example') as ow \gset
select tests.create_user('ad@ms.example') as ad \gset
select tests.create_user('vi@ms.example') as vi \gset
select tests.create_user('fs@ms.example') as fs \gset
select tests.create_user('ot@ms.example') as ot \gset
select tests.join(:'t', :'an', 'analyst');
select tests.join(:'t', :'ow', 'owner');
select tests.join(:'t', :'ad', 'admin');
select tests.join(:'t', :'vi', 'viewer');
select tests.join(:'t', :'fs', 'field_supervisor');
select tests.join(:'news', :'an', 'analyst');
select tests.join(:'east', :'an', 'analyst');
select tests.join(:'west', :'an', 'analyst');
select tests.join(:'other', :'ot', 'owner');
-- 26 hours apart, so their dates always differ.
update public.tenants set timezone = 'Pacific/Kiritimati' where id = :'east';
update public.tenants set timezone = 'Etc/GMT+12' where id = :'west';

create function pg_temp.company(p_tenant uuid, p_kind text, p_name text,
                                p_state text default 'approved',
                                p_archived timestamptz default null) returns uuid
language sql as $$
  insert into public.companies (tenant_id, kind, name, country, method, review_state, archived_at)
  values (p_tenant, p_kind, p_name, 'SA', 'manual', p_state::app.review_state, p_archived)
  returning id $$;
create function pg_temp.product(p_tenant uuid, p_company uuid, p_name text,
                                p_state text default 'approved') returns uuid
language sql as $$
  insert into public.products (tenant_id, company_id, name, sku, method, review_state)
  values (p_tenant, p_company, p_name, p_name, 'manual', p_state::app.review_state)
  returning id $$;
create function pg_temp.price(p_tenant uuid, p_product uuid, p_amount numeric, p_day date,
                              p_state text default 'approved', p_currency text default 'SAR')
returns uuid language sql as $$
  insert into public.prices (tenant_id, product_id, amount, currency, effective_from,
                             method, review_state)
  values (p_tenant, p_product, p_amount, p_currency, p_day, 'manual',
          p_state::app.review_state) returning id $$;
create function pg_temp.region(p_tenant uuid) returns uuid language sql as $$
  insert into public.regions (tenant_id, name_en, name_ar, country)
  values (p_tenant, 'R', 'R', 'SA') returning id $$;
create function pg_temp.branch(p_tenant uuid, p_region uuid, p_company uuid, p_name text,
                               p_placed boolean default true, p_state text default 'approved',
                               p_added timestamptz default now()) returns uuid
language sql as $$
  insert into public.locations (tenant_id, region_id, company_id, name, country, geom,
                                method, review_state, created_at)
  values (p_tenant, p_region, p_company, p_name, 'SA',
          case when p_placed then
            extensions.st_setsrid(extensions.st_makepoint(46.7, 24.7), 4326)::extensions.geography
          end, 'manual', p_state::app.review_state, p_added) returning id $$;
create function pg_temp.campaign(p_tenant uuid, p_company uuid, p_name text, p_from date,
                                 p_to date default null, p_state text default 'approved')
returns uuid language sql as $$
  insert into public.campaigns (tenant_id, company_id, name, channel, starts_on, ends_on,
                                method, review_state)
  values (p_tenant, p_company, p_name, 'Radio', p_from, p_to, 'manual',
          p_state::app.review_state) returning id $$;
create function pg_temp.summary(p_tenant uuid, p_month date default '2026-03-01') returns jsonb
language sql as $$ select app.market_summary(p_tenant, p_month) $$;

select app.tenant_today(:'t') as today \gset
select pg_temp.region(:'t') as r \gset
select pg_temp.company(:'t', 'own', 'Ours') as own \gset
select pg_temp.company(:'t', 'competitor', 'Alpha') as a \gset
select pg_temp.company(:'t', 'competitor', 'Beta') as b \gset
select pg_temp.company(:'t', 'competitor', 'Hidden', 'submitted') as hidden \gset
select pg_temp.company(:'t', 'competitor', 'Gone', 'approved', now()) as gone \gset

select pg_temp.product(:'t', :'a', 'a1') as a1 \gset
select pg_temp.product(:'t', :'a', 'a2') as a2 \gset
select pg_temp.product(:'t', :'b', 'b1') as b1 \gset
select pg_temp.product(:'t', :'own', 'o1') as o1 \gset
select pg_temp.product(:'t', :'gone', 'g1') as g1 \gset

-- a1 rises on the first day of March and falls on the last. In April the same
-- amount again is no change, and the fall after it is April's.
select pg_temp.price(:'t', :'a1', v.amount, v.day)
  from (values (10, date '2026-02-01'), (12, '2026-03-01'), (9, '2026-03-31'),
               (9, '2026-04-01'), (8, '2026-04-02')) v (amount, day);
select pg_temp.price(:'t', :'a1', 50, :'today'::date + 5);
-- Another currency is no change.
select pg_temp.price(:'t', :'a2', 100, '2026-02-01', 'approved', 'USD');
select pg_temp.price(:'t', :'a2', 90, '2026-03-10');
-- A first price, the same price, then a rise.
select pg_temp.price(:'t', :'b1', v.amount, v.day)
  from (values (5, date '2026-03-05'), (5, '2026-03-06'), (6, '2026-03-07')) v (amount, day);
-- Our own, and an archived competitor's.
select pg_temp.price(:'t', p.id, v.amount, v.day)
  from (values (:'o1'::uuid), (:'g1')) p (id),
       (values (20, date '2026-02-01'), (25, '2026-03-02')) v (amount, day);

select pg_temp.branch(:'t', :'r', :'a', 'A one') as a_place \gset
select pg_temp.branch(:'t', :'r', :'a', 'A two');
select pg_temp.branch(:'t', :'r', :'a', 'A lost', false);
select pg_temp.branch(:'t', :'r', :'b', 'B one');
select pg_temp.branch(:'t', :'r', :'own', n) from (values ('Our one'), ('Our two')) v (n);
select pg_temp.branch(:'t', :'r', :'gone', 'Gone one', false);
select pg_temp.branch(:'t', :'r', null, 'Nobody''s', false);

select pg_temp.campaign(:'t', :'a', 'Open', :'today'::date);
select pg_temp.campaign(:'t', :'a', 'Last day', :'today'::date - 10, :'today'::date);
select pg_temp.campaign(:'t', :'a', 'Ended', :'today'::date - 20, :'today'::date - 1);
select pg_temp.campaign(:'t', :'a', 'Tomorrow', :'today'::date + 1);
select pg_temp.campaign(:'t', :'b', 'B runs', :'today'::date - 3);
select pg_temp.campaign(:'t', c.id, 'Not a competitor''s', :'today'::date - 1)
  from (values (:'own'::uuid), (:'gone')) c (id);

-- ---------------------------------------------------------------------------
-- 1-7. shape and grants
-- ---------------------------------------------------------------------------
select ok((select p.prosecdef and p.provolatile = 's' and 'search_path=""' = any (p.proconfig)
             from pg_catalog.pg_proc p
            where p.oid = 'app.market_summary(uuid, date)'::regprocedure),
  'the summary runs as its owner after one role check, and only reads');
select ok((select p.prosecdef and p.provolatile = 's' and 'search_path=""' = any (p.proconfig)
             from pg_catalog.pg_proc p
            where p.oid = 'app.market_work(uuid)'::regprocedure),
  'and so does the work list');
select ok((select p.prosecdef and p.provolatile = 's' and 'search_path=""' = any (p.proconfig)
             from pg_catalog.pg_proc p
            where p.oid = 'app.price_change_counts(uuid, date)'::regprocedure),
  'and so does the count of price changes');
select ok(not has_function_privilege('anon', 'app.price_change_counts(uuid, date)', 'EXECUTE'),
  'and a visitor cannot call it');
select ok(not has_function_privilege('anon', 'app.market_summary(uuid, date)', 'EXECUTE')
      and not has_function_privilege('anon', 'app.market_work(uuid)', 'EXECUTE'),
  'a visitor can call neither');
select ok(has_function_privilege('authenticated', 'app.market_summary(uuid, date)', 'EXECUTE')
      and has_function_privilege('authenticated', 'app.market_work(uuid)', 'EXECUTE'),
  'a signed-in user can call both');
select ok((select 'security_invoker=true' = any (reloptions) from pg_catalog.pg_class
            where oid = 'public.v_competitor_price_changes'::regclass),
  'the list of price changes runs with the rights of the reader');
select ok(not has_table_privilege('anon', 'public.v_competitor_price_changes', 'SELECT'),
  'a visitor cannot read it');
select ok(has_table_privilege('authenticated', 'public.v_competitor_price_changes', 'SELECT')
      and not has_table_privilege('authenticated', 'public.v_competitor_price_changes',
                                  'INSERT, UPDATE, DELETE'),
  'a signed-in user can read it and not write it');

-- ---------------------------------------------------------------------------
-- 8-19. the figures, by hand
-- ---------------------------------------------------------------------------
select tests.authenticate_as('vi@ms.example');
select pg_temp.summary(:'t') as s \gset
select is(:'s'::jsonb -> 'price_changes', '{"up": 2, "down": 1, "records": 3}',
  'March: a1 up on the 1st and down on the 31st, b1 up on the 7th');
select is(pg_temp.summary(:'t', '2026-04-01') -> 'price_changes',
  '{"up": 0, "down": 1, "records": 1}', 'April has only the fall of its 2nd');
select is(pg_temp.summary(:'t', '2026-02-01') -> 'price_changes',
  '{"up": 0, "down": 0, "records": 0}', 'first prices are no change');
select is(
  (select count(*)::int from public.v_competitor_price_changes
    where tenant_id = :'t' and effective_from >= '2026-03-01' and effective_from < '2026-04-01'),
  3, 'the list has as many rows as the figure says');
select results_eq(
  format($$select id, amount, previous_amount, change, change_pct
             from public.v_competitor_price_changes where tenant_id = %L order by id$$, :'t'),
  format($$select s.id, s.amount, s.previous_amount, s.change, s.change_pct
             from public.v_approved_price_steps s
            where s.tenant_id = %L and s.change <> 0
              and s.company_id in (%L, %L) order by s.id$$, :'t', :'a', :'b'),
  'and each is the step the price history shows');
select is(:'s'::jsonb -> 'competitor_branches', '{"own": 2, "records": 4, "unplaced": 1}',
  'three of Alpha and one of Beta, one not on the map; two of ours beside them');
select is(:'s'::jsonb -> 'running_campaigns', '{"records": 3, "upcoming": 1}',
  'started today and open, on its last day, and Beta''s; tomorrow''s is coming up');
select results_eq(
  format($$select c ->> 'name', (c ->> 'products')::int, (c ->> 'branches')::int,
                  (c ->> 'running_campaigns')::int
             from jsonb_array_elements(%L::jsonb -> 'companies') c$$, :'s'),
  $$values ('Alpha', 2, 3, 2), ('Beta', 1, 1, 1)$$,
  'one row for each tracked competitor, by name');
select is(
  (select sum((c ->> 'branches')::int)::text || ' ' || sum((c ->> 'running_campaigns')::int)
     from jsonb_array_elements(:'s'::jsonb -> 'companies') c),
  (:'s'::jsonb #>> '{competitor_branches,records}') || ' '
    || (:'s'::jsonb #>> '{running_campaigns,records}'),
  'the rows add up to the figures');
select is(
  (select jsonb_agg(((c -> 'latest_price_change') - 'product_id')
                    || jsonb_build_object('change', (c #>> '{latest_price_change,change}')::numeric))
     from jsonb_array_elements(:'s'::jsonb -> 'companies') c),
  '[{"product": "a1", "change": -1, "change_pct": "-11.1", "currency": "SAR", "on": "2026-04-02"},
    {"product": "b1", "change": 1, "change_pct": "20.0", "currency": "SAR", "on": "2026-03-07"}]'::jsonb,
  'the latest change that has begun: 9 to 8 is -11.1%, 5 to 6 is 20%');
select is(:'s'::jsonb ->> 'month', '2026-03-01', 'it names its month');
select ok((:'s'::jsonb ->> 'as_of')::timestamptz = now(), 'and the time of its data');
select ok(not :'s'::jsonb ? 'work', 'a Viewer gets no work list, not an empty one');

-- ---------------------------------------------------------------------------
-- 20-24. approved only, for every other state
-- ---------------------------------------------------------------------------
select tests.act_as_operator();
create temp table states as
  select s::text as state, row_number() over ()::int as n
    from unnest(enum_range(null::app.review_state)) s where s <> 'approved';
select is((select count(*)::int from states), 6, 'six states are not approved');
select pg_temp.price(:'t', :'a1', 90 + n, date '2026-03-14' + n, state) from states;
select pg_temp.branch(:'t', :'r', :'a', 'State ' || state, false, state) from states;
select pg_temp.campaign(:'t', :'a', 'State ' || state, :'today'::date - 1, null, state) from states;
select pg_temp.product(:'t', :'a', 'state-' || state, state) from states;
insert into public.store_images (tenant_id, location_id, url, method, review_state)
  select :'t', :'a_place', 'https://x.example/' || state, 'manual', state::app.review_state
    from states;
select tests.authenticate_as('vi@ms.example');
select is(pg_temp.summary(:'t'), :'s'::jsonb, 'none of them changes anything for a Viewer');
select tests.authenticate_as('an@ms.example');
select is(pg_temp.summary(:'t') - 'work', :'s'::jsonb, 'or any figure for an Analyst');
select tests.authenticate_as('ow@ms.example');
select is(pg_temp.summary(:'t') - 'work', :'s'::jsonb, 'or an Owner');

-- ---------------------------------------------------------------------------
-- 25-33. what waits for an editor
-- ---------------------------------------------------------------------------
select tests.act_as_operator();
select pg_temp.product(:'t', :'a', 'a3');
select pg_temp.product(:'t', :'a', 'a4') as a4 \gset
select pg_temp.product(:'t', :'a', 'a5') as a5 \gset
select pg_temp.product(:'t', :'own', 'o2');
select pg_temp.product(:'t', :'gone', 'g2');
select pg_temp.price(:'t', :'a4', 1, '2026-03-01', 'rejected');
select pg_temp.price(:'t', :'a5', 1, '2026-03-01', 'draft');
select pg_temp.price(:'t', :'g1', 1, '2026-05-01', 'submitted');
insert into public.features (tenant_id, product_id, name, holds, method, review_state)
  values (:'t', :'b1', 'F', true, 'manual', 'submitted');
insert into public.market_share (tenant_id, value, period, subject_region_id, method, review_state)
  values (:'t', 0.1, '2026-03', :'r', 'manual', 'under_review');
select tests.authenticate_as('an@ms.example');
select pg_temp.summary(:'t') -> 'work' as w \gset
-- Submitted, under review and resubmitted: 3 each of price, branch, campaign,
-- product and picture; then the company, the feature and the region's share.
select is((:'w'::jsonb ->> 'awaiting_review')::int, 18, 'what a reviewer can decide now');
select is(
  (select count(*)::int from public.v_review_queue
    where tenant_id = :'t' and state in ('submitted', 'under_review', 'resubmitted')),
  19, 'the review list has these and the archived company''s price');
select is((:'w'::jsonb ->> 'awaiting_companies')::int, 1, 'one is a competitor itself');
select is((:'w'::jsonb ->> 'awaiting_elsewhere')::int, 2, 'two have no page yet');
select is((:'w'::jsonb ->> 'branches_without_location')::int, 1,
  'approved branches only, of companies we follow');
select is((:'w'::jsonb ->> 'products_without_price')::int, 3,
  'a3, a4 whose price was rejected, and our o2; a5 has a draft');
select is(:'w'::jsonb -> 'companies',
  jsonb_build_array(
    jsonb_build_object('id', :'a', 'name', 'Alpha', 'awaiting_products', 6,
      'awaiting_branches', 6, 'awaiting_campaigns', 3, 'branches_without_location', 1,
      'products_without_price', 2),
    jsonb_build_object('id', :'own', 'name', 'Ours', 'awaiting_products', 0,
      'awaiting_branches', 0, 'awaiting_campaigns', 0, 'branches_without_location', 0,
      'products_without_price', 1)),
  'and where each of them is');
select tests.authenticate_as('ad@ms.example');
select is(pg_temp.summary(:'t') -> 'work', :'w'::jsonb, 'an Admin gets the same');
select tests.authenticate_as('ow@ms.example');
select is(pg_temp.summary(:'t') -> 'work', :'w'::jsonb, 'and an Owner');

-- ---------------------------------------------------------------------------
-- 34-38. what changed lately
-- ---------------------------------------------------------------------------
select tests.act_as_operator();
select app.tenant_today(:'news') as nday \gset
select pg_temp.region(:'news') as nr \gset
select pg_temp.company(:'news', 'own', 'Us') as n_own \gset
select pg_temp.company(:'news', 'competitor', 'Rival') as n_c \gset
select pg_temp.product(:'news', :'n_c', 'Bean') as n_p \gset
select pg_temp.price(:'news', :'n_p', 10, :'nday'::date - 90);
select pg_temp.price(:'news', :'n_p', 8, :'nday'::date - 4) as n_price \gset
select pg_temp.price(:'news', :'n_p', 7, :'nday'::date + 4);
select pg_temp.campaign(:'news', :'n_c', 'Winter', :'nday'::date - 3) as n_run \gset
select pg_temp.campaign(:'news', :'n_c', 'Later', :'nday'::date + 3);
select pg_temp.campaign(:'news', :'n_own', 'Our own', :'nday'::date - 1);
select pg_temp.branch(:'news', :'nr', :'n_c', 'Al Malqa', true, 'approved',
                      now() - interval '2 days') as n_l \gset
insert into public.store_images (tenant_id, location_id, url, taken_on, method, review_state)
  values (:'news', :'n_l', 'https://x.example/n.jpg', :'nday'::date - 1, 'manual', 'approved')
  returning id as n_pic \gset
select tests.authenticate_as('an@ms.example');
select pg_temp.summary(:'news') -> 'latest_changes' as l \gset
select results_eq(
  format($$select x ->> 'kind', (x ->> 'id')::uuid, (x ->> 'on')::date, x ->> 'company'
             from jsonb_array_elements(%L::jsonb) x$$, :'l'),
  format($$values ('picture', %L::uuid, %L::date - 1, 'Rival'), ('branch', %L, %L::date - 2, 'Rival'),
                  ('campaign', %L, %L::date - 3, 'Rival'), ('price', %L, %L::date - 4, 'Rival')$$,
         :'n_pic', :'nday', :'n_l', :'nday', :'n_run', :'nday', :'n_price', :'nday'),
  'newest first; nothing of our own and nothing that has not begun');
select is(
  (select array_agg(x #>> '{text_data,name}') from jsonb_array_elements(:'l'::jsonb) x),
  array['Al Malqa', 'Al Malqa', 'Winter', 'Bean'], 'each says what it is about');
select is(:'l'::jsonb #>> '{3,text_data,direction}', 'down', 'and a price which way it went');
select is((:'l'::jsonb #>> '{3,text_data,amount}')::numeric, 8::numeric, 'and to what');
select tests.act_as_operator();
select pg_temp.campaign(:'news', :'n_c', 'Many ' || n, :'nday'::date) from generate_series(1, 12) n;
select tests.authenticate_as('an@ms.example');
select is(jsonb_array_length(pg_temp.summary(:'news') -> 'latest_changes'), 10, 'ten at most');

-- ---------------------------------------------------------------------------
-- 39. today, in the tenant's own timezone
-- ---------------------------------------------------------------------------
select tests.act_as_operator();
select app.tenant_today(:'east') as east_day \gset
select pg_temp.campaign(z.t, pg_temp.company(z.t, 'competitor', 'Z'), 'Same day', :'east_day'::date)
  from (values (:'east'::uuid), (:'west')) z (t);
select tests.authenticate_as('an@ms.example');
select is(
  jsonb_build_array(pg_temp.summary(:'east') -> 'running_campaigns',
                    pg_temp.summary(:'west') -> 'running_campaigns'),
  '[{"records": 1, "upcoming": 0}, {"records": 0, "upcoming": 1}]'::jsonb,
  'one date has begun in the east and not yet in the west');

-- ---------------------------------------------------------------------------
-- 40-44. nothing, archiving and refusals
-- ---------------------------------------------------------------------------
select tests.authenticate_as('ot@ms.example');
select is(
  pg_temp.summary(:'other') - 'as_of' - 'month' - 'work',
  '{"price_changes": {"up": 0, "down": 0, "records": 0},
    "competitor_branches": {"own": 0, "records": 0, "unplaced": 0},
    "running_campaigns": {"records": 0, "upcoming": 0},
    "companies": [], "latest_changes": []}'::jsonb, 'an empty tenant has no nulls');
select throws_ok(format('select app.market_summary(%L, %L)', :'t', '2026-03-01'),
  'P0021', null, 'another tenant is refused');
select throws_ok(format('select * from app.price_change_counts(%L, %L)', :'t', '2026-03-01'),
  '42501', null, 'also by the count');
select throws_ok(format('select app.market_work(%L)', :'t'),
  '42501', null, 'and by the work list');
select tests.authenticate_as('vi@ms.example');
select throws_ok(format('select app.market_work(%L)', :'t'),
  '42501', null, 'a viewer is refused the work list');
select tests.authenticate_as('fs@ms.example');
select throws_ok(format('select app.market_work(%L)', :'t'),
  '42501', null, 'and so is a field supervisor');
select throws_ok(format('select app.market_summary(%L, %L)', :'t', '2026-03-01'),
  'P0021', null, 'who is refused the summary too (FR-003)');
select tests.authenticate_as('an@ms.example');
select throws_ok(format('select app.market_summary(%L, %L)', :'t', '2026-03-02'),
  'P0022', null, 'a date inside a month is refused');
select tests.act_as_operator();
update public.companies set archived_at = now() where id = :'a';
select tests.authenticate_as('an@ms.example');
select is(
  pg_temp.summary(:'t') #>> '{price_changes,records}' || ' '
    || (pg_temp.summary(:'t') #>> '{competitor_branches,records}') || ' '
    || (pg_temp.summary(:'t') #>> '{running_campaigns,records}') || ' '
    || jsonb_array_length(pg_temp.summary(:'t') -> 'companies') || ' '
    || (pg_temp.summary(:'t') #>> '{work,awaiting_review}'),
  '1 1 1 1 3', 'an archived competitor leaves every count (V32)');
select tests.act_as_operator();
update public.tenants set status = 'suspended' where id = :'t';
select tests.authenticate_as('an@ms.example');
select throws_ok(format('select app.market_summary(%L, %L)', :'t', '2026-03-01'),
  'P0021', null, 'a suspended tenant is refused');
select throws_ok(format('select * from app.price_change_counts(%L, %L)', :'t', '2026-03-01'),
  '42501', null, 'by the count as well');
select throws_ok(format('select app.market_work(%L)', :'t'),
  '42501', null, 'and by the work list');

select * from finish();
rollback;
