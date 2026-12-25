-- pgTAP: campaigns and promotions -- spec 015 T033, US2, FR-016 to FR-019
-- (migration 0066, data-model.md §5 and §6, sql-interface.md §3).

begin;
select plan(83);

select tests.create_tenant('cp-acme', 'active') as t \gset
select tests.create_tenant('cp-other', 'active') as other \gset
select tests.create_user('ow@cp.example') as ow \gset
select tests.create_user('an@cp.example') as an \gset
select tests.create_user('vi@cp.example') as vi \gset
select tests.create_user('fs@cp.example') as fs \gset
select tests.create_user('ot@cp.example') as ot \gset
select tests.join(:'t', :'ow', 'owner');
select tests.join(:'t', :'an', 'analyst');
select tests.join(:'t', :'vi', 'viewer');
select tests.join(:'t', :'fs', 'field_supervisor');
select tests.join(:'other', :'ot', 'owner');

create function pg_temp.company(p_tenant uuid, p_name text, p_archived timestamptz default null)
returns uuid language sql as $$
  insert into public.companies (tenant_id, kind, name, country, method, review_state, archived_at)
  values (p_tenant, 'competitor', p_name, 'SA', 'manual', 'approved', p_archived) returning id $$;
create function pg_temp.product(p_tenant uuid, p_company uuid) returns uuid language sql as $$
  insert into public.products (tenant_id, company_id, name, sku, method)
  values (p_tenant, p_company, 'P', gen_random_uuid()::text, 'manual') returning id $$;
create function pg_temp.region(p_tenant uuid) returns uuid language sql as $$
  insert into public.regions (tenant_id, name_en, name_ar, country)
  values (p_tenant, 'R', 'R', 'SA') returning id $$;
create function pg_temp.branch(p_tenant uuid, p_region uuid, p_company uuid) returns uuid
language sql as $$
  insert into public.locations (tenant_id, region_id, company_id, name, country, method)
  values (p_tenant, p_region, p_company, 'B', 'SA', 'manual') returning id $$;
-- One valid row with some of its values replaced, so each refusal below has
-- one possible cause.
create function pg_temp.campaign(p_with jsonb) returns uuid language sql as $$
  insert into public.campaigns (tenant_id, company_id, name, channel, objective, starts_on,
                                ends_on, spend_estimate, currency, description, method, review_state)
  select tenant_id, company_id, name, channel, objective, starts_on, ends_on, spend_estimate,
         currency, description, 'manual', coalesce(review_state, 'draft')
    from jsonb_populate_record(null::public.campaigns,
           '{"name": "Summer", "channel": "Social media", "starts_on": "2026-01-20"}' || p_with)
  returning id $$;
create function pg_temp.promotion(p_with jsonb) returns uuid language sql as $$
  insert into public.promotions (tenant_id, company_id, campaign_id, product_id, region_id,
                                 location_id, title, mechanic, value, value_kind, currency,
                                 starts_on, ends_on, method, review_state)
  select tenant_id, company_id, campaign_id, product_id, region_id, location_id, title, mechanic,
         value, value_kind, currency, starts_on, ends_on, 'manual', coalesce(review_state, 'draft')
    from jsonb_populate_record(null::public.promotions,
           '{"title": "Two for one", "mechanic": "bundle", "starts_on": "2026-01-20"}' || p_with)
  returning id $$;

select pg_temp.company(:'t', 'Rival') as c \gset
select pg_temp.company(:'t', 'Second') as c2 \gset
select pg_temp.company(:'t', 'Gone', now()) as c_arch \gset
select pg_temp.company(:'other', 'Theirs') as c_other \gset
select pg_temp.product(:'t', :'c') as p \gset
select pg_temp.product(:'t', :'c2') as p2 \gset
select pg_temp.product(:'other', :'c_other') as p_other \gset
select pg_temp.region(:'t') as r \gset
select pg_temp.region(:'other') as r_other \gset
select pg_temp.branch(:'t', :'r', :'c') as l \gset
select pg_temp.branch(:'t', :'r', :'c2') as l2 \gset
select jsonb_build_object('tenant_id', :'t', 'company_id', :'c') as base \gset

create function pg_temp.refuses(p_table text, p_base jsonb, p_with jsonb, p_code text,
                                p_constraint text, p_why text) returns text
