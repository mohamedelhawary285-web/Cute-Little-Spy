-- pgTAP: a Field Supervisor's assigned areas (ADR 0020, migration 0074).
--
-- Regions: West > Jeddah, and East. Two supervisors hold West; one of them
-- may only look. Every refusal is paired with what must still work, so a
-- policy that hid everything could not pass.

begin;
select plan(66);

select tests.create_user('ow@ss.example')   as ow   \gset
select tests.create_user('ad@ss.example')   as ad   \gset
select tests.create_user('an@ss.example')   as an   \gset
select tests.create_user('vw@ss.example')   as vw   \gset
select tests.create_user('fs@ss.example')   as fs   \gset
select tests.create_user('fs2@ss.example')  as fs2  \gset
select tests.create_user('look@ss.example') as look \gset
select tests.create_user('none@ss.example') as nobody \gset
select tests.create_user('pa@ss.example')   as pa   \gset
select tests.create_tenant('ss-acme', 'active') as t \gset
select tests.create_tenant('ss-other', 'active') as o \gset
select tests.join(:'t', :'ow', 'owner');
select tests.join(:'t', :'ad', 'admin');
select tests.join(:'t', :'an', 'analyst');
select tests.join(:'t', :'vw', 'viewer');
select tests.join(:'t', :'fs', 'field_supervisor');
select tests.join(:'t', :'fs2', 'field_supervisor');
select tests.join(:'t', :'look', 'field_supervisor');
select tests.join(:'t', :'nobody', 'field_supervisor');

select tests.act_as_operator();
insert into public.platform_admins (user_id) values (:'pa');
insert into public.regions (tenant_id, name_en, name_ar, country)
  values (:'t', 'West', 'الغرب', 'SA') returning id as west \gset
insert into public.regions (tenant_id, name_en, name_ar, country, parent_region_id)
  values (:'t', 'Jeddah', 'جدة', 'SA', :'west') returning id as jeddah \gset
insert into public.regions (tenant_id, name_en, name_ar, country)
  values (:'t', 'East', 'الشرق', 'SA') returning id as east \gset
insert into public.regions (tenant_id, name_en, name_ar, country)
  values (:'o', 'Abroad', 'الخارج', 'SA') returning id as abroad \gset

-- ---------------------------------------------------------------------------
-- 1-9. Rule 1: Owner and Admin change regions and assignments, nobody else.
-- Rule 2: one region, several supervisors.
-- ---------------------------------------------------------------------------
select tests.authenticate_as('ad@ss.example');
select lives_ok(format($$insert into public.user_assignments (tenant_id, user_id, scope_type, region_id)
  values (%L, %L, 'region', %L)$$, :'t', :'fs', :'west'), 'an Admin assigns a supervisor');
select tests.authenticate_as('ow@ss.example');
select lives_ok(format($$insert into public.user_assignments (tenant_id, user_id, scope_type, region_id)
  values (%L, %L, 'region', %L)$$, :'t', :'fs2', :'west'),
  'an Owner assigns a second supervisor to the same region');
insert into public.user_assignments (tenant_id, user_id, scope_type, region_id, can_submit)
  values (:'t', :'look', 'region', :'west', false);
select is((select count(*) from public.user_assignments
            where tenant_id = :'t' and region_id = :'west' and revoked_at is null),
  3::bigint, 'one region holds three supervisors at once');
select throws_ok(format($$insert into public.user_assignments (tenant_id, user_id, scope_type, region_id)
  values (%L, %L, 'region', %L)$$, :'t', :'fs', :'west'), '23505'::char(5), null::text,
  'only the same person twice in one region is refused'::text);

select tests.authenticate_as('pa@ss.example');
select isnt_empty(format('select 1 from public.regions where tenant_id = %L', :'t'),
  'the Platform Super Admin still reads regions');
select throws_ok(format($$insert into public.regions (tenant_id, name_en, name_ar, country)
  values (%L, 'North', 'الشمال', 'SA')$$, :'t'), '42501'::char(5), null::text,
  'but adds none'::text);
select is_empty(format($$update public.regions set name_en = 'X' where tenant_id = %L returning 1$$, :'t'),
  'and changes none');
