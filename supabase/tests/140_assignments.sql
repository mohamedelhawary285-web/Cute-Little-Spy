-- pgTAP: user assignments and the role guard — T019, FR-033, FR-036, FR-038.

begin;
select plan(9);

select tests.create_user('ow@asg.example')  as ow   \gset
select tests.create_user('sv@asg.example')  as sv   \gset
select tests.create_user('vw@asg.example')  as vw   \gset
select tests.create_tenant('asg-acme', 'active') as acme \gset
select tests.join(:'acme', :'ow', 'owner');
select tests.join(:'acme', :'sv', 'field_supervisor');
select tests.join(:'acme', :'vw', 'viewer');

insert into public.regions (tenant_id, name_en, name_ar, country)
  values (:'acme', 'West', 'الغرب', 'SA');

select tests.authenticate_as('ow@asg.example');

-- ---------------------------------------------------------------------------
-- 1. an assignment for a field supervisor is accepted
-- ---------------------------------------------------------------------------
select lives_ok(
  format($$insert into public.user_assignments (tenant_id, user_id, scope_type, region_id)
           select %L, %L, 'region', r.id from public.regions r
            where r.tenant_id = %L limit 1$$, :'acme', :'sv', :'acme'),
  'a field supervisor can be assigned a region');

-- ---------------------------------------------------------------------------
-- 2-3. FR-033: nobody else can be
-- ---------------------------------------------------------------------------
-- Owner, Admin and Analyst are not scope-limited and a Viewer has nothing to
-- submit, so a row for any of them would create a scope that no policy consults
-- — an administrator could believe they had narrowed access when they had not.
select throws_ok(
  format($$insert into public.user_assignments (tenant_id, user_id, scope_type, region_id)
           select %L, %L, 'region', r.id from public.regions r
            where r.tenant_id = %L limit 1$$, :'acme', :'vw', :'acme'),
  'P0008'::char(5), NULL::text,
  'a viewer cannot be assigned a region: P0008'::text);

select throws_ok(
  format($$insert into public.user_assignments (tenant_id, user_id, scope_type, region_id)
           select %L, %L, 'region', r.id from public.regions r
            where r.tenant_id = %L limit 1$$, :'acme', :'ow', :'acme'),
  'P0008'::char(5), NULL::text,
  'an owner cannot be assigned a region: P0008'::text);

-- ---------------------------------------------------------------------------
-- 4. FR-038: location scope is not yet supported, and says so structurally
-- ---------------------------------------------------------------------------
-- The P0-only `CHECK (location_id is null)` is what the P2 migration drops in
-- the same file that adds the composite foreign key (D40). Until then the
-- contract shape is final and the attempt is refused rather than half-honoured.
select throws_ok(
  format($$insert into public.user_assignments (tenant_id, user_id, scope_type, location_id)
           values (%L, %L, 'location', gen_random_uuid())$$, :'acme', :'sv'),
  '23514'::char(5), NULL::text,
  'a location-scoped assignment is refused in P0'::text);

-- ---------------------------------------------------------------------------
-- 5-6. the scope the supervisor actually resolves
-- ---------------------------------------------------------------------------
select tests.authenticate_as('sv@asg.example');
select is((select count(*) from app.assigned_region_ids(:'acme')),
          1::bigint,
          'the supervisor resolves exactly their assigned region');

-- `in_assigned_scope` answers only "does a live assignment cover this store".
-- Its P0 body resolves direct store assignments, of which there can be none
-- while the CHECK above stands, so false is the correct answer here and not a
-- sign of a broken helper — spec 008 replaces the body under the same signature.
select ok(not app.in_assigned_scope(:'acme', gen_random_uuid()),
          'in_assigned_scope is false for any store in P0, by design');

-- ---------------------------------------------------------------------------
-- 7-9. FR-036: revocation, which never deletes
-- ---------------------------------------------------------------------------
select tests.authenticate_as('ow@asg.example');
select lives_ok(
  format($$update public.user_assignments set revoked_at = now()
            where tenant_id = %L and user_id = %L$$, :'acme', :'sv'),
  'an assignment can be revoked');

select tests.authenticate_as('sv@asg.example');
select is((select count(*) from app.assigned_region_ids(:'acme')),
          0::bigint,
          'a revoked assignment resolves no scope');
select is((select count(*) from public.user_assignments
            where tenant_id = :'acme' and user_id = :'sv'),
          1::bigint,
          'and the row survives, revoked rather than deleted');

select * from finish();
rollback;
