-- pgTAP: an edit of a record that is not approved is written to its history,
-- so the last editor of a pending record cannot approve it -- spec 015 T123,
-- A36, Constitution X (migration 0062).
--
-- `430_self_approval_scope.sql` holds the ban against the SUBMITTER and the
-- resubmitter. This file holds it against the last EDITOR of a draft, who
-- until 0062 left no trace that app.transition_record could read.
--
-- Everything here runs in one transaction, and that is part of the test: the
-- review marker of 0047 stays set from the first transition to the end, so a
-- trigger that skipped on the marker would miss every edit after it.

begin;
select plan(30);

select tests.create_tenant('dh-acme', 'active') as t \gset
select tests.create_tenant('dh-audit', 'active') as aud \gset
select tests.create_tenant('dh-other', 'active') as other \gset
select tests.create_user('ow@dh.example') as ow \gset
select tests.create_user('an@dh.example') as an \gset
select tests.create_user('an2@dh.example') as an2 \gset
select tests.create_user('ot@dh.example') as ot \gset
select tests.join(:'t', :'ow', 'owner');
select tests.join(:'t', :'an', 'analyst');
select tests.join(:'t', :'an2', 'analyst');
select tests.join(:'aud', :'ow', 'owner');
select tests.join(:'other', :'ot', 'owner');
update public.tenants set approved_edit_policy = 'allow_with_audit' where id = :'aud';

insert into public.companies (tenant_id, kind, name, country, method)
  values (:'t', 'competitor', 'Draft', 'SA', 'manual') returning id as c \gset
insert into public.companies (tenant_id, kind, name, country, method)
  values (:'t', 'competitor', 'Corrected', 'SA', 'manual') returning id as c_re \gset
insert into public.companies (tenant_id, kind, name, country, method, review_state)
  values (:'aud', 'competitor', 'Audited', 'SA', 'manual', 'approved') returning id as c_aud \gset
insert into public.products (tenant_id, company_id, name, sku, method)
  values (:'t', :'c', 'Chips', 'DH-1', 'manual') returning id as p \gset

-- ---------------------------------------------------------------------------
-- 1-3. coverage
-- ---------------------------------------------------------------------------
-- Read from the catalogue, so a new reviewable table without the trigger
-- fails here. fx_rates is review-exempt (spec 004 §4.12).
select results_eq(
  $$select c.relname::text collate "C"
      from pg_catalog.pg_class c
      join pg_catalog.pg_attribute a on a.attrelid = c.oid and a.attname = 'review_state'
     where c.relnamespace = 'public'::regnamespace and c.relkind = 'r'
       and c.relname <> 'fx_rates'
     order by 1$$,
  $$select tgrelid::regclass::text collate "C"
      from pg_catalog.pg_trigger
     where tgfoid = 'app.tg_draft_edit_history()'::regprocedure
       and not tgisinternal and tgenabled = 'O'
     order by 1$$,
  'every reviewable table records draft edits');
select ok(not has_function_privilege('authenticated', 'app.tg_draft_edit_history()', 'EXECUTE'),
  'a signed-in user cannot call the trigger function');
select ok(not has_function_privilege('anon', 'app.tg_draft_edit_history()', 'EXECUTE'),
  'nor can a visitor');

-- ---------------------------------------------------------------------------
-- 4-10. what one edit writes
-- ---------------------------------------------------------------------------
select tests.authenticate_as('an@dh.example');
select is((select count(*) from public.record_history where tenant_id = :'t'), 0::bigint,
  'creating a record writes no version');
select lives_ok(
  format($$update public.companies set notes = 'first' where id = %L$$, :'c'),
  'an Analyst edits a draft');
select results_eq(
  format($$select version_no, editor_id, entity_type::text, reason,
                  "before" ->> 'notes', "after" ->> 'notes'
             from public.record_history where entity_id = %L$$, :'c'),
  format($$values (1, %L::uuid, 'companies', 'Draft edit', null::text, 'first')$$, :'an'),
  'it writes one version, with the editor and both values');
select lives_ok(
  format($$update public.companies set notes = 'first' where id = %L$$, :'c'),
  'saving the same value again is allowed');
select is((select count(*) from public.record_history where entity_id = :'c'), 1::bigint,
  'and writes no version, because nothing changed');
update public.companies set notes = 'second' where id = :'c';
select results_eq(
  format($$select version_no, "before" ->> 'notes', "after" ->> 'notes'
             from public.record_history where entity_id = %L order by version_no$$, :'c'),
  $$values (1, null::text, 'first'), (2, 'first', 'second')$$,
  'the next edit is the next version');
update public.products set category = 'Snacks' where id = :'p';
select results_eq(
  format($$select version_no, entity_type::text, "after" ->> 'category',
                  ("after" ->> 'category_id') is not null
             from public.record_history where entity_id = %L$$, :'p'),
  $$values (1, 'products', 'Snacks', true)$$,
  'a product edit writes one version, with the category the database resolved');

-- ---------------------------------------------------------------------------
-- 11-17. the last editor cannot decide, and someone else can
-- ---------------------------------------------------------------------------
-- The Owner submits and claims, so the submitter ban cannot be what refuses
-- the Analyst.
select tests.authenticate_as('ow@dh.example');
select app.transition_record('companies', :'c', 'submitted');
select app.transition_record('companies', :'c', 'under_review');
select is((select count(*) from public.record_history where entity_id = :'c'), 2::bigint,
  'a change of review state writes no version');
