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
                          raw_app_meta_data, raw_user_meta_data,
                          confirmation_token, recovery_token, email_change,
                          email_change_token_new, email_change_token_current,
                          phone_change, phone_change_token, reauthentication_token)
  select gen_random_uuid(), '00000000-0000-0000-0000-000000000000',
         'authenticated', 'authenticated', e.email,
         -- Local-only credential: this hash is bcrypt('local-dev-password').
         -- The previous value was a 59-character placeholder -- one short of
         -- the 60 bcrypt expects -- so no implementation could parse it and
         -- every seeded account was unusable to anything that actually signs
         -- in, including a GoTrue password login. The live E2E harness mints
         -- its own RS256 token and does not need this, which is exactly why
         -- the breakage stayed invisible. NEVER run this seed against a
         -- hosted project.
         '$2a$10$7NqElsWiBpSDtZlpMiTLku7GwIoV4RPLF3J/HvrTjLdWX5UlI3SXy',
         now(), now(), now(),
         '{"provider":"email","providers":["email"]}'::jsonb,
         jsonb_build_object('full_name', e.full_name),
         -- GoTrue scans these into Go strings: NULL makes every password grant
         -- for the account fail with "Database error querying schema" (500).
         -- Accounts GoTrue creates itself carry '', so a hand-made one must too.
         '', '', '', '', '', '', '', ''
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


-- ---------------------------------------------------------------------------
-- Spec 010 (T055): analysis fixtures for the Acme tenant, plus a Beta (Globex)
-- company so cross-tenant isolation has something real to be denied.
--
-- Shape (quickstart ASeed shape / T055):
--   Acme: our company + 4 competitors; each with approved products, features,
--   prices in two currencies, one approved market_share row and locations in
--   two regions; fx_rates covering both currencies; and one record per
--   dimension in each of draft/submitted/under_review/correction_requested/
--   resubmitted/rejected, plus one approved record belonging to an ARCHIVED
--   company.
--   Globex: its own company and a figure-bearing record (shares nothing).
--
-- Runs as the migration role (postgres): RLS does not apply, and the
-- review_state guard allows the write because the owner holds UPDATE on the
-- withheld review_state column (app.review_writer_context). Idempotent.
do $$
declare
  v_acme    uuid;  v_globex uuid;
  v_root    uuid;  v_child  uuid;
  v_own     uuid;  v_c1 uuid; v_c2 uuid; v_c3 uuid; v_c4 uuid; v_arch uuid;
  v_gown    uuid;
  v_p_own uuid; v_p1 uuid; v_p2 uuid; v_p3 uuid; v_p4 uuid; v_p_arch uuid; v_p_g uuid;
  v_f      uuid;
  v_loc1   uuid; v_loc2 uuid;