language plpgsql as $$
declare v_constraint text; v_code text;
begin
  execute format('select pg_temp.%I($1)', p_table) using p_base || p_with;
  return fail(p_why || ' (was accepted)');
exception when others then
  get stacked diagnostics v_constraint = constraint_name, v_code = returned_sqlstate;
  return is(v_code || ' ' || v_constraint, p_code || ' ' || p_constraint, p_why);
end $$;

-- ---------------------------------------------------------------------------
-- 1-14. the campaign's own rules
-- ---------------------------------------------------------------------------
select lives_ok(format('select pg_temp.campaign(%L)', :'base'), 'a campaign without an end date');
select lives_ok(format('select pg_temp.campaign(%L)', :'base'::jsonb || '{"ends_on": "2026-01-20"}'),
  'a campaign of one day');
select lives_ok(format('select pg_temp.campaign(%L)',
  :'base'::jsonb || '{"spend_estimate": 0, "currency": "SAR"}'), 'a spend of nothing is a figure');
select pg_temp.refuses('campaign', :'base', '{"ends_on": "2026-01-19"}', '23514',
  'campaigns_dates_chk', 'an end before the start (FR-019)');
select pg_temp.refuses('campaign', :'base', '{"name": "  "}', '23514', 'campaigns_name_chk', 'a blank name');
select pg_temp.refuses('campaign', :'base', jsonb_build_object('name', repeat('x', 201)), '23514',
  'campaigns_name_chk', 'a name of 201 characters');
select pg_temp.refuses('campaign', :'base', '{"channel": ""}', '23514', 'campaigns_channel_chk', 'no channel');
select pg_temp.refuses('campaign', :'base', jsonb_build_object('channel', repeat('x', 101)), '23514',
  'campaigns_channel_chk', 'a channel of 101 characters');
select pg_temp.refuses('campaign', :'base', jsonb_build_object('objective', repeat('x', 501)), '23514',
  'campaigns_objective_chk', 'an objective of 501 characters');
select pg_temp.refuses('campaign', :'base', jsonb_build_object('description', repeat('x', 4001)), '23514',
  'campaigns_description_chk', 'a description of 4001 characters');
select pg_temp.refuses('campaign', :'base', '{"spend_estimate": -1, "currency": "SAR"}', '23514',
  'campaigns_spend_estimate_chk', 'a negative spend');
select pg_temp.refuses('campaign', :'base', '{"spend_estimate": 5}', '23514', 'campaigns_currency_chk',
  'a spend without a currency');
select pg_temp.refuses('campaign', :'base', '{"currency": "SAR"}', '23514', 'campaigns_currency_chk',
  'a currency without a spend');
select pg_temp.refuses('campaign', :'base', '{"spend_estimate": 5, "currency": "sar"}', '23514',
  'campaigns_currency_shape_chk', 'a currency that is not three capitals');

-- ---------------------------------------------------------------------------
-- 15-30. the promotion's own rules
-- ---------------------------------------------------------------------------
select lives_ok(format('select pg_temp.promotion(%L)', :'base'), 'a promotion with nothing optional');
select lives_ok(format('select pg_temp.promotion(%L)',
  :'base'::jsonb || '{"mechanic": "discount", "value": 100, "value_kind": "percent"}'), '100 percent');
select lives_ok(format('select pg_temp.promotion(%L)',
  :'base'::jsonb || '{"mechanic": "discount", "value": 150, "value_kind": "amount", "currency": "SAR"}'),
  'an amount above 100');
select pg_temp.refuses('promotion', :'base', '{"ends_on": "2026-01-19"}', '23514',
  'promotions_dates_chk', 'an end before the start');
select pg_temp.refuses('promotion', :'base', '{"title": " "}', '23514', 'promotions_title_chk', 'a blank title');
select pg_temp.refuses('promotion', :'base', jsonb_build_object('title', repeat('x', 201)), '23514',
  'promotions_title_chk', 'a title of 201 characters');
select pg_temp.refuses('promotion', :'base', '{"value": 0, "value_kind": "percent"}', '23514',
  'promotions_value_chk', 'a value of 0');
select pg_temp.refuses('promotion', :'base', '{"value": 100.5, "value_kind": "percent"}', '23514',
  'promotions_value_chk', 'more than 100 percent');
select pg_temp.refuses('promotion', :'base', '{"value": 5}', '23514', 'promotions_value_kind_chk',
  'a value without its kind');
