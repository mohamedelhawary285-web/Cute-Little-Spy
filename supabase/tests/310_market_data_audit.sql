-- pgTAP: the per-table audit trigger is the sole audit writer — T041, FR-007,
-- contracts/sql-interface.md §6.
--
-- On every market-data table, a direct INSERT/UPDATE/DELETE by an authorized
-- role (Owner/Admin/Analyst — not the API, no audit.write call of its own)
-- writes exactly ONE audit_log row in the same transaction. And when the audit
-- row write fails, the data change rolls back with it: no committed change
-- without its audit row, and no audit row without its change.
--
-- Written and confirmed failing BEFORE the first Phase-2 migration attaches
-- the trigger; re-run green after each migration lands.

begin;
select plan(41);

select tests.create_user('aud@mda.example') as owner \gset
select tests.create_tenant('mda-acme', 'active') as acme \gset
select tests.join(:'acme', :'owner', 'owner');
select tests.authenticate_as('aud@mda.example');

-- Fixtures, in dependency order. ids are captured so every assertion addresses
-- the exact entity rather than "the newest row".
insert into public.regions (tenant_id, name_en, name_ar, country)
  values (:'acme', 'Riyadh', 'الرياض', 'SA');
select id as region_id from public.regions where tenant_id = :'acme' limit 1 \gset

insert into public.companies (tenant_id, kind, name, method)
  values (:'acme', 'own', 'Own Co', 'manual');
select id as company_id from public.companies where tenant_id = :'acme' limit 1 \gset

insert into public.companies (tenant_id, kind, name, method)
  values (:'acme', 'competitor', 'Rival Co', 'manual');
select id as rival_id from public.companies
  where tenant_id = :'acme' and kind = 'competitor' limit 1 \gset

insert into public.products (tenant_id, company_id, sku, name, method)
  values (:'acme', :'company_id', 'SKU-1', 'Widget', 'manual');
select id as product_id from public.products where tenant_id = :'acme' limit 1 \gset

insert into public.features (tenant_id, product_id, name, method)
  values (:'acme', :'product_id', 'Wi-Fi', 'manual');
select id as feature_id from public.features where tenant_id = :'acme' limit 1 \gset

insert into public.prices (tenant_id, product_id, amount, currency, effective_from, method)
  values (:'acme', :'product_id', 99.50, 'SAR', current_date, 'manual');
select id as price_id from public.prices where tenant_id = :'acme' limit 1 \gset

insert into public.revenue (tenant_id, product_id, amount, currency, period, method)
  values (:'acme', :'product_id', 1250.00, 'SAR', '2026-Q1', 'manual');
select id as revenue_id from public.revenue where tenant_id = :'acme' limit 1 \gset

insert into public.market_share (tenant_id, value, period, subject_product_id, method)
  values (:'acme', 0.25, '2026-Q1', :'product_id', 'manual');
select id as share_id from public.market_share where tenant_id = :'acme' limit 1 \gset

insert into public.reviews (tenant_id, product_id, rating, title, method)
  values (:'acme', :'product_id', 4, 'Solid', 'manual');
select id as review_id from public.reviews where tenant_id = :'acme' limit 1 \gset

insert into public.messaging (tenant_id, product_id, channel, content, method)
  values (:'acme', :'product_id', 'retail', 'Shelf talker', 'manual');
select id as messaging_id from public.messaging where tenant_id = :'acme' limit 1 \gset

insert into public.headcount (tenant_id, company_id, count, as_of, method)
  values (:'acme', :'company_id', 12, current_date, 'manual');
select id as headcount_id from public.headcount where tenant_id = :'acme' limit 1 \gset

insert into public.locations (tenant_id, region_id, name, country, method)
  values (:'acme', :'region_id', 'Riyadh Store', 'SA', 'manual');
select id as location_id from public.locations where tenant_id = :'acme' limit 1 \gset

insert into public.store_images (tenant_id, product_id, url, method)
  values (:'acme', :'product_id', 'https://cdn.example/img/sku-1.jpg', 'manual');
select id as image_id from public.store_images where tenant_id = :'acme' limit 1 \gset

-- 0055: an fx_rates write by a client role names the base it expects.
select set_config('app.expected_base_currency',
  (select base_currency from public.tenants where id = :'acme'), true) as _ \gset
insert into public.fx_rates (tenant_id, currency, rate_to_base, valid_from, method)
  values (:'acme', 'USD', 3.75, current_date, 'manual');
select id as fx_id from public.fx_rates where tenant_id = :'acme' limit 1 \gset

