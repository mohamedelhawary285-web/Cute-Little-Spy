-- pgTAP: v_review_queue — spec 005 T017, FR-014, research R8.

begin;
select plan(7);

select tests.create_user('own@q.example')  as owner  \gset
select tests.create_user('sub@q.example')  as sub    \gset
select tests.create_user('view@q.example') as viewer \gset
select tests.create_tenant('q-acme') as acme \gset
select tests.join(:'acme', :'owner',  'owner');
select tests.join(:'acme', :'sub',    'analyst');
select tests.join(:'acme', :'viewer', 'viewer');

select tests.act_as_operator();
insert into public.companies (tenant_id, kind, name, method) values
  (:'acme', 'own',        'Pending Co',  'manual'),
  (:'acme', 'competitor', 'Approved Co', 'manual'),
  (:'acme', 'competitor', 'Draft Co',    'manual');
update public.companies set review_state = 'approved' where name = 'Approved Co';
select id as pending from public.companies where name = 'Pending Co' \gset

-- Submitted through the real path, so the queue's submitter columns have
-- something to resolve.
select tests.authenticate_as('sub@q.example');
select app.transition_record('companies', :'pending', 'submitted');

-- ---------------------------------------------------------------------------
-- 1-4. the pending population, and only it
-- ---------------------------------------------------------------------------
select tests.authenticate_as('own@q.example');
select is((select count(*) from public.v_review_queue where tenant_id = :'acme'),
          1::bigint,
          'the queue holds the submitted record only');
select is((select entity_id from public.v_review_queue where tenant_id = :'acme'),
          :'pending'::uuid,
          'and it is the right record');
select is((select state::text from public.v_review_queue where tenant_id = :'acme'),
          'submitted', 'with its state');
select is((select submitted_by from public.v_review_queue where tenant_id = :'acme'),
          :'sub'::uuid,
          'and the submitter resolved from the earliest submitted entry');

-- ---------------------------------------------------------------------------
-- 5. an approved record is NOT in the queue: the queue is the pending surface,
-- and a record that has been decided has left it.
-- ---------------------------------------------------------------------------
select is((select count(*) from public.v_review_queue
            where tenant_id = :'acme' and state = 'approved'),
          0::bigint,
          'no approved record appears in the queue');

-- ---------------------------------------------------------------------------
-- 6. a Viewer querying the queue directly gets nothing. The route's role gate
-- is the first layer; this is the second, and it holds on its own -- every
-- queue row is non-approved, and migration 0032 narrowed a Viewer's base-table
-- reads to approved rows.
-- ---------------------------------------------------------------------------
select tests.authenticate_as('view@q.example');
select is((select count(*) from public.v_review_queue where tenant_id = :'acme'),
          0::bigint,
          'a Viewer reads an empty queue even without the route gate (Principle VI)');

-- ---------------------------------------------------------------------------
-- 7. the queue is security_invoker, like every other view here: a definer
-- view would serve one tenant's pending records to another's reviewer.
-- ---------------------------------------------------------------------------
select ok((select option_value = 'true'
             from pg_class c
             join pg_namespace n on n.oid = c.relnamespace
             cross join pg_options_to_table(c.reloptions)
            where n.nspname = 'public' and c.relname = 'v_review_queue'
              and option_name = 'security_invoker'),
          'v_review_queue is security_invoker');

select * from finish();
rollback;
