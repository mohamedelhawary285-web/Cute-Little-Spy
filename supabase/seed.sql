-- supabase/seed.sql — T025
--
-- The fixtures the story phases need, and nothing beyond them:
--
--   * two active tenants plus one suspended          (US1 scenario 2, US4 scenario 3)
--   * one person per role in each active tenant      (US4 scenario 1)
--   * one person holding DIFFERENT roles in two tenants (US4 scenario 2 — the case
--     that catches any code treating a role as a property of a person rather than
--     of a membership)
--   * a region tree eight levels deep                (US5 scenario 1 — the boundary
--     `app.region_descendants` caps at, so the fixture proves the supported depth
--     rather than a comfortable one)
--
-- Runs as the migration role, so RLS does not apply and the deny-by-default
-- insert policies on `tenants` and `memberships` are bypassed. The membership
-- guard's owner check is gated on `auth.uid() is not null`, which is null here,
-- so the first owner of each tenant can be seeded.
--
-- Idempotent: `supabase db reset` reapplies migrations and reruns this file, and
-- it is also safe to run twice against an existing database.
--
-- No `\set ON_ERROR_STOP` here: `supabase db reset` loads this file through a
-- path that does not interpret psql backslash meta-commands, so the line raised
-- `syntax error at or near "\"` and aborted seeding. The single DO block below
-- already aborts the whole statement on any error, so the guarantee is kept.
-- `ON_ERROR_STOP` still belongs in the scripts that are run explicitly with psql.

do $$
declare
  v_acme     uuid;
  v_globex   uuid;
  v_dormant  uuid;
  v_parent   uuid;
  v_depth    int;
  v_fs_acme  uuid;