begin
  select id into v_acme   from public.tenants where slug = 'acme';
  select id into v_globex from public.tenants where slug = 'globex';
  -- idempotent: skip if already seeded
  if exists (select 1 from public.companies where tenant_id = v_acme and name = 'Competitor A') then
    return;
  end if;

  -- two Acme regions (root + level 2) for presence-in-descendants
  select id into v_root  from public.regions where tenant_id = v_acme and parent_region_id is null;
  select id into v_child from public.regions where tenant_id = v_acme and parent_region_id = v_root;

  -- -------------------------------------------------------------------------
  -- Companies (Acme: own + 4 competitors + 1 archived competitor; Globex: own)
  -- -------------------------------------------------------------------------
  if not exists (select 1 from public.companies where tenant_id = v_acme and name = 'Acme Retail Co') then
    insert into public.companies (tenant_id, kind, name, country, method, review_state)
    values
      (v_acme,   'own',        'Acme Retail Co', 'SA', 'manual', 'approved'),
      (v_acme,   'competitor', 'Competitor A',   'SA', 'manual', 'approved'),
      (v_acme,   'competitor', 'Competitor B',   'AE', 'manual', 'approved'),
      (v_acme,   'competitor', 'Competitor C',   'SA', 'manual', 'approved'),
      (v_acme,   'competitor', 'Competitor D',   'KW', 'manual', 'approved'),
      (v_acme,   'competitor', 'Acme Archived Co',    'SA', 'manual', 'approved');
  end if;
  if not exists (select 1 from public.companies where tenant_id = v_globex and name = 'Globex Retail') then
    insert into public.companies (tenant_id, kind, name, country, method, review_state)
    values (v_globex, 'own', 'Globex Retail', 'AE', 'manual', 'approved');
  end if;

  select id into v_own  from public.companies where tenant_id = v_acme   and name = 'Acme Retail Co';
  select id into v_c1   from public.companies where tenant_id = v_acme   and name = 'Competitor A';
  select id into v_c2   from public.companies where tenant_id = v_acme   and name = 'Competitor B';
  select id into v_c3   from public.companies where tenant_id = v_acme   and name = 'Competitor C';
  select id into v_c4   from public.companies where tenant_id = v_acme   and name = 'Competitor D';
  select id into v_arch from public.companies where tenant_id = v_acme   and name = 'Acme Archived Co';
  select id into v_gown from public.companies where tenant_id = v_globex and name = 'Globex Retail';

  -- archive the archived company (approved record on it must not contribute)
  update public.companies set archived_at = now()
   where id = v_arch and archived_at is null;

  -- -------------------------------------------------------------------------
  -- Products (one per company)
  -- -------------------------------------------------------------------------
  if not exists (select 1 from public.products where tenant_id = v_acme and sku = 'ACME-1' and company_id = v_own) then
    insert into public.products (tenant_id, company_id, sku, name, category, method, review_state)
    values
      (v_acme,   v_own,  'ACME-1', 'Acme Widget',   'widgets', 'manual', 'approved'),
      (v_acme,   v_c1,   'A-1',    'A Widget',      'widgets', 'manual', 'approved'),
      (v_acme,   v_c2,   'B-1',    'B Widget',      'widgets', 'manual', 'approved'),
      (v_acme,   v_c3,   'C-1',    'C Widget',      'widgets', 'manual', 'approved'),
      (v_acme,   v_c4,   'D-1',    'D Widget',      'widgets', 'manual', 'approved'),
      (v_acme,   v_arch, 'Z-1',    'Archived Wid',  'widgets', 'manual', 'approved');
  end if;
  if not exists (select 1 from public.products where tenant_id = v_globex and sku = 'G-1') then
    insert into public.products (tenant_id, company_id, sku, name, category, method, review_state)
    values (v_globex, v_gown, 'G-1', 'Globex Widget', 'widgets', 'manual', 'approved');
  end if;

  select id into v_p_own  from public.products where tenant_id = v_acme   and sku = 'ACME-1';
  select id into v_p1     from public.products where tenant_id = v_acme   and sku = 'A-1';
  select id into v_p2     from public.products where tenant_id = v_acme   and sku = 'B-1';
  select id into v_p3     from public.products where tenant_id = v_acme   and sku = 'C-1';
  select id into v_p4     from public.products where tenant_id = v_acme   and sku = 'D-1';
  select id into v_p_arch from public.products where tenant_id = v_acme   and sku = 'Z-1';
  select id into v_p_g    from public.products where tenant_id = v_globex and sku = 'G-1';

  -- -------------------------------------------------------------------------
  -- Features (approved). Own holds 'Delivery'; A holds it; B explicitly does
  -- not hold it (holds=false -> does_not_hold); C has no record (not_known).
  -- D holds Delivery. This exercises the three FR-003 cell states.
  -- -------------------------------------------------------------------------
  insert into public.features (tenant_id, product_id, name, description, holds, method, review_state)
  values
    (v_acme, v_p_own, 'Delivery', 'Same-day delivery', true,  'manual', 'approved'),
    (v_acme, v_p1,    'Delivery', 'Same-day delivery', true,  'manual', 'approved'),
    (v_acme, v_p2,    'Delivery', 'Same-day delivery', false, 'manual', 'approved'),
    (v_acme, v_p4,    'Delivery', 'Same-day delivery', true,  'manual', 'approved'),
    (v_acme, v_p_own, 'Warranty', '2-year warranty',   true,  'manual', 'approved'),
    (v_acme, v_p1,    'Warranty', '2-year warranty',   true,  'manual', 'approved')
  on conflict do nothing;

  -- -------------------------------------------------------------------------
  -- Fx rates: SAR base (1.0) + USD for the 2026-12 period. (review-exempt;
  -- review_state stays default 'draft' because the draft_only guard remains on
  -- fx_rates and the value is ignored for reads/conversion.)
  -- -------------------------------------------------------------------------
  insert into public.fx_rates (tenant_id, currency, rate_to_base, valid_from, method)
  values
    (v_acme,   'SAR', 1.0000, '2026-01-01', 'manual'),
    (v_acme,   'USD', 3.7500, '2026-01-01', 'manual'),
    (v_globex, 'AED', 1.0000, '2026-01-01', 'manual')
  on conflict do nothing;

  -- -------------------------------------------------------------------------
  -- Prices (approved) in two currencies. effective_from in 2026-12 month.
  -- Own avg 100 SAR, A 120 SAR, B 80 USD (=300 SAR), C 100 SAR, D 90 SAR.
  -- Archived company also has an approved price (must NOT contribute).
  -- -------------------------------------------------------------------------
  insert into public.prices (tenant_id, product_id, amount, currency, effective_from, method, review_state)
  values
    (v_acme,   v_p_own,  100.00, 'SAR', '2026-12-01', 'manual', 'approved'),
    (v_acme,   v_p_own,   26.00, 'USD', '2026-12-01', 'manual', 'approved'),
    (v_acme,   v_p1,     120.00, 'SAR', '2026-12-01', 'manual', 'approved'),
    (v_acme,   v_p1,      32.00, 'USD', '2026-12-01', 'manual', 'approved'),
    (v_acme,   v_p2,      80.00, 'USD', '2026-12-01', 'manual', 'approved'),
    (v_acme,   v_p2,     300.00, 'SAR', '2026-12-01', 'manual', 'approved'),
    (v_acme,   v_p3,     100.00, 'SAR', '2026-12-01', 'manual', 'approved'),
    -- An earlier price, so that December has a price change to show.
    (v_acme,   v_p4,      95.00, 'SAR', '2026-11-01', 'manual', 'approved'),
    (v_acme,   v_p4,      90.00, 'SAR', '2026-12-01', 'manual', 'approved'),
    (v_acme,   v_p_arch, 999.00, 'SAR', '2026-12-01', 'manual', 'approved'),
    (v_globex, v_p_g,     50.00, 'AED', '2026-12-01', 'manual', 'approved')
  on conflict do nothing;

  -- -------------------------------------------------------------------------
  -- One campaign (approved) of each company, so that no campaigns page is empty.
  -- -------------------------------------------------------------------------
  insert into public.campaigns (tenant_id, company_id, name, channel, starts_on, ends_on, method, review_state)
  select v_acme, c.id, 'Winter offers', 'Social media', '2026-12-01', '2026-12-31', 'manual', 'approved'
    from unnest(array[v_own, v_c1, v_c2, v_c3, v_c4]) as c(id)
   where not exists (select 1 from public.campaigns k where k.company_id = c.id);

  -- -------------------------------------------------------------------------
  -- Market share (approved), period 2026-12 (month granularity label).
  -- -------------------------------------------------------------------------
  insert into public.market_share (tenant_id, value, period, subject_company_id, method, review_state)
  values
    (v_acme,   0.2500, '2026-12', v_own,  'manual', 'approved'),
    (v_acme,   0.3000, '2026-12', v_c1,   'manual', 'approved'),
    (v_acme,   0.1500, '2026-12', v_c2,   'manual', 'approved'),
    (v_acme,   0.1000, '2026-12', v_c3,   'manual', 'approved'),
    (v_acme,   0.2000, '2026-12', v_c4,   'manual', 'approved'),
    (v_globex, 0.5000, '2026-12', v_gown, 'manual', 'approved')
  on conflict do nothing;

  -- -------------------------------------------------------------------------
  -- Locations in two Acme regions (root + child), attributed to companies
  -- (company_id drives FR-009 presence; NULL would be omitted from figures).
  -- -------------------------------------------------------------------------
  if v_root is not null then
    if not exists (select 1 from public.locations where tenant_id = v_acme and name = 'Acme Riyadh') then
      insert into public.locations (tenant_id, region_id, company_id, name, country, method, review_state)
      values
        (v_acme, v_root, v_own, 'Acme Riyadh', 'SA', 'manual', 'approved'),
        (v_acme, v_root, v_c1,  'A Riyadh',    'SA', 'manual', 'approved'),
        (v_acme, v_root, v_c2,  'B Riyadh',    'SA', 'manual', 'approved');
    end if;
  end if;
  if v_child is not null then
    if not exists (select 1 from public.locations where tenant_id = v_acme and name = 'Acme Dammam') then
      insert into public.locations (tenant_id, region_id, company_id, name, country, method, review_state)
      values
        (v_acme, v_child, v_own, 'Acme Dammam', 'SA', 'manual', 'approved'),
        (v_acme, v_child, v_c3,  'C Dammam',    'SA', 'manual', 'approved');
    end if;
  end if;
  -- globex own region (first one)
  if exists (select 1 from public.regions where tenant_id = v_globex limit 1)
     and not exists (select 1 from public.locations where tenant_id = v_globex and name = 'Globex Dubai') then
    insert into public.locations (tenant_id, region_id, company_id, name, country, method, review_state)
    select v_globex, r.id, v_gown, 'Globex Dubai', 'AE', 'manual', 'approved'
      from public.regions r where r.tenant_id = v_globex limit 1;
  end if;

  -- -------------------------------------------------------------------------
  -- Pending-state records (one per dimension) + one approved record on an
  -- archived company. These must NEVER contribute to figures.
  -- Dimensions covered as reviewable market-data dimensions used by analysis:
  -- company, product, feature, price, market_share, location (+ revenue/reviews/
  -- messaging/headcount to be thorough; fx_rates is review-exempt).
  -- -------------------------------------------------------------------------
  -- companies: pending variants (competitor E.. not needed) - use separate names
  insert into public.companies (tenant_id, kind, name, country, method, review_state)
  values
    (v_acme, 'competitor', 'Pending Draft Co',    'SA', 'manual', 'draft'),
    (v_acme, 'competitor', 'Pending Submitted Co','SA', 'manual', 'draft'),
    (v_acme, 'competitor', 'Pending Review Co',   'SA', 'manual', 'draft'),
    (v_acme, 'competitor', 'Pending Correction Co','SA','manual', 'draft'),
    (v_acme, 'competitor', 'Pending Resub Co',    'SA', 'manual', 'draft'),
    (v_acme, 'competitor', 'Pending Rejected Co', 'SA', 'manual', 'draft')
  on conflict do nothing;
  update public.companies set review_state = 'submitted'           where tenant_id = v_acme and name = 'Pending Submitted Co';
  update public.companies set review_state = 'under_review'        where tenant_id = v_acme and name = 'Pending Review Co';
  update public.companies set review_state = 'correction_requested' where tenant_id = v_acme and name = 'Pending Correction Co';
  update public.companies set review_state = 'resubmitted'         where tenant_id = v_acme and name = 'Pending Resub Co';
  update public.companies set review_state = 'rejected'            where tenant_id = v_acme and name = 'Pending Rejected Co';

  -- product pending states (on approved own company)
  insert into public.products (tenant_id, company_id, sku, name, category, method, review_state)
  values
    (v_acme, v_own, 'P-DRAFT', 'Draft Prod',    'widgets', 'manual', 'draft'),
    (v_acme, v_own, 'P-SUB',   'Submitted Prod','widgets', 'manual', 'draft'),
    (v_acme, v_own, 'P-REV',   'Review Prod',   'widgets', 'manual', 'draft'),
    (v_acme, v_own, 'P-COR',   'Correction Prod','widgets','manual', 'draft'),
    (v_acme, v_own, 'P-RES',   'Resub Prod',    'widgets', 'manual', 'draft'),
    (v_acme, v_own, 'P-REJ',   'Rejected Prod', 'widgets', 'manual', 'draft')
  on conflict do nothing;
  update public.products set review_state = 'submitted'           where tenant_id=v_acme and sku='P-SUB';
  update public.products set review_state = 'under_review'        where tenant_id=v_acme and sku='P-REV';
  update public.products set review_state = 'correction_requested' where tenant_id=v_acme and sku='P-COR';
  update public.products set review_state = 'resubmitted'         where tenant_id=v_acme and sku='P-RES';
  update public.products set review_state = 'rejected'            where tenant_id=v_acme and sku='P-REJ';

  -- feature pending states (on approved own product)
  insert into public.features (tenant_id, product_id, name, description, holds, method, review_state)
  values
    (v_acme, v_p_own, 'DraftFeat',    'd', true, 'manual', 'draft'),
    (v_acme, v_p_own, 'SubmittedFeat','d', true, 'manual', 'draft'),
    (v_acme, v_p_own, 'ReviewFeat',   'd', true, 'manual', 'draft'),
    (v_acme, v_p_own, 'CorrectionFeat','d',true, 'manual', 'draft'),
    (v_acme, v_p_own, 'ResubFeat',    'd', true, 'manual', 'draft'),
    (v_acme, v_p_own, 'RejectedFeat', 'd', true, 'manual', 'draft')
  on conflict do nothing;
  update public.features set review_state = 'submitted'           where tenant_id=v_acme and name='SubmittedFeat';
  update public.features set review_state = 'under_review'        where tenant_id=v_acme and name='ReviewFeat';
  update public.features set review_state = 'correction_requested' where tenant_id=v_acme and name='CorrectionFeat';
  update public.features set review_state = 'resubmitted'         where tenant_id=v_acme and name='ResubFeat';
  update public.features set review_state = 'rejected'            where tenant_id=v_acme and name='RejectedFeat';

  -- price pending states (on approved own product, 2026-12 period)
  insert into public.prices (tenant_id, product_id, amount, currency, effective_from, method, review_state)
  values
    (v_acme, v_p_own, 1.00, 'SAR', '2026-12-01', 'manual', 'draft'),
    (v_acme, v_p_own, 2.00, 'SAR', '2026-12-01', 'manual', 'draft'),
    (v_acme, v_p_own, 3.00, 'SAR', '2026-12-01', 'manual', 'draft'),
    (v_acme, v_p_own, 4.00, 'SAR', '2026-12-01', 'manual', 'draft'),
    (v_acme, v_p_own, 5.00, 'SAR', '2026-12-01', 'manual', 'draft'),
    (v_acme, v_p_own, 6.00, 'SAR', '2026-12-01', 'manual', 'draft')
  on conflict do nothing;
  -- distinguish by amount
  update public.prices set review_state = 'submitted'           where tenant_id=v_acme and product_id=v_p_own and amount=2.00 and currency='SAR' and effective_from='2026-12-01';
  update public.prices set review_state = 'under_review'        where tenant_id=v_acme and product_id=v_p_own and amount=3.00 and currency='SAR' and effective_from='2026-12-01';
  update public.prices set review_state = 'correction_requested' where tenant_id=v_acme and product_id=v_p_own and amount=4.00 and currency='SAR' and effective_from='2026-12-01';
  update public.prices set review_state = 'resubmitted'         where tenant_id=v_acme and product_id=v_p_own and amount=5.00 and currency='SAR' and effective_from='2026-12-01';
  update public.prices set review_state = 'rejected'            where tenant_id=v_acme and product_id=v_p_own and amount=6.00 and currency='SAR' and effective_from='2026-12-01';

  -- market_share pending states (subject = own company)
  insert into public.market_share (tenant_id, value, period, subject_company_id, method, review_state)
  values
    (v_acme, 0.01, '2026-12', v_own, 'manual', 'draft'),
    (v_acme, 0.02, '2026-12', v_own, 'manual', 'draft'),
    (v_acme, 0.03, '2026-12', v_own, 'manual', 'draft'),
    (v_acme, 0.04, '2026-12', v_own, 'manual', 'draft'),
    (v_acme, 0.05, '2026-12', v_own, 'manual', 'draft'),
    (v_acme, 0.06, '2026-12', v_own, 'manual', 'draft')
  on conflict do nothing;
  update public.market_share set review_state = 'submitted'           where tenant_id=v_acme and subject_company_id=v_own and value=0.02 and period='2026-12';
  update public.market_share set review_state = 'under_review'        where tenant_id=v_acme and subject_company_id=v_own and value=0.03 and period='2026-12';
  update public.market_share set review_state = 'correction_requested' where tenant_id=v_acme and subject_company_id=v_own and value=0.04 and period='2026-12';
  update public.market_share set review_state = 'resubmitted'         where tenant_id=v_acme and subject_company_id=v_own and value=0.05 and period='2026-12';
  update public.market_share set review_state = 'rejected'            where tenant_id=v_acme and subject_company_id=v_own and value=0.06 and period='2026-12';

  -- location pending states
  if v_root is not null and not exists (select 1 from public.locations where tenant_id = v_acme and name = 'Loc Draft') then
    insert into public.locations (tenant_id, region_id, name, country, method, review_state)
    values
      (v_acme, v_root, 'Loc Draft',    'SA', 'manual', 'draft'),
      (v_acme, v_root, 'Loc Submitted','SA', 'manual', 'draft'),
      (v_acme, v_root, 'Loc Review',   'SA', 'manual', 'draft'),
      (v_acme, v_root, 'Loc Correction','SA','manual', 'draft'),
      (v_acme, v_root, 'Loc Resub',    'SA', 'manual', 'draft'),
      (v_acme, v_root, 'Loc Rejected', 'SA', 'manual', 'draft');
  end if;
  update public.locations set review_state = 'submitted'           where tenant_id=v_acme and name='Loc Submitted';
  update public.locations set review_state = 'under_review'        where tenant_id=v_acme and name='Loc Review';
  update public.locations set review_state = 'correction_requested' where tenant_id=v_acme and name='Loc Correction';
  update public.locations set review_state = 'resubmitted'         where tenant_id=v_acme and name='Loc Resub';
  update public.locations set review_state = 'rejected'            where tenant_id=v_acme and name='Loc Rejected';

end $$;