select tests.authenticate_as('an@dh.example');
select throws_ok(format($$select app.transition_record('companies', %L, 'approved')$$, :'c'),
  'P0012'::char(5), NULL::text, 'the last editor cannot approve the record'::text);
select throws_ok(format($$select app.transition_record('companies', %L, 'rejected', 'no')$$, :'c'),
  'P0012'::char(5), NULL::text, 'nor reject it'::text);
select tests.authenticate_as('an2@dh.example');
select lives_ok(format($$select app.transition_record('companies', %L, 'approved')$$, :'c'),
  'a reviewer who neither submitted nor edited it can approve');

-- An approved edit keeps writing its own version, and only that one.
select app.edit_approved_record('companies', :'c', '{"notes": "third"}'::jsonb, 'price list');
select results_eq(
  format($$select version_no, editor_id, reason from public.record_history
            where entity_id = %L order by version_no$$, :'c'),
  format($$values (1, %1$L::uuid, 'Draft edit'), (2, %1$L::uuid, 'Draft edit'),
                  (3, %2$L::uuid, 'price list')$$, :'an', :'an2'),
  'an approved edit that reopens the review writes exactly one version, in sequence');
select throws_ok(format($$select app.transition_record('companies', %L, 'approved')$$, :'c'),
  'P0012'::char(5), NULL::text, 'and its editor cannot approve it either'::text);
select tests.authenticate_as('ow@dh.example');
select app.edit_approved_record('companies', :'c_aud', '{"notes": "audited"}'::jsonb, 'typo');
select results_eq(
  format($$select version_no, reason from public.record_history where entity_id = %L$$, :'c_aud'),
  $$values (1, 'typo')$$,
  'an approved edit under allow_with_audit writes exactly one version');

-- ---------------------------------------------------------------------------
-- 18-22. an edit during a correction
-- ---------------------------------------------------------------------------
select tests.authenticate_as('an2@dh.example');
select app.transition_record('companies', :'c_re', 'submitted');
select tests.authenticate_as('ow@dh.example');
select app.transition_record('companies', :'c_re', 'under_review');
select app.transition_record('companies', :'c_re', 'correction_requested', 'fix the name');
select tests.act_as_operator();
select ok(app.review_write_intent(),
  'the review marker is still set in this transaction');
select tests.authenticate_as('an@dh.example');
update public.companies set name = 'Corrected name' where id = :'c_re';
select results_eq(
  format($$select version_no, editor_id from public.record_history where entity_id = %L$$, :'c_re'),
  format($$values (1, %L::uuid)$$, :'an'),
  'and an edit after it is recorded all the same');
select tests.authenticate_as('an2@dh.example');
select app.transition_record('companies', :'c_re', 'resubmitted');
select tests.authenticate_as('an@dh.example');
select throws_ok(format($$select app.transition_record('companies', %L, 'approved')$$, :'c_re'),
  'P0012'::char(5), NULL::text, 'the person who made the correction cannot approve it'::text);
select tests.authenticate_as('an2@dh.example');
select throws_ok(format($$select app.transition_record('companies', %L, 'approved')$$, :'c_re'),
  'P0012'::char(5), NULL::text, 'nor can the person who resubmitted it'::text);
select tests.authenticate_as('ow@dh.example');
select lives_ok(format($$select app.transition_record('companies', %L, 'approved')$$, :'c_re'),
  'the Owner, who did neither, can');

-- ---------------------------------------------------------------------------
-- 23-28. who may touch the history
-- ---------------------------------------------------------------------------
select throws_ok(
  format($$insert into public.record_history
             (tenant_id, entity_type, entity_id, version_no, "before", "after", editor_id)
           values (%L, 'companies', %L, 9, '{}', '{}', %L)$$, :'t', :'c', :'an2'),
  '42501'::char(5), NULL::text, 'an Owner cannot add a version by hand'::text);
select throws_ok(
  format($$update public.record_history set editor_id = %L where entity_id = %L$$, :'an2', :'c'),
  '42501'::char(5), NULL::text, 'nor change who made one'::text);
select throws_ok(
  format($$delete from public.record_history where entity_id = %L$$, :'c'),
  '42501'::char(5), NULL::text, 'nor delete one'::text);
select tests.authenticate_as('ot@dh.example');
select is((select count(*) from public.record_history where tenant_id = :'t'), 0::bigint,
  'another customer sees none of it');
select is_empty(
  format($$update public.companies set notes = 'x' where id = %L returning id$$, :'c'),
  'and cannot edit the record');
select tests.act_as_operator();
select is((select count(*) from public.record_history where entity_id = :'c'), 3::bigint,
  'so that attempt wrote no version');

-- ---------------------------------------------------------------------------
-- 29-30. a change with no user behind it
-- ---------------------------------------------------------------------------
-- A job is nobody's edit. Recording it with an empty editor would hide the
-- last person who edited the record.
update public.products set name = 'Crisps' where id = :'p';
select is((select count(*) from public.record_history where entity_id = :'p'), 1::bigint,
  'a system change writes no version');
select is((select editor_id from public.record_history where entity_id = :'p'
            order by version_no desc limit 1), :'an'::uuid,
  'so the last person who edited the record is still known');

select * from finish();
rollback;
