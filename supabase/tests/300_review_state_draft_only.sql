-- pgTAP: review_state is draft-only in spec 004 — T025, FR-006.
--
-- Two layers hold the rule: the column is withheld from every client write
-- grant (the first layer, refused at the privilege check), and
-- app.tg_review_state_draft_only() refuses any non-draft value even for a
-- context that holds the grant (the defence-in-depth layer behind it). Both
-- are asserted, in that order of strength.

begin;
select plan(6);

select tests.create_user('rs@mdr.example') as owner \gset
select tests.create_tenant('mdr-acme', 'active') as acme \gset
select tests.join(:'acme', :'owner', 'owner');

-- ---------------------------------------------------------------------------
-- 1-2. the guard fires even for a context that holds every privilege
-- ---------------------------------------------------------------------------
-- Run as the operator context: no grant layer can be what refuses these, so a
-- pass here proves the trigger is the refuser. The insert/update carries a
-- valid body otherwise (method='manual', required fields present).
select tests.act_as_operator();
select throws_ok(
  format($$insert into public.companies (tenant_id, kind, name, method, review_state)
          values (%L, 'own', 'Guard Co', 'manual', 'submitted')$$, :'acme'),
  'P0009'::char(5), NULL::text,
  'an insert setting review_state to a non-draft value is refused by the guard (P0009)'::text);
select throws_ok(
  format($$insert into public.companies (tenant_id, kind, name, method) values (%L, 'own', 'Guard Co', 'manual')$$, :'acme')
  || format($$; update public.companies set review_state = 'approved' where tenant_id = %L$$, :'acme'),
  'P0009'::char(5), NULL::text,
  'an update setting review_state is refused by the guard (P0009)'::text);

-- ---------------------------------------------------------------------------
-- 3. a client write naming the column is refused by the GRANT first
-- ---------------------------------------------------------------------------
select tests.authenticate_as('rs@mdr.example');
select throws_ok(
  format($$insert into public.companies (tenant_id, kind, name, method, review_state)
          values (%L, 'own', 'Client Co', 'manual', 'draft')$$, :'acme'),
  '42501'::char(5), NULL::text,
  'naming review_state at all is refused: the column carries no client write grant'::text);

-- ---------------------------------------------------------------------------
-- 4-5. the legitimate path: no review_state named, the row lands at draft
-- ---------------------------------------------------------------------------
select lives_ok(
  format($$insert into public.companies (tenant_id, kind, name, method)
          values (%L, 'own', 'Draft Co', 'manual')$$, :'acme'),
  'a write that does not name review_state succeeds');
select is((select review_state::text from public.companies
            where tenant_id = :'acme' and name = 'Draft Co'),
          'draft',
          'and the row is at draft, the only reachable state');

-- ---------------------------------------------------------------------------
-- 6. no client role holds a write grant on the column (any market-data table)
-- ---------------------------------------------------------------------------
select is((select count(*) from information_schema.column_privileges
            where table_schema = 'public'
              and table_name in ('companies','products','features','prices','revenue',
                                 'market_share','reviews','messaging','headcount',
                                 'locations','store_images','fx_rates')
              and column_name = 'review_state'
              and grantee in ('anon','authenticated','service_role')
              and privilege_type in ('INSERT','UPDATE')),
          0::bigint,
          'review_state carries no INSERT/UPDATE grant for any client role');

select * from finish();
rollback;
