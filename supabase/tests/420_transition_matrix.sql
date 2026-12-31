-- pgTAP: the lifecycle matrix and the two per-dimension guards —
-- spec 005 T009, FR-002/FR-003/FR-004/FR-007/FR-008.
-- Matrix per data-model.md §7; SQLSTATEs per contracts/sql-interface.md §3.
--
-- The guard assertions are the load-bearing ones. FR-002 says the transition
-- function is the ONLY writer of review_state, and that claim is only as good
-- as the discriminator behind it. The contract specified
-- `current_user <> session_user`; that is true for an ordinary request, since
-- a request reaches the authenticated role by `set local role authenticated`
-- from the connection role (015_connection_role.sql), so it would have waved
-- every client write through. Assertion 2 is what fails if anyone restores it.

begin;
select plan(24);

-- ---------------------------------------------------------------------------
-- Fixtures: a reviewer who is not the submitter, a submitter, and a Viewer.
-- ---------------------------------------------------------------------------
select tests.create_user('sub@tm.example')  as submitter \gset
select tests.create_user('rev@tm.example')  as reviewer  \gset
select tests.create_user('own@tm.example')  as owner     \gset
select tests.create_user('view@tm.example') as viewer    \gset
select tests.create_user('fs@tm.example')   as fs        \gset
select tests.create_tenant('tm-acme') as acme \gset
select tests.join(:'acme', :'owner',     'owner');
select tests.join(:'acme', :'submitter', 'analyst');
select tests.join(:'acme', :'reviewer',  'analyst');
select tests.join(:'acme', :'viewer',    'viewer');
select tests.join(:'acme', :'fs',        'field_supervisor');

-- Seeded as the table owner so the row starts at draft without needing a
-- client write path.
insert into public.companies (tenant_id, kind, name, method)
  values (:'acme', 'own', 'Subject Co', 'manual');
select id as co from public.companies where tenant_id = :'acme' \gset

-- A second tenant with a record of its own, for the cross-tenant assertion at
-- the end. Created HERE, while the session is still the migration role: after
-- the first authenticate_as below, RLS would refuse the insert.
select tests.create_tenant('tm-beta') as beta \gset
insert into public.companies (tenant_id, kind, name, method)
  values (:'beta', 'own', 'Beta Co', 'manual');
select id as bco from public.companies where tenant_id = :'beta' \gset

-- ---------------------------------------------------------------------------
-- 1-2. the immutability guard (FR-002). A client session cannot move
-- review_state, whatever its role -- not even an Owner.
-- ---------------------------------------------------------------------------
select tests.authenticate_as('own@tm.example');
select throws_ok(
  format($$update public.companies set review_state = 'approved' where id = %L$$, :'co'),
  '42501'::char(5), NULL::text,
  'an Owner cannot set review_state directly (tg_review_state_immutable)'::text);
select is((select review_state::text from public.companies where id = :'co'),
          'draft',
          'and the state did not move -- the guard is not advisory');

-- ---------------------------------------------------------------------------
-- 3-6. illegal transitions are refused P0011
-- ---------------------------------------------------------------------------
select throws_ok(
  format($$select app.transition_record('companies', %L, 'approved')$$, :'co'),
  'P0011'::char(5), NULL::text,
  'draft -> approved skips the lifecycle and is refused P0011'::text);
select throws_ok(
  format($$select app.transition_record('companies', %L, 'under_review')$$, :'co'),
  'P0011'::char(5), NULL::text,
  'draft -> under_review is refused: a record is claimed only once submitted'::text);
select throws_ok(
  format($$select app.transition_record('fx_rates', %L, 'submitted')$$, :'co'),
  'P0011'::char(5), NULL::text,
  'fx_rates is not a reviewable dimension -- it is review-exempt (spec 004 §4.12)'::text);
select throws_ok(
  $$select app.transition_record('companies', '00000000-0000-4000-8000-000000000000', 'submitted')$$,
  'P0002'::char(5), NULL::text,
  'an unknown record is no_data_found, indistinguishable from a cross-tenant id'::text);

-- ---------------------------------------------------------------------------
-- 7-9. the happy path: draft -> submitted -> under_review, each writing a
-- review entry and an audit row in the same transaction (FR-007).
-- ---------------------------------------------------------------------------
select tests.authenticate_as('sub@tm.example');
select lives_ok(
  format($$select app.transition_record('companies', %L, 'submitted')$$, :'co'),
  'the submitter submits the record');
select is((select review_state::text from public.companies where id = :'co'),
          'submitted',
          'and the record moved, through the function the guard permits');
select is((select count(*) from public.record_reviews
            where entity_id = :'co' and to_state = 'submitted'),
          1::bigint,
          'with exactly one review entry recorded');

