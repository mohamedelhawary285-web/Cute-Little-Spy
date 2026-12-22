-- pgTAP: locations — T015/T016. RLS, immutability, the composite FK to
-- regions, the GiST index on geom, country shape. Fields per data-model.md
-- §4.10 (locations.region_id, locations.name, locations.country,
-- locations.geom). PostGIS lands in migration 0021 with the table.

begin;
select plan(13);

select tests.create_user('own@mdl.example')  as owner \gset
select tests.create_user('rival@mdl.example') as rival \gset
select tests.create_tenant('mdl-acme', 'active')  as acme  \gset
select tests.create_tenant('mdl-other', 'active') as other \gset
select tests.join(:'acme',  :'owner', 'owner');
select tests.join(:'other', :'rival', 'owner');

-- Each writer creates its own region: regions is tenant-owned, so a location
-- can only reference its own tenant's region anyway.
select tests.authenticate_as('rival@mdl.example');
insert into public.regions (tenant_id, name_en, name_ar, country)
  values (:'other', 'North', 'الشمال', 'SA');
select id as rival_region from public.regions where tenant_id = :'other' limit 1 \gset

select tests.authenticate_as('own@mdl.example');
insert into public.regions (tenant_id, name_en, name_ar, country)
  values (:'acme', 'Riyadh', 'الرياض', 'SA');
select id as region_id from public.regions where tenant_id = :'acme' limit 1 \gset

-- ---------------------------------------------------------------------------
-- 1. four conventions-named policies
-- ---------------------------------------------------------------------------
select is((select count(*) from pg_policies
            where schemaname = 'public' and tablename = 'locations'
              and policyname in ('locations_select','locations_insert',
                                 'locations_update','locations_delete')
              and roles = array['authenticated']::name[]),
          4::bigint,
          'locations carries exactly four conventions-named policies');

-- ---------------------------------------------------------------------------
-- 2-4. isolation
-- ---------------------------------------------------------------------------
select is((select count(*) from public.locations where tenant_id = :'other'),
          0::bigint,
          'another tenant''s locations are invisible');
select throws_ok(
  format($$insert into public.locations (tenant_id, region_id, name, country, method)
          values (%L, %L, 'Smuggled', 'SA', 'manual')$$, :'acme', :'rival_region'),
  '23503'::char(5), NULL::text,
  'a location under ANOTHER tenant''s region is refused by the composite FK');

-- ---------------------------------------------------------------------------
-- 5-6. the legitimate path, and the GiST index on geom
-- ---------------------------------------------------------------------------
select lives_ok(
  format($$insert into public.locations (tenant_id, region_id, name, country, geom, method)
          values (%L, %L, 'Riyadh Store', 'SA',
                  st_setsrid(st_makepoint(46.6753, 24.7136), 4326), 'manual')$$,
         :'acme', :'region_id'),
  'the location is created with a PostGIS point (built longitude-first)');
select is((select count(*) from pg_indexes
            where schemaname = 'public' and tablename = 'locations'
              and indexdef ilike 'create index%using gist (geom%'),
          1::bigint,
          'a GiST index exists on geom');

-- ---------------------------------------------------------------------------
-- 7-9. column checks
-- ---------------------------------------------------------------------------
select throws_ok(
  format($$insert into public.locations (tenant_id, region_id, name, country, method)
          values (%L, %L, 'Bad Country', 'sa', 'manual')$$, :'acme', :'region_id'),
  '23514'::char(5), NULL::text,
  'country must match ^[A-Z]{2}$ (lowercase refused; char(2) rejects longer values at the type level)');
select throws_ok(
  format($$insert into public.locations (tenant_id, region_id, country, method)
          values (%L, %L, 'SA', 'manual')$$, :'acme', :'region_id'),
  '23502'::char(5), NULL::text,
  'name is required');
select throws_ok(
  format($$insert into public.locations (tenant_id, region_id, name, country, method)
          values (%L, %L, 'AI Located', 'SA', 'ai')$$, :'acme', :'region_id'),
  'P0010'::char(5), NULL::text,
  'locations.method=''ai'' is refused until spec 006 (P0010)');

-- ---------------------------------------------------------------------------
-- 10-11. immutability
-- ---------------------------------------------------------------------------
select throws_ok(
  format($$update public.locations set tenant_id = %L where tenant_id = %L$$, :'other', :'acme'),
  '42501'::char(5), NULL::text,
  'locations.tenant_id is immutable');

-- ---------------------------------------------------------------------------
-- 12-13. a Viewer's update matches no row
-- ---------------------------------------------------------------------------
select tests.create_user('view@mdl.example') as viewer \gset
select tests.join(:'acme', :'viewer', 'viewer');
select tests.authenticate_as('view@mdl.example');
select lives_ok(
  format($$update public.locations set name = 'Hijacked' where tenant_id = %L$$, :'acme'),
  'a Viewer''s locations update matches no row');
-- Read back as the Owner: since spec 005 migration 0032 a Viewer sees approved
-- rows only, and this row is at draft, so a Viewer's read-back would return
-- NULL and pass for the wrong reason.
select tests.authenticate_as('own@mdl.example');
select is((select name from public.locations where tenant_id = :'acme'),
          'Riyadh Store',
          'and the location is unchanged');

-- ---------------------------------------------------------------------------
-- 12-13. A33: PostGIS lives in `extensions`, and geom resolves there
-- ---------------------------------------------------------------------------
select is((select n.nspname::text from pg_extension e
             join pg_namespace n on n.oid = e.extnamespace
            where e.extname = 'postgis'),
          'extensions',
          'postgis is installed in the extensions schema (A33)');
select is((select a.atttypid::regtype::text from pg_attribute a
            where a.attrelid = 'public.locations'::regclass and a.attname = 'geom'
              and a.atttypid = 'extensions.geography'::regtype),
          (select 'extensions.geography'::regtype::text),
          'locations.geom is extensions.geography (A33)');

select * from finish();
rollback;
