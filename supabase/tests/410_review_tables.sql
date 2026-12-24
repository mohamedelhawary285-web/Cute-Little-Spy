-- pgTAP: the two review tables — spec 005 T006, data-model §3–§4.
--
-- `record_reviews` and `record_history` are written only by the definer
-- lifecycle functions (`app.transition_record`, `app.edit_approved_record`,
-- `app.delete_approved_record`). No client may write either, in any role, and
-- the house rules of spec 001 data-model §1 apply to both.

begin;
select plan(24);

-- 1-4. columns
select columns_are('public', 'record_reviews',
  array['id','tenant_id','entity_type','entity_id','actor_id','actor_type',
        'from_state','to_state','reason','created_at'],
  'record_reviews has exactly the data-model §3 columns');
select columns_are('public', 'record_history',
  array['id','tenant_id','entity_type','entity_id','version_no','before','after',
        'editor_id','reason','created_at'],
  'record_history has exactly the data-model §4 columns');
select col_type_is('public', 'record_reviews', 'entity_type', 'app', 'reviewable_dimension',
  'record_reviews.entity_type is the reviewable_dimension domain');
select col_type_is('public', 'record_history', 'entity_type', 'app', 'reviewable_dimension',
  'record_history.entity_type is the reviewable_dimension domain');

-- 5. the entity_type CHECK (via the domain) refuses a non-dimension
select throws_ok(
  $$select 'regions'::app.reviewable_dimension$$,
  '23514'::char(5), NULL::text,
  'entity_type accepts only the thirteen reviewable dimensions'::text);

-- 6-15. house rules, per table
select ok((select relrowsecurity from pg_class where oid = 'public.record_reviews'::regclass),
  'record_reviews: RLS enabled');
select ok((select relrowsecurity from pg_class where oid = 'public.record_history'::regclass),
  'record_history: RLS enabled');
select policies_are('public', 'record_reviews',
  array['record_reviews_select','record_reviews_insert','record_reviews_update','record_reviews_delete'],
  'record_reviews: exactly the four conventional policies');
select policies_are('public', 'record_history',
  array['record_history_select','record_history_insert','record_history_update','record_history_delete'],
  'record_history: exactly the four conventional policies');
select is(
  (select array_agg(cmd || ':' || coalesce(qual, with_check) order by cmd)
     from pg_policies where tablename = 'record_reviews' and cmd <> 'SELECT'),
  array['DELETE:false','INSERT:false','UPDATE:false'],
  'record_reviews: insert, update and delete are denied outright');
select is(
  (select array_agg(cmd || ':' || coalesce(qual, with_check) order by cmd)
     from pg_policies where tablename = 'record_history' and cmd <> 'SELECT'),
  array['DELETE:false','INSERT:false','UPDATE:false'],
  'record_history: insert, update and delete are denied outright');
select has_trigger('public', 'record_reviews', 'tg_record_reviews_tenant_id_immutable',
  'record_reviews: tenant_id is immutable');
select has_trigger('public', 'record_history', 'tg_record_history_tenant_id_immutable',
  'record_history: tenant_id is immutable');
select has_index('public', 'record_reviews', 'record_reviews_tenant_entity_idx',
  'record_reviews: tenant-leading index on the entity');
select has_index('public', 'record_history', 'record_history_tenant_entity_version_idx',
  'record_history: tenant-leading index on the entity and version');

-- 16-17. no client write grant, in any form
select is(
  (select count(*) from information_schema.column_privileges
    where table_schema = 'public' and table_name in ('record_reviews','record_history')
      and grantee in ('authenticated','anon') and privilege_type in ('INSERT','UPDATE')),
  0::bigint, 'no client INSERT or UPDATE grant on either table');
select is(
  (select count(*) from information_schema.table_privileges
    where table_schema = 'public' and table_name in ('record_reviews','record_history')
      and grantee in ('authenticated','anon') and privilege_type in ('INSERT','UPDATE','DELETE','TRUNCATE')),
  0::bigint, 'no client table-level write grant on either table');

-- 18-24. behaviour: who reads, and nobody writes
select tests.create_tenant('rt-acme', 'active') as t \gset
select tests.populate_tenant(:'t');
select tests.create_user('an@rt.example') as an \gset
select tests.create_user('vw@rt.example') as vw \gset
select tests.create_user('fs@rt.example') as fs \gset
select tests.join(:'t', :'an', 'analyst');
select tests.join(:'t', :'vw', 'viewer');
select tests.join(:'t', :'fs', 'field_supervisor');

select tests.authenticate_as('an@rt.example');
select is((select count(*) from public.record_reviews where tenant_id = :'t'), 1::bigint,
  'an Analyst reads the tenant''s review entries');
select is((select count(*) from public.record_history where tenant_id = :'t'), 1::bigint,
  'an Analyst reads the tenant''s edit history');
select throws_ok(
  format($$insert into public.record_reviews (tenant_id, entity_type, entity_id, to_state)
           values (%L, 'companies', gen_random_uuid(), 'approved')$$, :'t'),
  '42501'::char(5), NULL::text, 'an Analyst cannot forge a review entry'::text);
select is(tests.dml_outcome(format('delete from public.record_history where tenant_id = %L', :'t'), null),
  'denied:42501', 'an Analyst cannot delete edit history');

select tests.authenticate_as('vw@rt.example');
select is((select count(*) from public.record_reviews where tenant_id = :'t'), 0::bigint,
  'a Viewer reads no review entry');
select tests.authenticate_as('fs@rt.example');
select is((select count(*) from public.record_history where tenant_id = :'t'), 0::bigint,
  'a Field Supervisor reads no edit history');

select tests.act_as_operator();
select is((select count(*) from public.record_reviews where tenant_id = :'t'), 1::bigint,
  'nothing was written by any client attempt');

select * from finish();
rollback;