-- ---------------------------------------------------------------------------
-- 10-11. the in-review row lock (FR-008): a submitted row is frozen to every
-- client session, including its own submitter asking for it back.
-- ---------------------------------------------------------------------------
select throws_ok(
  format($$update public.companies set name = 'Renamed' where id = %L$$, :'co'),
  '42501'::char(5), NULL::text,
  'the submitter cannot edit their own row while it is under review (FR-008)'::text);
select throws_ok(
  format($$delete from public.companies where id = %L$$, :'co'),
  '42501'::char(5), NULL::text,
  'nor delete it');

-- ---------------------------------------------------------------------------
-- 12-13. role gate (FR-004): a Viewer cannot claim a review; an Analyst can.
-- ---------------------------------------------------------------------------
select tests.authenticate_as('view@tm.example');
select throws_ok(
  format($$select app.transition_record('companies', %L, 'under_review')$$, :'co'),
  '42501'::char(5), NULL::text,
  'a Viewer cannot claim a review (FR-004)'::text);
select tests.authenticate_as('rev@tm.example');
select lives_ok(
  format($$select app.transition_record('companies', %L, 'under_review')$$, :'co'),
  'an Analyst claims it');

-- ---------------------------------------------------------------------------
-- 14-16. the self-approval ban (FR-005, P0012) and the reason requirement.
-- ---------------------------------------------------------------------------
select tests.authenticate_as('sub@tm.example');
select throws_ok(
  format($$select app.transition_record('companies', %L, 'approved')$$, :'co'),
  'P0012'::char(5), NULL::text,
  'the submitter cannot approve their own record, even as an Analyst (FR-005)'::text);
select tests.authenticate_as('rev@tm.example');
select throws_ok(
  format($$select app.transition_record('companies', %L, 'rejected')$$, :'co'),
  'P0011'::char(5), NULL::text,
  'a rejection without a reason is refused'::text);
select throws_ok(
  format($$select app.transition_record('companies', %L, 'correction_requested')$$, :'co'),
  'P0011'::char(5), NULL::text,
  'a correction request without a note is refused'::text);

-- ---------------------------------------------------------------------------
-- 17-18. a Field Supervisor's correction request is refused, and the message
-- says why: the scope model arrives with spec 008 (FR-006 is deferred, not
-- silently granted).
-- ---------------------------------------------------------------------------
select tests.authenticate_as('fs@tm.example');
select throws_ok(
  format($$select app.transition_record('companies', %L, 'correction_requested', 'please fix')$$, :'co'),
  '42501'::char(5), NULL::text,
  'a Field Supervisor cannot request a correction until spec 008 resolves scope'::text);
-- Read as the reviewer: since 0074 a supervisor does not see this record.
select tests.authenticate_as('rev@tm.example');
select is((select review_state::text from public.companies where id = :'co'),
          'under_review',
          'and the record is untouched by the refusal');

-- ---------------------------------------------------------------------------
-- 19-22. a reviewer who is neither submitter nor editor approves, and the
-- trail and audit row are both written (FR-007, SC-003).
-- ---------------------------------------------------------------------------
select tests.authenticate_as('rev@tm.example');
select lives_ok(
  format($$select app.transition_record('companies', %L, 'approved')$$, :'co'),
  'a reviewer who did not submit it approves the record');
select is((select review_state::text from public.companies where id = :'co'),
          'approved', 'and the record is approved');
select is((select count(*) from public.record_reviews where entity_id = :'co'),
          3::bigint,
          'the trail holds all three accepted transitions and none of the refused ones');
-- Read as the Owner: audit_log_select is Owner/Admin only, so an Analyst
-- counting zero here would mean "cannot see" rather than "was not written" --
-- a false pass for the assertion that matters most in this file.
select tests.authenticate_as('own@tm.example');
select is((select count(*) from public.audit_log
            where entity_id = :'co' and action like 'review.%'),
          3::bigint,
          'and one audit row per accepted transition (FR-007)');

-- ---------------------------------------------------------------------------
-- 23-24. a cross-tenant id is answered exactly as an absent one (migration
-- 0056). The tenant-B record exists, but this caller is not a member of B, so
-- the answer must be P0002 with no tenant id in it -- not 42501, which named
-- the foreign tenant and confirmed the id existed.
-- ---------------------------------------------------------------------------
select tests.authenticate_as('own@tm.example');
select throws_ok(
  format($$select app.transition_record('companies', %L, 'submitted')$$, :'bco'),
  'P0002'::char(5), 'transition_record: no such record'::text,
  'a cross-tenant id is no_data_found and names no tenant'::text);
-- Back to the migration role to read tenant B's row: as A's owner, RLS would
-- hide it and the assertion below would compare NULL with 'draft'.
reset role;
select is((select review_state::text from public.companies where id = :'bco'),
          'draft', 'and tenant B''s record is untouched');

select * from finish();
rollback;