-- ---------------------------------------------------------------------------
-- every INSERT writes exactly one created row (regions is foundation fixture
-- material — it is not a market-data table and carries no market-data audit
-- trigger; its own audit story belongs to spec 001)
-- ---------------------------------------------------------------------------
select is((select count(*) from public.audit_log
            where tenant_id = :'acme' and action = 'market_data.created'
              and entity_type = 'companies'    and entity_id = :'company_id'), 1::bigint, 'companies: insert audited');
select is((select count(*) from public.audit_log
            where tenant_id = :'acme' and action = 'market_data.created'
              and entity_type = 'products'     and entity_id = :'product_id'), 1::bigint, 'products: insert audited');
select is((select count(*) from public.audit_log
            where tenant_id = :'acme' and action = 'market_data.created'
              and entity_type = 'features'     and entity_id = :'feature_id'), 1::bigint, 'features: insert audited');
select is((select count(*) from public.audit_log
            where tenant_id = :'acme' and action = 'market_data.created'
              and entity_type = 'prices'       and entity_id = :'price_id'),   1::bigint, 'prices: insert audited');
select is((select count(*) from public.audit_log
            where tenant_id = :'acme' and action = 'market_data.created'
              and entity_type = 'revenue'      and entity_id = :'revenue_id'), 1::bigint, 'revenue: insert audited');
select is((select count(*) from public.audit_log
            where tenant_id = :'acme' and action = 'market_data.created'
              and entity_type = 'market_share' and entity_id = :'share_id'),   1::bigint, 'market_share: insert audited');
select is((select count(*) from public.audit_log
            where tenant_id = :'acme' and action = 'market_data.created'
              and entity_type = 'reviews'      and entity_id = :'review_id'),  1::bigint, 'reviews: insert audited');
select is((select count(*) from public.audit_log
            where tenant_id = :'acme' and action = 'market_data.created'
              and entity_type = 'messaging'    and entity_id = :'messaging_id'), 1::bigint, 'messaging: insert audited');
select is((select count(*) from public.audit_log
            where tenant_id = :'acme' and action = 'market_data.created'
              and entity_type = 'headcount'    and entity_id = :'headcount_id'), 1::bigint, 'headcount: insert audited');
select is((select count(*) from public.audit_log
            where tenant_id = :'acme' and action = 'market_data.created'
              and entity_type = 'locations'    and entity_id = :'location_id'),  1::bigint, 'locations: insert audited');
select is((select count(*) from public.audit_log
            where tenant_id = :'acme' and action = 'market_data.created'
              and entity_type = 'store_images' and entity_id = :'image_id'),  1::bigint, 'store_images: insert audited');
select is((select count(*) from public.audit_log
            where tenant_id = :'acme' and action = 'market_data.created'
              and entity_type = 'fx_rates'     and entity_id = :'fx_id'),     1::bigint, 'fx_rates: insert audited');

-- ---------------------------------------------------------------------------
-- every UPDATE writes exactly one updated row (same value; the trigger counts
-- the statement, not the delta)
-- ---------------------------------------------------------------------------
update public.companies  set method = 'manual' where id = :'company_id';
update public.products   set method = 'manual' where id = :'product_id';
update public.features   set method = 'manual' where id = :'feature_id';
update public.prices     set method = 'manual' where id = :'price_id';
update public.revenue    set method = 'manual' where id = :'revenue_id';
update public.market_share set method = 'manual' where id = :'share_id';
update public.reviews    set method = 'manual' where id = :'review_id';
update public.messaging  set method = 'manual' where id = :'messaging_id';
update public.headcount  set method = 'manual' where id = :'headcount_id';
update public.locations  set method = 'manual' where id = :'location_id';
update public.store_images set method = 'manual' where id = :'image_id';
update public.fx_rates   set method = 'manual' where id = :'fx_id';

select is((select count(*) from public.audit_log
            where tenant_id = :'acme' and action = 'market_data.updated'
              and entity_type = 'companies'    and entity_id = :'company_id'), 1::bigint, 'companies: update audited');
select is((select count(*) from public.audit_log
            where tenant_id = :'acme' and action = 'market_data.updated'
              and entity_type = 'products'     and entity_id = :'product_id'), 1::bigint, 'products: update audited');
select is((select count(*) from public.audit_log
            where tenant_id = :'acme' and action = 'market_data.updated'
              and entity_type = 'features'     and entity_id = :'feature_id'), 1::bigint, 'features: update audited');
select is((select count(*) from public.audit_log
            where tenant_id = :'acme' and action = 'market_data.updated'
              and entity_type = 'prices'       and entity_id = :'price_id'),   1::bigint, 'prices: update audited');
