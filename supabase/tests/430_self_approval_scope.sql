-- pgTAP: the self-approval ban and the role limits on deciding — spec 005
-- T009, FR-004, FR-005, FR-006, SC-004.
--
-- `420_transition_matrix.sql` walks the lifecycle's legal and illegal pairs.
-- This file is about WHO: the submitter or last editor never decides their own
-- record, for Owner, Admin and Analyst alike, on first submission and after a
-- resubmission (evaluated against the RESUBMITTER); a Field Supervisor never
-- approves; and a record in review cannot be edited or deleted from a client
-- session by anyone, its submitter included.
--
-- ONE CLAUSE IS A TODO, NOT A PASS. T009 requires that an in-scope Field
-- Supervisor CAN request a correction (FR-004, FR-006, US1 scenario 4). FR-006's
-- scope test needs a record's store, which arrives with field observations in
-- spec 008; until then `app.transition_record` refuses every Field Supervisor
-- correction with a message saying so, and `420` asserts that refusal. The
-- positive case is written below inside pgTAP's `todo`, so it runs, reports,
-- and turns into a plain failure-to-fix the moment spec 008 lands.
--
-- "A submitted field observation cannot be edited or deleted by its submitter"
-- is exercised with an Analyst as the submitter. A Field Supervisor's own
-- records (0074) are `574_supervisor_scope.sql`'s, and the guard — `app.tg_reviewed_row_lock`
-- — is the same function whoever submitted.

begin;
select plan(19);

select tests.create_tenant('sa-acme', 'active') as t \gset
select tests.create_user('ow@sa.example') as ow \gset
select tests.create_user('ad@sa.example') as ad \gset
select tests.create_user('an@sa.example') as an \gset
select tests.create_user('an2@sa.example') as an2 \gset
select tests.create_user('fs@sa.example') as fs \gset
select tests.join(:'t', :'ow', 'owner');
select tests.join(:'t', :'ad', 'admin');
select tests.join(:'t', :'an', 'analyst');
select tests.join(:'t', :'an2', 'analyst');
select tests.join(:'t', :'fs', 'field_supervisor');
insert into public.regions (tenant_id, name_en, name_ar, country)
  values (:'t', 'North', 'شمال', 'SA') returning id as region \gset
insert into public.user_assignments (tenant_id, user_id, scope_type, region_id)
  values (:'t', :'fs', 'region', :'region');

-- One draft per case, created by the operator.
insert into public.companies (tenant_id, kind, name, country, method)
  values (:'t', 'competitor', 'By owner', 'SA', 'manual') returning id as c_ow \gset
insert into public.companies (tenant_id, kind, name, country, method)
  values (:'t', 'competitor', 'By admin', 'SA', 'manual') returning id as c_ad \gset
insert into public.companies (tenant_id, kind, name, country, method)
  values (:'t', 'competitor', 'By analyst', 'SA', 'manual') returning id as c_an \gset
insert into public.companies (tenant_id, kind, name, country, method)
  values (:'t', 'competitor', 'Resubmitted', 'SA', 'manual') returning id as c_re \gset
insert into public.companies (tenant_id, kind, name, country, method)
  values (:'t', 'competitor', 'For the supervisor', 'SA', 'manual') returning id as c_fs \gset

-- 1-6. the ban on first submission, for each of the three deciding roles:
-- the submitter submits and claims, then may neither approve nor reject.
select tests.authenticate_as('ow@sa.example');
select app.transition_record('companies', :'c_ow', 'submitted');
select app.transition_record('companies', :'c_ow', 'under_review');
select throws_ok(format($$select app.transition_record('companies', %L, 'approved')$$, :'c_ow'),
  'P0012'::char(5), NULL::text, 'an Owner cannot approve a record they submitted'::text);
select throws_ok(format($$select app.transition_record('companies', %L, 'rejected', 'no')$$, :'c_ow'),
  'P0012'::char(5), NULL::text, 'an Owner cannot reject a record they submitted'::text);

select tests.authenticate_as('ad@sa.example');
select app.transition_record('companies', :'c_ad', 'submitted');
select app.transition_record('companies', :'c_ad', 'under_review');
select throws_ok(format($$select app.transition_record('companies', %L, 'approved')$$, :'c_ad'),
  'P0012'::char(5), NULL::text, 'an Admin cannot approve a record they submitted'::text);
select throws_ok(format($$select app.transition_record('companies', %L, 'rejected', 'no')$$, :'c_ad'),
  'P0012'::char(5), NULL::text, 'an Admin cannot reject a record they submitted'::text);

select tests.authenticate_as('an@sa.example');
select app.transition_record('companies', :'c_an', 'submitted');
select app.transition_record('companies', :'c_an', 'under_review');
select throws_ok(format($$select app.transition_record('companies', %L, 'approved')$$, :'c_an'),
  'P0012'::char(5), NULL::text, 'an Analyst cannot approve a record they submitted'::text);