select throws_ok(format($$insert into public.user_assignments (tenant_id, user_id, scope_type, region_id)
  values (%L, %L, 'region', %L)$$, :'t', :'nobody', :'east'), '42501'::char(5), null::text,
  'and assigns nobody'::text);
select tests.authenticate_as('an@ss.example');
select throws_ok(format($$insert into public.user_assignments (tenant_id, user_id, scope_type, region_id)
  values (%L, %L, 'region', %L)$$, :'t', :'nobody', :'east'), '42501'::char(5), null::text,
  'nor does an Analyst'::text);

-- ---------------------------------------------------------------------------
-- The market data: one approved and one draft of each kind
-- ---------------------------------------------------------------------------
select tests.act_as_operator();
insert into public.companies (tenant_id, kind, name, method, review_state) values
  (:'t', 'competitor', 'Rival', 'manual', 'approved') returning id as co \gset
insert into public.companies (tenant_id, kind, name, method) values
  (:'t', 'competitor', 'Draft Co', 'manual');
insert into public.products (tenant_id, company_id, sku, name, category, method, review_state) values
  (:'t', :'co', 'S1', 'Lamp', 'Lighting', 'manual', 'approved') returning id as prod \gset
insert into public.products (tenant_id, company_id, sku, name, category, method) values
  (:'t', :'co', 'S2', 'Draft lamp', 'Secret', 'manual');
insert into public.prices (tenant_id, product_id, amount, currency, effective_from, method, review_state) values
  (:'t', :'prod', 10, 'SAR', '2026-01-01', 'manual', 'approved'),
  (:'t', :'prod', 11, 'SAR', '2026-02-01', 'manual', 'draft');
insert into public.features (tenant_id, product_id, name, method, review_state) values
  (:'t', :'prod', 'Dimmer', 'manual', 'approved'), (:'t', :'prod', 'Draft', 'manual', 'draft');
insert into public.reviews (tenant_id, product_id, rating, method, review_state)
  values (:'t', :'prod', 4, 'manual', 'approved');
insert into public.messaging (tenant_id, product_id, channel, content, method, review_state)
  values (:'t', :'prod', 'web', 'Hello', 'manual', 'approved');
insert into public.headcount (tenant_id, company_id, count, as_of, method, review_state)
  values (:'t', :'co', 9, '2026-01-01', 'manual', 'approved');
insert into public.revenue (tenant_id, product_id, amount, currency, period, method, review_state)
  values (:'t', :'prod', 5, 'SAR', '2026-Q1', 'manual', 'approved');
insert into public.campaigns (tenant_id, company_id, name, channel, starts_on, method, review_state)
  values (:'t', :'co', 'Spring', 'web', '2026-01-01', 'manual', 'approved');
insert into public.locations (tenant_id, region_id, company_id, name, country, method, review_state) values
  (:'t', :'west', :'co', 'West shop', 'SA', 'manual', 'approved') returning id as l_west \gset
insert into public.locations (tenant_id, region_id, company_id, name, country, method, review_state) values
  (:'t', :'jeddah', :'co', 'Jeddah shop', 'SA', 'manual', 'approved');
insert into public.locations (tenant_id, region_id, company_id, name, country, method, review_state) values
  (:'t', :'east', :'co', 'East shop', 'SA', 'manual', 'approved') returning id as l_east \gset
insert into public.locations (tenant_id, region_id, company_id, name, country, method) values
  (:'t', :'west', :'co', 'West draft', 'SA', 'manual') returning id as l_draft \gset
insert into public.store_images (tenant_id, location_id, url, method, review_state) values
  (:'t', :'l_west', 'https://i.example/w.png', 'manual', 'approved'),
  (:'t', :'l_east', 'https://i.example/e.png', 'manual', 'approved');
insert into public.store_images (tenant_id, product_id, url, method, review_state) values
  (:'t', :'prod', 'https://i.example/p.png', 'manual', 'approved');
insert into public.promotions (tenant_id, company_id, region_id, location_id, title, mechanic, starts_on, method, review_state) values
  (:'t', :'co', :'jeddah', null, 'Jeddah offer', 'gift', '2026-01-01', 'manual', 'approved'),
  (:'t', :'co', null, :'l_west', 'Shop offer', 'gift', '2026-01-01', 'manual', 'approved'),
  (:'t', :'co', :'east', null, 'East offer', 'gift', '2026-01-01', 'manual', 'approved'),
  (:'t', :'co', null, null, 'Everywhere offer', 'gift', '2026-01-01', 'manual', 'approved');
