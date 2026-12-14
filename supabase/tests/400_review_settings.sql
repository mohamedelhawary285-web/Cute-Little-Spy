-- pgTAP: the review lifecycle's tenant settings and the archive flag —
-- spec 005 T004, FR-011.
--
-- contracts/sql-interface.md §1: the `auto_approve_*` settings are "writable
-- only by the Owner route (grants to `authenticated` withheld; the definer
-- service path writes them)". That path is `app.set_auto_approval` (0051);
-- until 0051 all three columns were client-writable and `tenants_update`
-- admits Admins, so an Admin could switch auto-approval on, unaudited.
--
-- `ai_confidence_threshold` is NOT NULL default 0.90, not the nullable column
-- sql-interface §1 sketches: it was created by spec 001's 0005 (on `main`), and
-- 0028's header records that 005 kept that shape rather than re-adding it.
-- The 0–1 CHECK is the same either way. This file pins the shipped shape.

begin;
select plan(20);

select tests.create_tenant('rs-acme', 'active') as t \gset
select tests.create_user('ow@rs.example') as ow \gset
select tests.create_user('ad@rs.example') as ad \gset
select tests.join(:'t', :'ow', 'owner');
select tests.join(:'t', :'ad', 'admin');

-- 1-5. defaults: auto-approval cannot begin by accident (FR-011)
select is((select auto_approve_enabled from public.tenants where id = :'t'), false,
  'auto_approve_enabled defaults false');
select is((select auto_approve_dimensions from public.tenants where id = :'t'), '{}'::text[],
  'auto_approve_dimensions defaults empty');
select is((select ai_confidence_threshold from public.tenants where id = :'t'), 0.90::numeric,
  'ai_confidence_threshold defaults 0.90 (spec 001 0005 shape)');
select throws_ok(
  format('update public.tenants set ai_confidence_threshold = 1.5 where id = %L', :'t'),
  '23514'::char(5), NULL::text, 'ai_confidence_threshold above 1 is refused by the CHECK'::text);
select throws_ok(
  format('update public.tenants set auto_approve_dimensions = array[%L] where id = %L', 'nonsense', :'t'),
  '23514'::char(5), NULL::text, 'auto_approve_dimensions accepts only reviewable dimension names'::text);

-- 6. the NULL-element hole try_auto_approve's own comment records (0047): an
-- array holding NULL stored fine and made an unlisted dimension eligible.
select throws_ok(
  format('update public.tenants set auto_approve_dimensions = array[null]::text[] where id = %L', :'t'),
  '23514'::char(5), NULL::text, 'auto_approve_dimensions cannot hold a NULL element'::text);

-- 7-8. companies.archived_at: null by default, withheld from every client write
insert into public.companies (tenant_id, kind, name, country, method)
  values (:'t', 'competitor', 'Live Co', 'SA', 'manual') returning id as co \gset
select is((select archived_at from public.companies where id = :'co'), null::timestamptz,
  'companies.archived_at is null by default (live)');
select is(
  (select count(*) from information_schema.column_privileges
    where table_schema = 'public' and table_name = 'companies' and column_name = 'archived_at'
      and grantee in ('authenticated', 'anon') and privilege_type in ('INSERT', 'UPDATE')),
  0::bigint, 'companies.archived_at carries no client INSERT or UPDATE grant');

-- 9-11. no client write grant on the three auto-approval settings
select is(
  (select coalesce(array_agg(column_name::text order by column_name), '{}')
     from information_schema.column_privileges
    where table_schema = 'public' and table_name = 'tenants'
      and column_name in ('auto_approve_enabled', 'auto_approve_dimensions', 'ai_confidence_threshold')
      and grantee in ('authenticated', 'anon') and privilege_type = 'UPDATE'),
  '{}'::text[], 'no client UPDATE grant on any auto-approval setting');
select tests.authenticate_as('ow@rs.example');
select throws_ok(
  format('update public.tenants set auto_approve_enabled = true where id = %L', :'t'),
  '42501'::char(5), NULL::text, 'even an Owner cannot flip the setting by a direct UPDATE'::text);
select tests.authenticate_as('ad@rs.example');
select throws_ok(
  format('select app.set_auto_approval(%L, true, 0.95, array[%L])', :'t', 'prices'),
  '42501'::char(5), NULL::text, 'an Admin is refused by the definer helper (FR-011: Owner only)'::text);

-- 12-17. the Owner path, through the definer helper, is audited
select tests.act_as_operator();
select count(*) as audit_before from public.audit_log
 where tenant_id = :'t' and action = 'tenant.auto_approval_changed' \gset
select tests.authenticate_as('ow@rs.example');
select lives_ok(
  format('select app.set_auto_approval(%L, true, 0.95, array[%L, %L])', :'t', 'prices', 'features'),
  'an Owner enables auto-approval through app.set_auto_approval');
select tests.act_as_operator();
select is((select auto_approve_enabled from public.tenants where id = :'t'), true, 'the flag is on');
select is((select ai_confidence_threshold from public.tenants where id = :'t'), 0.95::numeric, 'the threshold is set');
select is((select auto_approve_dimensions from public.tenants where id = :'t'),
  array['features', 'prices']::text[], 'the dimensions are stored, sorted and de-duplicated');
select is((select count(*) from public.audit_log
            where tenant_id = :'t' and action = 'tenant.auto_approval_changed') - :audit_before,
  1::bigint, 'the enabling writes exactly one tenant.auto_approval_changed audit row');
select is(
  (select actor_id from public.audit_log
    where tenant_id = :'t' and action = 'tenant.auto_approval_changed' order by id desc limit 1),
  :'ow'::uuid, 'the audit row is attributed to the Owner');

-- 18-19. a NULL argument leaves that setting unchanged; a no-op writes nothing
select tests.authenticate_as('ow@rs.example');
select lives_ok(format('select app.set_auto_approval(%L, false, null, null)', :'t'),
  'an Owner disables auto-approval, leaving threshold and dimensions as they were');
select tests.act_as_operator();
select is(
  (select array[auto_approve_enabled::text, ai_confidence_threshold::text, auto_approve_dimensions::text]
     from public.tenants where id = :'t'),
  array['false', '0.95', '{features,prices}'],
  'only the flag changed');

-- 20. a non-member cannot reach the helper for another tenant
select tests.create_user('x@rs.example') as x \gset
select tests.authenticate_as('x@rs.example');
select throws_ok(
  format('select app.set_auto_approval(%L, true, null, null)', :'t'),
  '42501'::char(5), NULL::text, 'a non-member is refused'::text);

select * from finish();
rollback;
