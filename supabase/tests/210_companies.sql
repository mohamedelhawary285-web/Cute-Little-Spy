-- pgTAP: companies — T005/T006. Four-policy RLS, tenant_id immutability, the
-- provenance block, and the partial-unique own-company rule. Fields per
-- data-model.md §4.1 (companies.kind, companies.name, companies.country) and §2.

begin;
select plan(16);

select tests.create_user('own@mdc.example')  as owner \gset
select tests.create_user('rival@mdc.example') as rival \gset
select tests.create_tenant('mdc-acme', 'active')  as acme  \gset
select tests.create_tenant('mdc-other', 'active') as other \gset
select tests.join(:'acme',  :'owner', 'owner');
select tests.join(:'other', :'rival', 'owner');

-- ---------------------------------------------------------------------------
-- 1-2. exactly four policies, named by convention, each TO authenticated
-- ---------------------------------------------------------------------------
select is((select count(*) from pg_policies
            where schemaname = 'public' and tablename = 'companies'),
          4::bigint,
          'companies carries exactly four RLS policies');
select is((select count(*) from pg_policies
            where schemaname = 'public' and tablename = 'companies'
              and policyname in ('companies_select','companies_insert',
                                 'companies_update','companies_delete')
              and roles = array['authenticated']::name[]),
          4::bigint,
          'the four policies are named by convention and TO authenticated');

-- ---------------------------------------------------------------------------
-- 3-5. isolation: another tenant's rows are invisible and unwritable
-- ---------------------------------------------------------------------------
select tests.authenticate_as('rival@mdc.example');
select lives_ok(
  format($$insert into public.companies (tenant_id, kind, name, method)
          values (%L, 'own', 'Rival Co', 'manual')$$, :'other'),
  'a member can write to their own tenant');
select is((select count(*) from public.companies where tenant_id = :'acme'),
          0::bigint,
          'another tenant''s companies are invisible');
select throws_ok(
  format($$insert into public.companies (tenant_id, kind, name, method)
          values (%L, 'own', 'Smuggled Co', 'manual')$$, :'acme'),
  '42501'::char(5), NULL::text,
  'a non-member cannot insert into another tenant''s companies');

-- ---------------------------------------------------------------------------
-- 6-7. the registry works, and tenant_id cannot be moved
-- ---------------------------------------------------------------------------
select tests.authenticate_as('own@mdc.example');
select lives_ok(
  format($$insert into public.companies (tenant_id, kind, name, method)
          values (%L, 'own', 'Own Co', 'manual')$$, :'acme'),
  'the own company is created');
select throws_ok(
  format($$update public.companies set tenant_id = %L where tenant_id = %L$$,
         :'other', :'acme'),
  '42501'::char(5), NULL::text,
  'tenant_id is immutable (house rule 4)');

-- ---------------------------------------------------------------------------
-- 8. at most one own company per tenant — the partial unique index
-- ---------------------------------------------------------------------------
select throws_ok(
  format($$insert into public.companies (tenant_id, kind, name, method)
          values (%L, 'own', 'Second Own', 'manual')$$, :'acme'),
  '23505'::char(5), NULL::text,
  'a second kind=''own'' company is refused (companies_own_unique_per_tenant)'::text);

-- ---------------------------------------------------------------------------
-- 9-11. column checks: kind, country shape, name presence
-- ---------------------------------------------------------------------------
select throws_ok(
  format($$insert into public.companies (tenant_id, kind, name, method)
          values (%L, 'partner', 'Bad Kind', 'manual')$$, :'acme'),
  '23514'::char(5), NULL::text,
  'kind accepts only own and competitor');
select throws_ok(
  format($$insert into public.companies (tenant_id, kind, name, country, method)
          values (%L, 'competitor', 'Bad Country', 'saad', 'manual')$$, :'acme'),
  '23514'::char(5), NULL::text,
  'country must match ^[A-Z]{2}$');
select throws_ok(
  format($$insert into public.companies (tenant_id, kind, method)
          values (%L, 'competitor', 'manual')$$, :'acme'),
  '23502'::char(5), NULL::text,
  'name is required');

-- ---------------------------------------------------------------------------
-- 12-14. the provenance block: method is manual-only here, and the
-- method/confidence and method/source_upload_id invariants hold
-- ---------------------------------------------------------------------------
select throws_ok(
  format($$insert into public.companies (tenant_id, kind, name, method)
          values (%L, 'competitor', 'AI Co', 'ai')$$, :'acme'),
  'P0010'::char(5), NULL::text,
  'method=''ai'' is refused by tg_method_manual_only until spec 006 (P0010)'::text);
select throws_ok(
  format($$insert into public.companies (tenant_id, kind, name, method, confidence)
          values (%L, 'competitor', 'Confident Co', 'manual', 0.9)$$, :'acme'),
  '23514'::char(5), NULL::text,
  'method=''manual'' forces confidence to be null');
select throws_ok(
  format($$insert into public.companies (tenant_id, kind, name, method, source_upload_id)
          values (%L, 'competitor', 'Sourced Co', 'manual',
                  gen_random_uuid())$$, :'acme'),
  '23514'::char(5), NULL::text,
  'method=''manual'' forces source_upload_id to be null');

-- ---------------------------------------------------------------------------
-- 15-16. the write-role set: a Viewer's update matches no row
-- ---------------------------------------------------------------------------
select tests.create_user('view@mdc.example') as viewer \gset
select tests.join(:'acme', :'viewer', 'viewer');
select tests.authenticate_as('view@mdc.example');
select lives_ok(
  format($$update public.companies set name = 'Hijacked' where tenant_id = %L$$, :'acme'),
  'a Viewer''s update matches no row rather than raising');
-- Read back as the Owner, not the Viewer. Since spec 005 migration 0032 a
-- Viewer sees approved rows only, and this row is at draft, so a read-back as
-- the Viewer would return NULL -- which would pass for "not 'Hijacked'" while
-- actually proving nothing about whether the update landed. The owner can see
-- the row, so this asserts what it says it does.
select tests.authenticate_as('own@mdc.example');
select is((select name from public.companies where tenant_id = :'acme' and kind = 'own'),
          'Own Co',
          'and the own company is unchanged');

select * from finish();
rollback;