select is((select count(*) from public.audit_log
            where tenant_id = :'acme' and action = 'market_data.updated'
              and entity_type = 'revenue'      and entity_id = :'revenue_id'), 1::bigint, 'revenue: update audited');
select is((select count(*) from public.audit_log
            where tenant_id = :'acme' and action = 'market_data.updated'
              and entity_type = 'market_share' and entity_id = :'share_id'),   1::bigint, 'market_share: update audited');
select is((select count(*) from public.audit_log
            where tenant_id = :'acme' and action = 'market_data.updated'
              and entity_type = 'reviews'      and entity_id = :'review_id'),  1::bigint, 'reviews: update audited');
select is((select count(*) from public.audit_log
            where tenant_id = :'acme' and action = 'market_data.updated'
              and entity_type = 'messaging'    and entity_id = :'messaging_id'), 1::bigint, 'messaging: update audited');
select is((select count(*) from public.audit_log
            where tenant_id = :'acme' and action = 'market_data.updated'
              and entity_type = 'headcount'    and entity_id = :'headcount_id'), 1::bigint, 'headcount: update audited');
select is((select count(*) from public.audit_log
            where tenant_id = :'acme' and action = 'market_data.updated'
              and entity_type = 'locations'    and entity_id = :'location_id'),  1::bigint, 'locations: update audited');
select is((select count(*) from public.audit_log
            where tenant_id = :'acme' and action = 'market_data.updated'
              and entity_type = 'store_images' and entity_id = :'image_id'),  1::bigint, 'store_images: update audited');
select is((select count(*) from public.audit_log
            where tenant_id = :'acme' and action = 'market_data.updated'
              and entity_type = 'fx_rates'     and entity_id = :'fx_id'),     1::bigint, 'fx_rates: update audited');

-- ---------------------------------------------------------------------------
-- when the audit row write fails, the data change rolls back
-- ---------------------------------------------------------------------------
-- The rename needs the function owner, so it runs in the operator context;
-- the failing INSERT itself is attempted as the authenticated member, which is
-- the path whose rollback matters.
select tests.act_as_operator();
alter function audit.write(uuid,text,text,uuid,jsonb,app.actor_type,uuid,inet) rename to audit_write_disabled;
select tests.authenticate_as('aud@mda.example');
select throws_ok(
  format($$insert into public.companies (tenant_id, kind, name, method)
          values (%L, 'competitor', 'Audit Orphan', 'manual')$$, :'acme'),
  '42883'::char(5), NULL::text,
  'with the audit writer unavailable, the insert fails and nothing commits'::text);
select is((select count(*) from public.companies
            where tenant_id = :'acme' and name = 'Audit Orphan'),
          0::bigint,
          'the data change rolled back with its audit row — no orphan');
select tests.act_as_operator();
alter function audit.audit_write_disabled(uuid,text,text,uuid,jsonb,app.actor_type,uuid,inet) rename to write;
select tests.authenticate_as('aud@mda.example');

-- ---------------------------------------------------------------------------
-- every DELETE writes exactly one deleted row (reverse dependency order)
-- ---------------------------------------------------------------------------
delete from public.store_images where id = :'image_id';
delete from public.locations    where id = :'location_id';
delete from public.headcount    where id = :'headcount_id';
delete from public.messaging    where id = :'messaging_id';
delete from public.reviews      where id = :'review_id';
delete from public.revenue      where id = :'revenue_id';
delete from public.market_share where id = :'share_id';
delete from public.prices       where id = :'price_id';
delete from public.features     where id = :'feature_id';
delete from public.fx_rates     where id = :'fx_id';
delete from public.products     where id = :'product_id';
delete from public.companies    where id in (:'company_id', :'rival_id');

select is((select count(*) from public.audit_log
            where tenant_id = :'acme' and action = 'market_data.deleted'
              and entity_type = 'companies'    and entity_id = :'company_id'), 1::bigint, 'companies: delete audited');
select is((select count(*) from public.audit_log
            where tenant_id = :'acme' and action = 'market_data.deleted'
              and entity_type = 'products'     and entity_id = :'product_id'), 1::bigint, 'products: delete audited');
select is((select count(*) from public.audit_log
            where tenant_id = :'acme' and action = 'market_data.deleted'
              and entity_type = 'features'     and entity_id = :'feature_id'), 1::bigint, 'features: delete audited');
select is((select count(*) from public.audit_log
            where tenant_id = :'acme' and action = 'market_data.deleted'
              and entity_type = 'prices'       and entity_id = :'price_id'),   1::bigint, 'prices: delete audited');