select pg_temp.refuses('promotion', :'base', '{"value_kind": "percent"}', '23514',
  'promotions_value_kind_chk', 'a kind without a value');
select pg_temp.refuses('promotion', :'base', '{"value": 5, "value_kind": "amount"}', '23514',
  'promotions_currency_chk', 'an amount without a currency');
select pg_temp.refuses('promotion', :'base', '{"value": 5, "value_kind": "percent", "currency": "SAR"}',
  '23514', 'promotions_currency_chk', 'a percentage with a currency');
select pg_temp.refuses('promotion', :'base', '{"currency": "SAR"}', '23514', 'promotions_currency_chk',
  'a currency without a value');
select pg_temp.refuses('promotion', :'base', '{"value": 5, "value_kind": "amount", "currency": "1"}', '23514',
  'promotions_currency_shape_chk', 'a currency that is not three capitals');
select pg_temp.refuses('promotion', :'base',
  jsonb_build_object('region_id', :'r', 'location_id', :'l'), '23514', 'promotions_area_chk',
  'a region and a branch together');
select pg_temp.refuses('promotion', :'base', '{"mechanic": null}', '23502', '', 'no mechanic');

-- ---------------------------------------------------------------------------
-- 31-40. everything a promotion names belongs to its company and its tenant
-- ---------------------------------------------------------------------------
select pg_temp.campaign(:'base'::jsonb || '{"name": "Named"}') as k \gset
select pg_temp.campaign(jsonb_build_object('tenant_id', :'t', 'company_id', :'c2')) as k2 \gset
select pg_temp.promotion(:'base'::jsonb || jsonb_build_object('title', 'Full', 'campaign_id', :'k',
         'product_id', :'p', 'location_id', :'l')) as full_id \gset
select isnt(:'full_id'::uuid, null, 'a campaign, a product and a branch of the same company');
select lives_ok(format('select pg_temp.promotion(%L)', :'base'::jsonb || jsonb_build_object('region_id', :'r')),
  'a region');
select pg_temp.refuses('promotion', :'base', jsonb_build_object('campaign_id', :'k2'), '23503',
  'promotions_same_company_campaign_fkey', 'another company''s campaign');
select pg_temp.refuses('promotion', :'base', jsonb_build_object('product_id', :'p2'), '23503',
  'promotions_same_company_product_fkey', 'another company''s product');
select pg_temp.refuses('promotion', :'base', jsonb_build_object('location_id', :'l2'), '23503',
  'promotions_same_company_location_fkey', 'another company''s branch');
select pg_temp.refuses('promotion', :'base', jsonb_build_object('product_id', :'p_other'), '23503',
  'promotions_same_company_product_fkey', 'another tenant''s product');
select pg_temp.refuses('promotion', :'base', jsonb_build_object('region_id', :'r_other'), '23503',
  'promotions_tenant_region_fkey', 'another tenant''s region');
select pg_temp.refuses('promotion', :'base', jsonb_build_object('company_id', :'c_other'), '23503',
  'promotions_tenant_company_fkey', 'another tenant''s company');
select pg_temp.refuses('campaign', :'base', jsonb_build_object('company_id', :'c_other'), '23503',
  'campaigns_tenant_company_fkey', 'a campaign of another tenant''s company');
select throws_ok(format('update public.locations set company_id = %L where id = %L', :'c2', :'l'),
  '23503', null, 'a branch cannot move to another company while an offer names it');

-- ---------------------------------------------------------------------------
-- 41-49. what is named cannot be deleted; its company and tenant can
-- ---------------------------------------------------------------------------
select tests.authenticate_as('an@cp.example');
select throws_ok(format('delete from public.products where id = %L', :'p'), '23503', null,
  'a product an offer names stays');
select throws_ok(format('delete from public.campaigns where id = %L', :'k'), '23503', null,
  'a campaign with an offer stays');
select throws_ok(format('delete from public.locations where id = %L', :'l'), '23503', null,
  'a branch an offer names stays');
update public.promotions set campaign_id = null, product_id = null, location_id = null where id = :'full_id';
select lives_ok(format('delete from public.campaigns where id = %L', :'k'),
  'and can be deleted once the offer no longer names it');
select lives_ok(format('delete from public.products where id = %L', :'p'), 'so can the product');
select tests.act_as_operator();