select throws_ok(format($$select app.transition_record('companies', %L, 'rejected', 'no')$$, :'c_an'),
  'P0012'::char(5), NULL::text, 'an Analyst cannot reject a record they submitted'::text);

-- 7-9. after a resubmission the ban is evaluated against the RESUBMITTER.
-- an submits, the owner claims and asks for a correction, an2 resubmits.
select app.transition_record('companies', :'c_re', 'submitted');
select tests.authenticate_as('ow@sa.example');
select app.transition_record('companies', :'c_re', 'under_review');
select app.transition_record('companies', :'c_re', 'correction_requested', 'fix the name');
select tests.authenticate_as('an2@sa.example');
select app.transition_record('companies', :'c_re', 'resubmitted');
select throws_ok(format($$select app.transition_record('companies', %L, 'approved')$$, :'c_re'),
  'P0012'::char(5), NULL::text, 'after a resubmission, the resubmitter cannot approve'::text);
select is((select review_state::text from public.companies where id = :'c_re'), 'resubmitted',
  'and the refused approval changed nothing');
select tests.authenticate_as('ow@sa.example');
select lives_ok(format($$select app.transition_record('companies', %L, 'approved')$$, :'c_re'),
  'a reviewer who neither resubmitted nor last edited it can approve');

-- 10-12. a Field Supervisor never approves, in or out of scope
select tests.authenticate_as('an@sa.example');
select app.transition_record('companies', :'c_fs', 'submitted');
select tests.authenticate_as('ow@sa.example');
select app.transition_record('companies', :'c_fs', 'under_review');
select tests.authenticate_as('fs@sa.example');
select throws_ok(format($$select app.transition_record('companies', %L, 'approved')$$, :'c_fs'),
  '42501'::char(5), NULL::text, 'a Field Supervisor holding a live assignment cannot approve'::text);
select tests.act_as_operator();
update public.user_assignments set revoked_at = now() where tenant_id = :'t' and user_id = :'fs';
select tests.authenticate_as('fs@sa.example');
select throws_ok(format($$select app.transition_record('companies', %L, 'approved')$$, :'c_fs'),
  '42501'::char(5), NULL::text, 'a Field Supervisor with no assignment cannot approve either'::text);
select throws_ok(format($$select app.transition_record('companies', %L, 'rejected', 'no')$$, :'c_fs'),
  '42501'::char(5), NULL::text, 'a Field Supervisor cannot reject'::text);

-- 13. TODO until spec 008: an in-scope Field Supervisor requests a correction
select tests.act_as_operator();
update public.user_assignments set revoked_at = null where tenant_id = :'t' and user_id = :'fs';
select tests.authenticate_as('fs@sa.example');
select * from todo('FR-006 scope-to-store resolution arrives with spec 008 field observations', 1);
select lives_ok(
  format($$select app.transition_record('companies', %L, 'correction_requested', 'recheck shelf price')$$, :'c_fs'),
  'an in-scope Field Supervisor can request a correction (US1 scenario 4)');

-- 14-15. a submitted record cannot be edited or deleted by its submitter
select tests.authenticate_as('an@sa.example');
select throws_ok(format($$update public.companies set notes = 'sneaky' where id = %L$$, :'c_an'),
  '42501'::char(5), NULL::text, 'the submitter cannot edit a record under review'::text);
select throws_ok(format($$delete from public.companies where id = %L$$, :'c_an'),
  '42501'::char(5), NULL::text, 'the submitter cannot delete a record under review'::text);

-- 16. a direct client write of review_state is refused (no column grant;
-- `tg_review_state_immutable` is the backstop 420 holds)
select throws_ok(format($$update public.companies set review_state = 'approved' where id = %L$$, :'c_an'),
  '42501'::char(5), NULL::text, 'a client cannot write review_state directly'::text);

-- 17-19. in-review rows are frozen for every client path, Owner included
select tests.authenticate_as('ow@sa.example');
select throws_ok(format($$update public.companies set notes = 'x' where id = %L$$, :'c_ow'),
  '42501'::char(5), NULL::text, 'an Owner cannot edit an under_review record from a client session'::text);
select throws_ok(format($$delete from public.companies where id = %L$$, :'c_ow'),
  '42501'::char(5), NULL::text, 'an Owner cannot delete an under_review record from a client session'::text);
select tests.act_as_operator();
select is(
  (select array_agg(review_state::text order by name) from public.companies where tenant_id = :'t'),
  array['under_review','under_review','under_review','under_review','approved'],
  'every record is where the legal transitions left it');

select * from finish();
rollback;
