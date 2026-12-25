-- supabase/seeds/staging_scale.sql - spec 010 T088 (Wave 5b)
--
-- The staging-scale fixture: a third tenant with our company, 20 competitors
-- and ~50,000 APPROVED records spread across the dimensions, for the SC-001/
-- 002/003/013 load runs. OFF BY DEFAULT.
--
-- Why it is not in supabase/seed.sql, against T088's literal wording: `supabase
-- db reset` loads seed.sql through a runner that does not interpret psql
-- meta-commands (`seed.sql`'s own header records that a `\set` aborted it), so a
-- psql `\if` flag cannot exist there. This file keeps the intent -- off by
-- default, one command to turn on -- and is applied by `pnpm run db:seed:scale`
-- (scripts/seed_scale.py, asyncpg) after a reset + provision. The default
-- reset's fixtures and timing are unchanged, and no pgTAP or pytest count
-- moves because the tenant is new.
--
-- Everything is inserted the way seed.sql inserts its approved fixtures: as
-- the migration role, with review_state 'approved' written directly, so the
-- review guard, the audit trail and the invalidation triggers all stay real.
-- `fx_rates` is review-exempt and stays at its default state.
--
-- Idempotent: a second run sees the tenant and does nothing.

do $$
declare
  v_t    uuid;
  v_root uuid;
begin
  if exists (select 1 from public.tenants where slug = 'staging-scale') then
    raise notice 'staging-scale: already seeded, nothing to do';
    return;
  end if;

  insert into public.tenants (name, slug, country, base_currency, default_locale, status)
  values ('Staging Scale Co', 'staging-scale', 'SA', 'SAR', 'en', 'active')
  returning id into v_t;

  -- One owner account, so the live harness can mint an RS256 token for this
  -- tenant (LIVE_TENANT_SLUG=staging-scale, LIVE_USER_EMAIL=staging-owner@...).
  insert into auth.users (id, instance_id, aud, role, email, encrypted_password,
                          email_confirmed_at, created_at, updated_at,
                          raw_app_meta_data, raw_user_meta_data,
                          confirmation_token, recovery_token, email_change,
                          email_change_token_new, email_change_token_current,
                          phone_change, phone_change_token, reauthentication_token)
  values (gen_random_uuid(), '00000000-0000-0000-0000-000000000000',
          'authenticated', 'authenticated', 'staging-owner@staging.example',
          -- bcrypt('local-dev-password'), as seed.sql's accounts carry.
          '$2a$10$7NqElsWiBpSDtZlpMiTLku7GwIoV4RPLF3J/HvrTjLdWX5UlI3SXy',
          now(), now(), now(),
          '{"provider":"email","providers":["email"]}'::jsonb,
          '{"full_name":"Staging Owner"}'::jsonb,
          '', '', '', '', '', '', '', '');

  insert into public.memberships (tenant_id, user_id, role)
  select v_t, u.id, 'owner'::app.member_role
    from auth.users u
   where u.email = 'staging-owner@staging.example';

  -- Regions: one root with seven children, so the presence figure has a tree
  -- to walk in both directions.
  insert into public.regions (tenant_id, name_en, name_ar, country)
  select v_t, 'Stage Region ' || g, 'منطقة ' || g, 'SA'
    from generate_series(1, 8) g;
  select id into v_root from public.regions where tenant_id = v_t order by id limit 1;
  update public.regions r
     set parent_region_id = v_root
   where r.tenant_id = v_t
     and r.id <> v_root;

  -- 21 companies: our own plus 20 competitors, all approved.
  insert into public.companies (tenant_id, kind, name, country, method, review_state)
  select v_t,
         case when g = 0 then 'own' else 'competitor' end,
         case when g = 0 then 'Staging Our Co' else 'Staging Competitor ' || lpad(g::text, 2, '0') end,
         case when g % 3 = 0 then 'SA' when g % 3 = 1 then 'AE' else 'KW' end,
         'manual', 'approved'
    from generate_series(0, 20) g;

  -- 20 products per company (420).
  insert into public.products (tenant_id, company_id, sku, name, category, method, review_state)
  select v_t, c.id, 'SSK-' || substr(c.id::text, 1, 8) || '-' || g,
         'Staging Product ' || g, 'widgets', 'manual', 'approved'
    from public.companies c, generate_series(1, 20) g
   where c.tenant_id = v_t;

  -- 20 features per product (4,200), with the three FR-003 states represented.
  insert into public.features (tenant_id, product_id, name, description, holds,
                               method, review_state)
  select v_t, p.id, 'Feature ' || g, 'Staging feature ' || g,
         (g % 3 = 0), 'manual', 'approved'
    from public.products p, generate_series(1, 20) g
   where p.tenant_id = v_t;

  -- Two currencies, one price per DISTINCT day of Dec 2026 (31 days), so no
  -- (product, currency, day) is duplicated and the period aggregate really
  -- reads every row: 2 x 31 x 420 products = 26,040 approved prices.
  insert into public.fx_rates (tenant_id, currency, rate_to_base, valid_from, method)
  values (v_t, 'SAR', 1.0000, '2026-01-01', 'manual'),
         (v_t, 'USD', 3.7500, '2026-01-01', 'manual');

  with numbered as (
    select id, row_number() over (order by id) as n
      from public.products
     where tenant_id = v_t
  )
  insert into public.prices (tenant_id, product_id, amount, currency, effective_from,
                             method, review_state)
  select v_t, p.id,
         round((10 + ((d * 37 + p.n) % 900))::numeric / 10, 4),
         cur,
         date '2026-12-01' + (d - 1),
         'manual', 'approved'
    from numbered p
    cross join generate_series(1, 31) d
    cross join (values ('SAR'), ('USD')) as c(cur);

  -- 24 monthly share periods per company (504).
  insert into public.market_share (tenant_id, value, period, subject_company_id,
                                   method, review_state)
  select v_t, round(((g + 1) % 40)::numeric / 100, 4),
         to_char(date '2026-01-01' + make_interval(months => g), 'YYYY-MM'),
         c.id, 'manual', 'approved'
    from public.companies c, generate_series(0, 23) g
   where c.tenant_id = v_t;

  -- 150 locations per company across the eight regions (3,150). One in fifty
  -- has no coordinates, as in a real list.
  with numbered as (
    select id, row_number() over (order by id) as n
      from public.companies
     where tenant_id = v_t
  )
  insert into public.locations (tenant_id, region_id, company_id, name, country,
                                geom, method, review_state)
  select v_t, r.id, c.id, 'Staging Store ' || c.n || '-' || g, 'SA',
         case when g % 50 > 0 then
           extensions.st_point(46.4 + ((c.n * 31 + g * 17) % 700)::float / 1000,
                               24.4 + ((c.n * 13 + g * 29) % 700)::float / 1000, 4326)::extensions.geography
         end,
         'manual', 'approved'
    from numbered c
    cross join generate_series(1, 150) g
    join lateral (
      select id from public.regions
       where tenant_id = v_t
       order by id
      offset (g % 8) limit 1
    ) r on true;

  -- The remaining dimensions, so no single one carries the whole scale.
  insert into public.revenue (tenant_id, product_id, amount, currency, period,
                              method, review_state)
  select v_t, p.id, round((1000 + g * 13)::numeric, 2), 'SAR',
         to_char(date '2026-01-01' + make_interval(months => g - 1), 'YYYY-MM'),
         'manual', 'approved'
    from public.products p, generate_series(1, 10) g
   where p.tenant_id = v_t;

  insert into public.reviews (tenant_id, product_id, rating, title, method, review_state)
  select v_t, p.id, 1 + (g % 5), 'Staging review ' || g, 'manual', 'approved'
    from public.products p, generate_series(1, 20) g
   where p.tenant_id = v_t;

  insert into public.messaging (tenant_id, product_id, channel, content, method, review_state)
  select v_t, p.id, case when g % 2 = 0 then 'web' else 'social' end,
         'Staging message ' || g, 'manual', 'approved'
    from public.products p, generate_series(1, 5) g
   where p.tenant_id = v_t;

  insert into public.headcount (tenant_id, company_id, count, as_of, method, review_state)
  select v_t, c.id, 10 + g * 7, date '2026-01-01' + g, 'manual', 'approved'
    from public.companies c, generate_series(0, 9) g
   where c.tenant_id = v_t;

  insert into public.store_images (tenant_id, product_id, url, method, review_state)
  select v_t, p.id, 'https://img.example/staging/' || p.id || '-' || g || '.png',
         'manual', 'approved'
    from public.products p, generate_series(1, 2) g
   where p.tenant_id = v_t;

  -- Spec 015: one stored picture per branch. storage.objects gets the rows, so
  -- signing an address costs what it costs in real use; there is no file.
  insert into public.store_images (id, tenant_id, location_id, storage_path, alt_text,
                                   taken_on, method, review_state)
  select i.id, v_t, i.location_id, v_t || '/' || i.id || '.jpg', 'The shop front',
         date '2026-12-01', 'manual', 'approved'
    from (select gen_random_uuid() as id, l.id as location_id
            from public.locations l where l.tenant_id = v_t) i;
  insert into storage.objects (bucket_id, name)
  select 'market-images', s.storage_path
    from public.store_images s
   where s.tenant_id = v_t and s.storage_path is not null;

  -- 24 campaigns per company (504), one starting each month from January 2025:
  -- every third has no known end, the others last six weeks.
  insert into public.campaigns (tenant_id, company_id, name, channel, starts_on, ends_on,
                                spend_estimate, currency, method, review_state)
  select v_t, c.id, 'Staging Campaign ' || g,
         (array['Social media', 'Outdoor', 'In store', 'TV'])[1 + g % 4],
         (date '2025-01-05' + make_interval(months => g))::date,
         case when g % 3 > 0
              then (date '2025-01-05' + make_interval(months => g))::date + 42 end,
         5000 + g * 250, 'SAR', 'manual', 'approved'
    from public.companies c, generate_series(0, 23) g
   where c.tenant_id = v_t;

  -- Three offers in each campaign (1,512), each on a product of that company.
  insert into public.promotions (tenant_id, company_id, campaign_id, product_id, title,
                                 mechanic, value, value_kind, starts_on, ends_on,
                                 method, review_state)
  select v_t, c.company_id, c.id, p.id, 'Staging offer ' || g, 'discount',
         5 * g, 'percent', c.starts_on, c.ends_on, 'manual', 'approved'
    from public.campaigns c
    cross join generate_series(1, 3) g
    join lateral (
      select id from public.products
       where tenant_id = v_t and company_id = c.company_id
       order by id
      offset ((extract(month from c.starts_on)::int + g * 5) % 20) limit 1
    ) p on true
   where c.tenant_id = v_t;

  raise notice 'staging-scale: seeded tenant %', v_t;
end $$;