select pg_temp.company(:'t', 'Leaving') as c3 \gset
select pg_temp.campaign(jsonb_build_object('tenant_id', :'t', 'company_id', :'c3')) as k3 \gset
select pg_temp.promotion(jsonb_build_object('tenant_id', :'t', 'company_id', :'c3', 'campaign_id', :'k3',
         'location_id', pg_temp.branch(:'t', :'r', :'c3'))) as pr3 \gset
update public.companies set review_state = 'draft' where id = :'c3';
update public.campaigns set review_state = 'approved' where id = :'k3';
select tests.authenticate_as('an@cp.example');
select throws_ok(format('delete from public.companies where id = %L', :'c3'), '42501', null,
  'an approved campaign is not destroyed with its company');
select tests.act_as_operator();
update public.campaigns set review_state = 'draft' where id = :'k3';
select tests.authenticate_as('an@cp.example');
select lives_ok(format('delete from public.companies where id = %L', :'c3'),
  'a company goes with its draft campaigns and offers, in whatever order they refer');
select tests.act_as_operator();

-- Before any review step here: one leaves a marker on for the transaction.
select tests.create_tenant('cp-closing', 'active') as t4 \gset
select pg_temp.company(:'t4', 'Closing') as c4 \gset
select pg_temp.region(:'t4') as r4 \gset
select pg_temp.campaign(jsonb_build_object('tenant_id', :'t4', 'company_id', :'c4', 'review_state', 'approved')) as k4 \gset
select pg_temp.promotion(jsonb_build_object('tenant_id', :'t4', 'company_id', :'c4', 'campaign_id', :'k4',
         'product_id', pg_temp.product(:'t4', :'c4'), 'location_id', pg_temp.branch(:'t4', :'r4', :'c4'),
         'review_state', 'approved'));