insert into public.market_share (tenant_id, value, period, subject_region_id, subject_company_id, method, review_state) values
  (:'t', 0.1, '2026-Q1', :'west', null, 'manual', 'approved'),
  (:'t', 0.2, '2026-Q1', :'east', null, 'manual', 'approved'),
  (:'t', 0.3, '2026-Q1', null, :'co', 'manual', 'approved');

-- ---------------------------------------------------------------------------
-- 10-28. what a supervisor of West reads
-- ---------------------------------------------------------------------------
select tests.authenticate_as('fs@ss.example');
select ok(app.in_assigned_scope(:'t', :'l_west'), 'in_assigned_scope: a branch of the region');
select ok(not app.in_assigned_scope(:'t', :'l_east'), 'in_assigned_scope: not a branch elsewhere');
select ok(not app.in_assigned_scope(:'o', :'l_west'), 'in_assigned_scope: not under another tenant');
select results_eq('select name from public.locations order by name',
  array['Jeddah shop', 'West shop'], 'branches: approved, in the region and below it');
select results_eq('select url from public.store_images order by url',
  array['https://i.example/p.png', 'https://i.example/w.png'],
  'pictures: of those branches, and of approved products');
select results_eq('select title from public.promotions order by title',
  array['Jeddah offer', 'Shop offer'], 'offers: of the region or one of its branches');
select results_eq('select value from public.market_share', array[0.1], 'market share: of the region');
select results_eq('select name from public.companies', array['Rival'], 'companies: approved only');
select results_eq('select name from public.products', array['Lamp'], 'products: approved only');
select results_eq('select amount from public.prices', array[10::numeric], 'prices: approved only');
select results_eq('select name from public.features', array['Dimmer'], 'features: approved only');
select results_eq('select name from public.product_categories', array['Lighting'],
  'categories: those of approved products');
select is_empty('select 1 from public.reviews', 'no reviews');
select is_empty('select 1 from public.messaging', 'no messaging');
select is_empty('select 1 from public.headcount', 'no headcount');
select is_empty('select 1 from public.revenue', 'no revenue');
select is_empty('select 1 from public.campaigns', 'no campaigns (D66 stands)');
select results_eq('select name from public.v_approved_locations order by name',
  array['Jeddah shop', 'West shop'], 'the approved view narrows with the table');
select tests.authenticate_as('none@ss.example');
select is_empty('select 1 from public.locations', 'without an assignment there is no branch');

-- ---------------------------------------------------------------------------
-- 29-41. what a supervisor sends in
-- ---------------------------------------------------------------------------
select tests.authenticate_as('fs@ss.example');
select throws_ok(format($$insert into public.locations (tenant_id, region_id, name, country, method)
  values (%L, %L, 'Side door', 'SA', 'manual')$$, :'t', :'west'), '42501'::char(5), null::text,
  'a direct insert is refused, even in scope: it would be a draft'::text);
select app.submit_field_record(:'t', 'locations', jsonb_build_object(
  'region_id', :'jeddah', 'company_id', :'co', 'name', 'New shop', 'country', 'SA',
  'method', 'manual')) as l_new \gset
select results_eq(format('select review_state::text from public.locations where id = %L', :'l_new'),
  array['submitted'], 'a branch enters review as submitted, and its sender sees it');
select app.submit_field_record(:'t', 'store_images', jsonb_build_object(
  'location_id', :'l_west', 'url', 'https://i.example/n.png', 'method', 'manual')) as i_new \gset
select app.submit_field_record(:'t', 'promotions', jsonb_build_object(
  'company_id', :'co', 'location_id', :'l_west', 'title', 'New offer', 'mechanic', 'gift',
  'starts_on', '2026-01-01', 'method', 'manual')) as p_new \gset
select app.submit_field_record(:'t', 'market_share', jsonb_build_object(
  'subject_region_id', :'west', 'value', 0.4, 'period', '2026-Q2', 'method', 'manual')) as m_new \gset