begin
  -- ---------------------------------------------------------------------------
  -- Tenants
  -- ---------------------------------------------------------------------------
  insert into public.tenants (name, slug, country, base_currency, default_locale, status)
  values ('Acme Retail',   'acme',    'SA', 'SAR', 'en', 'active'),
         ('Globex Trading','globex',  'AE', 'AED', 'ar', 'active'),
         ('Dormant Co',    'dormant', 'SA', 'SAR', 'en', 'suspended')
  on conflict (slug) do nothing;

  select id into v_acme    from public.tenants where slug = 'acme';
  select id into v_globex  from public.tenants where slug = 'globex';
  select id into v_dormant from public.tenants where slug = 'dormant';

  -- ---------------------------------------------------------------------------
  -- Accounts — one per role in each active tenant, plus the dual-role person
  -- ---------------------------------------------------------------------------
  insert into auth.users (id, instance_id, aud, role, email, encrypted_password,
                          email_confirmed_at, created_at, updated_at,
                          raw_app_meta_data, raw_user_meta_data)
  select gen_random_uuid(), '00000000-0000-0000-0000-000000000000',
         'authenticated', 'authenticated', e.email,
         -- Not a usable credential; seeded sessions set claims directly.
         '$2a$10$0000000000000000000000000000000000000000000000000000',
         now(), now(), now(),
         '{"provider":"email","providers":["email"]}'::jsonb,
         jsonb_build_object('full_name', e.full_name)
    from (values
      ('owner@acme.example',      'Amal Owner'),
      ('admin@acme.example',      'Adam Admin'),
      ('analyst@acme.example',    'Ana Analyst'),
      ('supervisor@acme.example', 'Sami Supervisor'),
      ('viewer@acme.example',     'Vera Viewer'),
      ('owner@globex.example',    'Omar Owner'),
      ('admin@globex.example',    'Dana Admin'),
      ('analyst@globex.example',  'Nadia Analyst'),
      ('supervisor@globex.example','Saeed Supervisor'),
      ('viewer@globex.example',   'Viktor Viewer'),
      ('owner@dormant.example',   'Dalia Owner'),
      -- Holds a DIFFERENT role in each of the two active tenants.
      ('dual@acme.example',       'Dual Role')
    ) as e(email, full_name)
   where not exists (select 1 from auth.users u where u.email = e.email);

  -- ---------------------------------------------------------------------------
  -- Memberships — one role per person per tenant (UNIQUE (tenant_id, user_id))
  -- ---------------------------------------------------------------------------
  -- The auth identity is created above and `app.tg_create_profile` fills
  -- `public.profiles` from it, so the seed exercises the trigger rather than
  -- writing around it.
  insert into public.memberships (tenant_id, user_id, role)
  select t.id, u.id, s.role::app.member_role
    from (values
      ('acme',    'owner@acme.example',       'owner'),
      ('acme',    'admin@acme.example',       'admin'),
      ('acme',    'analyst@acme.example',     'analyst'),
      ('acme',    'supervisor@acme.example',  'field_supervisor'),
      ('acme',    'viewer@acme.example',      'viewer'),
      ('globex',  'owner@globex.example',     'owner'),
      ('globex',  'admin@globex.example',     'admin'),
      ('globex',  'analyst@globex.example',   'analyst'),
      ('globex',  'supervisor@globex.example','field_supervisor'),
      ('globex',  'viewer@globex.example',    'viewer'),
      ('dormant', 'owner@dormant.example',    'owner'),
      -- analyst in Acme, viewer in Globex
      ('acme',    'dual@acme.example',        'analyst'),
      ('globex',  'dual@acme.example',        'viewer')
    ) as s(slug, email, role)
    join public.tenants t on t.slug  = s.slug
    join auth.users     u on u.email = s.email
   where not exists (select 1 from public.memberships m
                      where m.tenant_id = t.id and m.user_id = u.id);

  -- ---------------------------------------------------------------------------
  -- A region tree eight levels deep in Acme
  -- ---------------------------------------------------------------------------
  -- Eight is the depth `app.region_descendants` caps its recursion at and the
  -- depth `app.tg_region_no_cycle` refuses to exceed, so this fixture sits
  -- exactly on the supported boundary.
  if not exists (select 1 from public.regions where tenant_id = v_acme) then
    insert into public.regions (tenant_id, name_en, name_ar, country)
    values (v_acme, 'Kingdom', 'المملكة', 'SA')
    returning id into v_parent;

    for v_depth in 2..8 loop
      insert into public.regions (tenant_id, name_en, name_ar, country, parent_region_id)
      values (v_acme, 'Level ' || v_depth, 'المستوى ' || v_depth, 'SA', v_parent)
      returning id into v_parent;
    end loop;
  end if;

  -- A region in Globex too, so cross-tenant tests have something to be denied.
  insert into public.regions (tenant_id, name_en, name_ar, country)
  select v_globex, 'Emirates', 'الإمارات', 'AE'
   where not exists (select 1 from public.regions where tenant_id = v_globex);

  -- ---------------------------------------------------------------------------
  -- One live assignment, at the top of the eight-level tree
  -- ---------------------------------------------------------------------------
  -- Assigned at the root on purpose: it is the case where the whole chain has to
  -- resolve, so a regression in the recursion shows up as a missing scope rather
  -- than as nothing at all.
  select m.user_id into v_fs_acme
    from public.memberships m
    join auth.users u on u.id = m.user_id
   where m.tenant_id = v_acme and u.email = 'supervisor@acme.example';

  insert into public.user_assignments (tenant_id, user_id, scope_type, region_id)
  select v_acme, v_fs_acme, 'region', r.id
    from public.regions r
   where r.tenant_id = v_acme and r.parent_region_id is null
     and not exists (select 1 from public.user_assignments a
                      where a.tenant_id = v_acme and a.user_id = v_fs_acme);
end $$;

select 'seeded' as status,
       (select count(*) from public.tenants)         as tenants,
       (select count(*) from public.memberships)     as memberships,
       (select count(*) from public.regions)         as regions,
       (select count(*) from public.user_assignments) as assignments;
