-- pgTAP: the approved-only read rule — spec 005 Phase 9 T032, migration 0032.
-- roles-and-permissions.md §2 rule 3: "Viewers see approved data only. Draft,
-- submitted and rejected records are invisible to them."
--
-- Pinned in BOTH directions. An absence assertion alone would pass just as
-- well if the policy accidentally hid everything from Viewers, which would
-- break the dashboard spec 010 builds for exactly that role. So each case
-- asserts what a Viewer may not see AND what they must still see.

begin;
select plan(8);

select tests.create_user('own@ao.example')  as owner  \gset
select tests.create_user('an@ao.example')   as analyst \gset
select tests.create_user('view@ao.example') as viewer \gset
select tests.create_user('fs@ao.example')   as fs     \gset
select tests.create_tenant('ao-acme') as acme \gset
select tests.join(:'acme', :'owner',   'owner');
select tests.join(:'acme', :'analyst', 'analyst');
select tests.join(:'acme', :'viewer',  'viewer');
select tests.join(:'acme', :'fs',      'field_supervisor');

-- One approved company and one in each non-approved state.
select tests.act_as_operator();
insert into public.companies (tenant_id, kind, name, method) values
  (:'acme', 'own',        'Approved Co',  'manual'),
  (:'acme', 'competitor', 'Draft Co',     'manual'),
  (:'acme', 'competitor', 'Submitted Co', 'manual'),
  (:'acme', 'competitor', 'Rejected Co',  'manual');
update public.companies set review_state = 'approved'  where name = 'Approved Co';
update public.companies set review_state = 'submitted' where name = 'Submitted Co';
update public.companies set review_state = 'rejected'  where name = 'Rejected Co';

-- Seeded here, in the operator context, rather than beside assertion 7: by
-- that point the session is a Field Supervisor, who holds no insert role on
-- fx_rates and is refused by RLS before the assertion can run.
insert into public.fx_rates (tenant_id, currency, rate_to_base, valid_from, method)
  values (:'acme', 'USD', 3.75, '2026-01-01', 'manual');

-- ---------------------------------------------------------------------------
-- 1-3. the Viewer: approved only, in both directions
-- ---------------------------------------------------------------------------
select tests.authenticate_as('view@ao.example');
select is((select count(*) from public.companies where tenant_id = :'acme'),
          1::bigint,
          'a Viewer reads exactly one of the four companies');
select is((select name from public.companies where tenant_id = :'acme'),
          'Approved Co',
          'and it is the approved one -- the rule narrows, it does not blind');
select is((select count(*) from public.companies
            where tenant_id = :'acme'
              and review_state in ('draft','submitted','rejected')),
          0::bigint,
          'draft, submitted and rejected are invisible to them (rule 3)');

-- ---------------------------------------------------------------------------
-- 4-5. writers keep full visibility: the queue, the transition function and
-- the correction workflow all need non-approved rows.
-- ---------------------------------------------------------------------------
select tests.authenticate_as('an@ao.example');
select is((select count(*) from public.companies where tenant_id = :'acme'),
          4::bigint,
          'an Analyst still reads all four -- narrowing them would break the queue');
select tests.authenticate_as('own@ao.example');
select is((select count(*) from public.companies where tenant_id = :'acme'),
          4::bigint,
          'and so does an Owner');

-- ---------------------------------------------------------------------------
-- 6. the Field Supervisor is deliberately UNCHANGED. Rule 3 names Viewers;
-- a Field Supervisor submits records, so an approved-only rule would hide
-- their own submissions, and the question is entangled with the assigned scope
-- spec 008 owns. This assertion is a marker: when spec 008 settles their read
-- model it should change here, on purpose, not by accident.
-- ---------------------------------------------------------------------------
select tests.authenticate_as('fs@ao.example');
select is((select count(*) from public.companies where tenant_id = :'acme'),
          4::bigint,
          'a Field Supervisor''s visibility is unchanged -- deferred to spec 008, by decision');

-- ---------------------------------------------------------------------------
-- 7. fx_rates is excluded from the narrowing: review-exempt, and a Viewer who
-- could not read rates could not convert any price, which would break
-- v_prices_base_currency for the role that reads the dashboard.
-- ---------------------------------------------------------------------------
select tests.authenticate_as('view@ao.example');
select is((select count(*) from public.fx_rates where tenant_id = :'acme'),
          1::bigint,
          'a Viewer still reads fx_rates at draft -- it is review-exempt (spec 004 §4.12)');

-- ---------------------------------------------------------------------------
-- 8. the narrowing reaches every reviewable dimension, not just companies.
-- ---------------------------------------------------------------------------
select is((select count(*) from pg_policies
            where schemaname = 'public'
              and tablename in ('companies','products','features','prices','revenue',
                                'market_share','reviews','messaging','headcount',
                                'locations','store_images','campaigns','promotions')
              and policyname like '%_select'
              and qual like '%viewer%'),
          13::bigint,
          'all thirteen reviewable dimensions carry the narrowed select policy');

select * from finish();
rollback;