select is((select count(*) from (
    select review_state from public.store_images where id = :'i_new' union all
    select review_state from public.promotions where id = :'p_new' union all
    select review_state from public.market_share where id = :'m_new') s
  where s.review_state = 'submitted'), 3::bigint, 'so do a picture, an offer and a market share');
select throws_ok(format($$select app.submit_field_record(%L, 'locations', jsonb_build_object(
  'region_id', %L::text, 'name', 'X', 'country', 'SA', 'method', 'manual'))$$, :'t', :'east'),
  'P0028'::char(5), null::text, 'a branch elsewhere is refused'::text);
select throws_ok(format($$select app.submit_field_record(%L, 'locations', jsonb_build_object(
  'region_id', %L::text, 'name', 'X', 'country', 'SA', 'method', 'manual'))$$, :'t', :'abroad'),
  'P0028'::char(5), null::text, 'and so, with the same answer, is another tenant''s region'::text);
select throws_ok(format($$select app.submit_field_record(%L, 'store_images', jsonb_build_object(
  'location_id', %L::text, 'url', 'https://i.example/x.png', 'method', 'manual'))$$, :'t', :'l_east'),
  'P0028'::char(5), null::text, 'a picture of a branch elsewhere is refused'::text);
select throws_ok(format($$select app.submit_field_record(%L, 'store_images', jsonb_build_object(
  'location_id', %L::text, 'url', 'https://i.example/x.png', 'method', 'manual'))$$, :'t', :'l_draft'),
  'P0028'::char(5), null::text, 'and of a branch the supervisor cannot see'::text);
select throws_ok(format($$select app.submit_field_record(%L, 'promotions', jsonb_build_object(
  'company_id', %L::text, 'title', 'X', 'mechanic', 'gift', 'starts_on', '2026-01-01',
  'method', 'manual'))$$, :'t', :'co'),
  'P0028'::char(5), null::text, 'an offer with no area is refused'::text);
select throws_ok(format($$select app.submit_field_record(%L, 'prices', jsonb_build_object(
  'product_id', %L::text, 'amount', 1, 'currency', 'SAR', 'effective_from', '2026-01-01',
  'method', 'manual'))$$, :'t', :'prod'),
  '42501'::char(5), null::text, 'a price has no area, so it is refused'::text);
select throws_ok(format($$select app.submit_field_record(%L, 'locations', jsonb_build_object(
  'region_id', %L::text, 'name', 'X', 'country', 'SA', 'method', 'manual',
  'review_state', 'approved'))$$, :'t', :'west'),
  'P0013'::char(5), null::text, 'a column no client may write is refused'::text);
select tests.authenticate_as('look@ss.example');
select throws_ok(format($$select app.submit_field_record(%L, 'locations', jsonb_build_object(
  'region_id', %L::text, 'name', 'X', 'country', 'SA', 'method', 'manual'))$$, :'t', :'west'),
  'P0028'::char(5), null::text, 'a view-only assignment sends nothing'::text);
select isnt_empty('select 1 from public.locations', 'though it reads the region');
select tests.authenticate_as('an@ss.example');
select throws_ok(format($$select app.submit_field_record(%L, 'locations', jsonb_build_object(
  'region_id', %L::text, 'name', 'X', 'country', 'SA', 'method', 'manual'))$$, :'t', :'west'),
  '42501'::char(5), null::text, 'the path is the supervisor''s alone'::text);

-- ---------------------------------------------------------------------------
-- 42-56. review: never their own judge, and only their own corrections
-- ---------------------------------------------------------------------------
select tests.act_as_operator();
select results_eq(format($$select actor_id, from_state::text, to_state::text
    from public.record_reviews where entity_id = %L$$, :'l_new'),
  format($$values (%L::uuid, null::text, 'submitted')$$, :'fs'), 'the trail names the sender');
select results_eq(format($$select action from public.audit_log where entity_id = %L order by id$$, :'l_new'),
  array['market_data.created', 'review.submitted'], 'and so does the audit log');
select tests.authenticate_as('fs2@ss.example');
select is_empty(format('select 1 from public.locations where id = %L', :'l_new'),
  'the other supervisor of the region does not see it before approval');
select tests.authenticate_as('fs@ss.example');
select throws_ok(format($$select app.transition_record('locations', %L, 'submitted')$$, :'l_draft'),
  '42501'::char(5), null::text, 'a supervisor cannot submit somebody else''s draft'::text);
