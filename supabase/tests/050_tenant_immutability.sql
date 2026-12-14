-- pgTAP: a row can never move between tenants — spec 001 T039, FR-001.
--
-- `update … set tenant_id = <other>` must fail on EVERY tenant-owned table.
-- Run as the migration role, which bypasses RLS and holds every grant, so the
-- only thing that can refuse the move is `app.tg_tenant_id_immutable` itself:
-- a pass here is the trigger, not a policy or a missing grant standing in for
-- it. A client-side attempt is covered by the grant and policy sweeps in 030.
-- Table-driven over the catalogue, so a table added later is checked the day
-- it lands.

begin;
select plan(5);

select tests.create_tenant('imm-a', 'active') as tenant_a \gset
select tests.create_tenant('imm-b', 'active') as tenant_b \gset
select tests.populate_tenant(:'tenant_a');
select is(tests.tables_without_rows(:'tenant_a'), '{}'::text[],
  'tenant A holds a real row in every tenant-owned table, so every move below has a row to move');

-- 2. The structural half: the trigger is attached to every tenant-owned table.
select is(
  (select coalesce(array_agg(t order by t), '{}') from tests.tenant_tables() t
    where not exists (
      select 1 from pg_trigger tg
        join pg_class c on c.oid = tg.tgrelid
        join pg_namespace n on n.oid = c.relnamespace
        join pg_proc p on p.oid = tg.tgfoid
       where n.nspname = 'public' and c.relname = t
         and p.proname = 'tg_tenant_id_immutable' and not tg.tgisinternal)),
  '{}'::text[],
  'every tenant-owned table carries app.tg_tenant_id_immutable');

-- 3. The behavioural half: the move is refused with 42501 on every table.
select is(
  (select coalesce(array_agg(t || ' -> ' || o order by t), '{}') from (
     select t, tests.dml_outcome(
              format('update public.%I set tenant_id = %L where tenant_id = $1',
                     t, :'tenant_b'), :'tenant_a') as o
       from tests.tenant_tables() t) r
    where o <> 'denied:42501'),
  '{}'::text[],
  'moving a row to another tenant raises 42501 on every tenant-owned table');

-- 4. Nothing moved: tenant B still holds no row anywhere.
select is(
  (select coalesce(array_agg(t order by t), '{}') from tests.tenant_tables() t
    where tests.dml_outcome(format('select count(*) from public.%I where tenant_id = $1', t),
                            :'tenant_b') <> 'rows:0'),
  '{}'::text[],
  'no row reached tenant B');

-- 5. Control: an update that leaves tenant_id alone still runs, so the refusal
-- above is the tenant move and not a table that refuses every update.
select lives_ok(
  format($$update public.regions set name_en = 'Renamed' where tenant_id = %L$$, :'tenant_a'),
  'an update that keeps tenant_id runs');

select * from finish();
rollback;