select pg_temp.promotion(jsonb_build_object('tenant_id', :'t4', 'company_id', :'c4', 'region_id', :'r4'));
select lives_ok(format('delete from public.tenants where id = %L', :'t4'), 'a tenant can still be deleted');
select is_empty(format('select 1 from public.campaigns where tenant_id = %L
                        union all select 1 from public.promotions where tenant_id = %L', :'t4', :'t4'),
  'and takes its approved campaigns and offers with it');

-- ---------------------------------------------------------------------------
-- 50-63. every registration point of a reviewable table (sql-interface §3)
-- ---------------------------------------------------------------------------
select is(n::app.reviewable_dimension::text, n, n || ' is a reviewable dimension')
  from unnest(array['campaigns', 'promotions']) n;
select set_eq(
  format($$select p.proname::text from pg_trigger g join pg_proc p on p.oid = g.tgfoid
            where g.tgrelid = 'public.%I'::regclass and not g.tgisinternal
              and p.proname <> 'tg_reviewed_child_lock'$$, n),
  array['tg_tenant_id_immutable', 'tg_set_updated_at', 'tg_method_manual_only', 'tg_market_data_audit',
        'tg_review_state_immutable', 'tg_reviewed_row_lock', 'tg_draft_edit_history'],
  n || ' has every guard')
  from unnest(array['campaigns', 'promotions']) n;
select is((select count(*) from pg_policies where schemaname = 'public' and tablename = n), 4::bigint,
  n || ' has four policies') from unnest(array['campaigns', 'promotions']) n;
select ok(not has_column_privilege('authenticated', 'public.' || n, 'review_state', 'INSERT')
      and not has_column_privilege('authenticated', 'public.' || n, 'review_state', 'UPDATE')
      and not has_column_privilege('authenticated', 'public.' || n, 'company_id', 'UPDATE'),
  n || ': no client writes the state or moves a record to another company')
  from unnest(array['campaigns', 'promotions']) n;
select ok(not has_table_privilege('anon', 'public.' || n, 'SELECT')
      and not has_table_privilege('service_role', 'public.' || n, 'SELECT'), n || ' is closed to others')
  from unnest(array['campaigns', 'promotions']) n;
select ok((select reloptions @> array['security_invoker=true'] from pg_class
            where oid = ('public.v_approved_' || n)::regclass), 'v_approved_' || n || ' obeys the caller''s rules')
  from unnest(array['campaigns', 'promotions']) n;
select ok(pg_get_triggerdef(oid) like '%campaigns:company_id%' and pg_get_triggerdef(oid) like '%promotions:company_id%'
      and pg_get_triggerdef(oid) like '%market_share:subject_company_id%',
  'the company guard covers both, and still what it covered before')
  from pg_trigger where tgname = 'tg_companies_reviewed_child_lock';
select is((select count(*) from public.record_history where entity_id = :'full_id'), 1::bigint,
  'an edit of a draft offer is in its history');

-- ---------------------------------------------------------------------------
-- 64-79. who sees and changes what
-- ---------------------------------------------------------------------------
delete from public.promotions where tenant_id = :'t';
delete from public.campaigns where tenant_id = :'t';
select pg_temp.campaign(:'base'::jsonb || '{"name": "Approved", "review_state": "approved"}') as ka \gset
select pg_temp.campaign(:'base'::jsonb || '{"name": "Waiting", "review_state": "submitted"}') as ks \gset
select pg_temp.campaign(:'base'::jsonb || '{"name": "Draft"}') as kd \gset
select pg_temp.campaign(jsonb_build_object('tenant_id', :'t', 'company_id', :'c_arch', 'review_state', 'approved'));
select pg_temp.promotion(:'base'::jsonb || '{"title": "Approved", "review_state": "approved"}') as pa \gset
select pg_temp.promotion(:'base'::jsonb || '{"title": "Draft"}') as pd \gset
select pg_temp.promotion(jsonb_build_object('tenant_id', :'t', 'company_id', :'c_arch', 'review_state', 'approved'));

select tests.authenticate_as('an@cp.example');
select results_eq('select count(*) from public.campaigns', array[4::bigint], 'an Analyst sees every campaign');
select results_eq('select count(*) from public.promotions', array[3::bigint], 'and every offer');
select results_eq('select name from public.v_approved_campaigns', array['Approved'],
  'the approved view leaves out archived companies and what is not approved');
select results_eq('select title from public.v_approved_promotions', array['Approved'], 'for offers too');
select results_eq('select entity_id from public.v_review_queue', array[:'ks'::uuid],
  'a submitted campaign is in the review queue');
select lives_ok(format($$insert into public.campaigns (tenant_id, company_id, name, channel, starts_on, method)
  values (%L, %L, 'New', 'TV', '2026-02-01', 'manual')$$, :'t', :'c'), 'an Analyst adds a campaign');
select throws_ok(format($$update public.campaigns set name = 'x' where id = %L$$, :'ka'), '42501', null,
  'and cannot quietly change an approved one');

select tests.authenticate_as('vi@cp.example');
select results_eq('select count(*) from public.campaigns', array[2::bigint], 'a Viewer sees approved campaigns only');
select results_eq('select count(*) from public.promotions', array[2::bigint], 'and approved offers only');
select throws_ok(format($$insert into public.campaigns (tenant_id, company_id, name, channel, starts_on, method)
  values (%L, %L, 'New', 'TV', '2026-02-01', 'manual')$$, :'t', :'c'), '42501', null, 'and adds none');

select tests.authenticate_as('fs@cp.example');
select is_empty('select 1 from public.campaigns', 'a Field Supervisor sees no campaign (D66)');
select is_empty('select 1 from public.promotions', 'and no offer');
select is_empty('select 1 from public.v_review_queue', 'and none in the queue');
select throws_ok(format($$insert into public.promotions (tenant_id, company_id, title, mechanic, starts_on, method)
  values (%L, %L, 'New', 'gift', '2026-02-01', 'manual')$$, :'t', :'c'), '42501', null, 'and adds none');

select tests.authenticate_as('ot@cp.example');
select is_empty('select 1 from public.campaigns', 'another tenant sees none');
select is_empty('select 1 from public.promotions', 'of either kind');

-- ---------------------------------------------------------------------------
-- 80-83. review and approved edits
-- ---------------------------------------------------------------------------
select tests.authenticate_as('an@cp.example');
select lives_ok(format($$select app.transition_record('promotions', %L, 'submitted')$$, :'pd'),
  'an offer goes through review like any record');
select tests.authenticate_as('ow@cp.example');
select lives_ok(format($$select app.transition_record('promotions', %L, 'under_review'),
                                app.transition_record('promotions', %L, 'approved')$$, :'pd', :'pd'),
  'and is approved by someone else');
select lives_ok(format($$select app.edit_approved_record('campaigns', %L, '{"ends_on": "2026-03-01"}', 'Seen in store')$$,
  :'ka'), 'an approved campaign changes through the controlled path');
select is((select ends_on from public.campaigns where id = :'ka'), '2026-03-01'::date, 'with the new date');
select * from finish();
rollback;