select throws_ok(format($$select app.transition_record('locations', %L, 'under_review')$$, :'l_new'),
  '42501'::char(5), null::text, 'nor claim their own record'::text);
select is_empty(format($$update public.locations set name = 'Y' where id = %L returning 1$$, :'l_new'),
  'nor change it while it waits');

select tests.authenticate_as('an@ss.example');
select app.transition_record('locations', :'l_new', 'under_review');
select app.transition_record('locations', :'l_new', 'correction_requested', 'check the name');
select tests.authenticate_as('fs2@ss.example');
select throws_ok(format($$select app.transition_record('locations', %L, 'resubmitted')$$, :'l_new'),
  '42501'::char(5), null::text, 'the other supervisor cannot send it back'::text);
select tests.authenticate_as('fs@ss.example');
select isnt_empty(format($$update public.locations set name = 'Right name' where id = %L returning 1$$, :'l_new'),
  'the sender corrects it when asked to');
select throws_ok(format($$update public.locations set region_id = %L where id = %L$$, :'east', :'l_new'),
  '42501'::char(5), null::text, 'but cannot move it out of their area'::text);
select is_empty(format($$delete from public.locations where id = %L returning 1$$, :'l_new'),
  'and deletes nothing');

-- the assignment ends between the request and the answer
select tests.act_as_operator();
update public.user_assignments set revoked_at = now() where tenant_id = :'t' and user_id = :'fs';
select tests.authenticate_as('fs@ss.example');
select is_empty(format($$update public.locations set name = 'Z' where id = %L returning 1$$, :'l_new'),
  'without the region they change it no more');
select throws_ok(format($$select app.transition_record('locations', %L, 'resubmitted')$$, :'l_new'),
  '42501'::char(5), null::text, 'nor send it back'::text);
select isnt_empty(format('select 1 from public.locations where id = %L', :'l_new'),
  'though they still see what they sent');
select tests.act_as_operator();
update public.user_assignments set revoked_at = null where tenant_id = :'t' and user_id = :'fs';
select tests.authenticate_as('fs@ss.example');
select lives_ok(format($$select app.transition_record('locations', %L, 'resubmitted')$$, :'l_new'),
  'with the region they send it back');
select throws_ok(format($$select app.transition_record('locations', %L, 'approved')$$, :'l_new'),
  '42501'::char(5), null::text, 'and never approve it'::text);

-- 57-59. the ban follows the person, not the role
select tests.act_as_operator();
update public.memberships set role = 'analyst' where tenant_id = :'t' and user_id = :'fs';
select tests.authenticate_as('fs@ss.example');
select throws_ok(format($$select app.transition_record('locations', %L, 'approved')$$, :'l_new'),
  'P0012'::char(5), null::text, 'made an Analyst, they still cannot approve their own'::text);
select tests.authenticate_as('an@ss.example');
select lives_ok(format($$select app.transition_record('locations', %L, 'approved')$$, :'l_new'),
  'somebody else approves it');
select tests.authenticate_as('fs2@ss.example');
select isnt_empty(format('select 1 from public.locations where id = %L', :'l_new'),
  'and now the other supervisor sees it');

-- 60-66. the other roles read what they always read
select tests.authenticate_as('ow@ss.example');
select is((select count(*) from public.locations where tenant_id = :'t'), 5::bigint, 'an Owner reads every branch');
select tests.authenticate_as('ad@ss.example');
select is((select count(*) from public.promotions where tenant_id = :'t'), 5::bigint, 'an Admin every offer');
select tests.authenticate_as('an@ss.example');
select is((select count(*) from public.market_share where tenant_id = :'t'), 4::bigint, 'an Analyst every share');
select isnt_empty($$select 1 from public.companies where review_state = 'draft'$$, 'and drafts');
select tests.authenticate_as('vw@ss.example');
select is((select count(*) from public.locations where tenant_id = :'t'), 4::bigint,
  'a Viewer every approved branch, whatever the region');
select is_empty($$select 1 from public.locations where review_state <> 'approved'$$, 'and no other');
select isnt_empty('select 1 from public.headcount', 'and the headcount');

select * from finish();
rollback;