select is((select count(*) from public.audit_log
            where tenant_id = :'acme' and action = 'market_data.deleted'
              and entity_type = 'revenue'      and entity_id = :'revenue_id'), 1::bigint, 'revenue: delete audited');
select is((select count(*) from public.audit_log
            where tenant_id = :'acme' and action = 'market_data.deleted'
              and entity_type = 'market_share' and entity_id = :'share_id'),   1::bigint, 'market_share: delete audited');
select is((select count(*) from public.audit_log
            where tenant_id = :'acme' and action = 'market_data.deleted'
              and entity_type = 'reviews'      and entity_id = :'review_id'),  1::bigint, 'reviews: delete audited');
select is((select count(*) from public.audit_log
            where tenant_id = :'acme' and action = 'market_data.deleted'
              and entity_type = 'messaging'    and entity_id = :'messaging_id'), 1::bigint, 'messaging: delete audited');
select is((select count(*) from public.audit_log
            where tenant_id = :'acme' and action = 'market_data.deleted'
              and entity_type = 'headcount'    and entity_id = :'headcount_id'), 1::bigint, 'headcount: delete audited');
select is((select count(*) from public.audit_log
            where tenant_id = :'acme' and action = 'market_data.deleted'
              and entity_type = 'locations'    and entity_id = :'location_id'),  1::bigint, 'locations: delete audited');
select is((select count(*) from public.audit_log
            where tenant_id = :'acme' and action = 'market_data.deleted'
              and entity_type = 'store_images' and entity_id = :'image_id'),  1::bigint, 'store_images: delete audited');
select is((select count(*) from public.audit_log
            where tenant_id = :'acme' and action = 'market_data.deleted'
              and entity_type = 'fx_rates'     and entity_id = :'fx_id'),     1::bigint, 'fx_rates: delete audited');

-- ---------------------------------------------------------------------------
-- The market-data analogue of the FR-050 regression in 011_tenants.sql: once a
-- tenant held any market data it could never be destroyed.
--
-- A tenant delete cascades into every table here, and each cascaded row fires
-- the AFTER DELETE audit trigger. audit_log.tenant_id itself references
-- tenants ON DELETE CASCADE, so that insert's RI check finds no parent and
-- raises 23503, aborting the whole delete. app.tg_market_data_audit therefore
-- carries the same depth + missing-tenant guard as app.tg_audit_log_append_only.
-- ---------------------------------------------------------------------------
-- 'active', not 'suspended': the seeding insert below goes through
-- companies_insert, whose predicate is app.has_role, and that helper joins
-- tenants on status = 'active' (0004_foundation_authz_helpers.sql). A suspended
-- tenant therefore cannot be given the market data this section needs it to
-- hold, and the insert is refused before the delete is ever reached. Suspension
-- is not what is under test here -- the cascade is.
select tests.create_user('aud2@mda.example') as owner2 \gset
select tests.create_tenant('mda-doomed', 'active') as doomed \gset
select tests.join(:'doomed', :'owner2', 'owner');
select tests.authenticate_as('aud2@mda.example');

-- Seeded three deep on purpose: companies -> products -> prices. Every one of
-- these tables carries its own tenant_id FK ON DELETE CASCADE as well as a
-- composite FK to its parent, so a tenant delete reaches prices both directly
-- and transitively, and the exemption has to hold at every level rather than
-- only at the first.
insert into public.companies (tenant_id, kind, name, method)
  values (:'doomed', 'own', 'Doomed Co', 'manual') returning id as doomed_company \gset
insert into public.products (tenant_id, company_id, sku, name, method)
  values (:'doomed', :'doomed_company', 'SKU-D', 'Doomed Product', 'manual')
  returning id as doomed_product \gset
insert into public.prices (tenant_id, product_id, amount, currency, effective_from, method)
  values (:'doomed', :'doomed_product', 99.50, 'SAR', current_date, 'manual');
select is((select count(*) from public.audit_log
            where tenant_id = :'doomed' and action = 'market_data.created'),
          3::bigint,
          'the doomed tenant has market-data audit history at all three levels before the delete');

select tests.act_as_operator();
select lives_ok(
  format('delete from public.tenants where id = %L', :'doomed'),
  'a tenant holding market data can still be deleted (the cascade is not audited)');
select is((select count(*) from public.companies where tenant_id = :'doomed')
          + (select count(*) from public.products where tenant_id = :'doomed')
          + (select count(*) from public.prices   where tenant_id = :'doomed'),
          0::bigint,
          'and its market data went with it, companies, products and prices alike');

select * from finish();
rollback;
