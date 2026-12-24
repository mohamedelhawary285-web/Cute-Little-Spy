-- Migration 66 -- spec 015 T036 (US2): competitors' campaigns and promotions.
--
-- Contracts: data-model.md §5 to §7, sql-interface.md §3.
--
-- WHAT A PROMOTION NAMES BELONGS TO ITS COMPANY. Three foreign keys carry the
-- company next to the tenant, so the database refuses a promotion of one
-- company on the product, branch or campaign of another.
--
-- THOSE KEYS DO NOT CASCADE. A product, branch, region or campaign that a
-- promotion names cannot be deleted until the promotion no longer names it.
-- They are NO ACTION and not RESTRICT on purpose: NO ACTION is checked at the
-- end of the statement, so deleting a company or a tenant, which removes the
-- promotions too, still works.

-- ---------------------------------------------------------------------------
-- 1. The keys the references need
-- ---------------------------------------------------------------------------
alter table public.products
  add constraint products_tenant_company_id_key unique (tenant_id, company_id, id);
alter table public.locations
  add constraint locations_tenant_company_id_key unique (tenant_id, company_id, id);

-- ---------------------------------------------------------------------------
-- 2. Campaigns
-- ---------------------------------------------------------------------------
create table public.campaigns (
  id               uuid primary key default gen_random_uuid(),
  tenant_id        uuid not null references public.tenants(id) on delete cascade,
  company_id       uuid not null,
  name             text not null,
  channel          text not null,
  objective        text null,
  starts_on        date not null,
  ends_on          date null,
  spend_estimate   numeric null,
  currency         text null,
  description      text null,
  review_state     app.review_state not null default 'draft',
  method           text not null check (method in ('manual','mapped','ai')),
  confidence       numeric(3,2) null,
  source_upload_id uuid null,
  source_locator   text null,
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now(),
  constraint campaigns_tenant_id_key unique (tenant_id, id),
  constraint campaigns_tenant_company_id_key unique (tenant_id, company_id, id),
  constraint campaigns_tenant_company_fkey
    foreign key (tenant_id, company_id)
    references public.companies (tenant_id, id) on delete cascade,
  constraint campaigns_name_chk
    check (name ~ '[^[:space:]]' and char_length(name) <= 200),
  constraint campaigns_channel_chk
    check (channel ~ '[^[:space:]]' and char_length(channel) <= 100),
  constraint campaigns_objective_chk check (char_length(objective) <= 500),
  constraint campaigns_description_chk check (char_length(description) <= 4000),
  constraint campaigns_dates_chk check (ends_on >= starts_on),
  -- The limits of prices.amount (0018), and never negative.
  constraint campaigns_spend_estimate_chk check (
    spend_estimate is null or (
      spend_estimate < 'Infinity'::numeric
      and pg_catalog.scale(spend_estimate) <= 4
      and pg_catalog.length(pg_catalog.replace(spend_estimate::text, '.', '')) <= 18
      and spend_estimate >= 0)
  ),
  constraint campaigns_currency_chk
    check ((spend_estimate is null) = (currency is null)),
  constraint campaigns_currency_shape_chk check (currency ~ '^[A-Z]{3}$'),
  constraint campaigns_method_ai_confidence_chk
    check (method <> 'ai' or confidence is not null),
  constraint campaigns_method_non_ai_confidence_chk
    check (method = 'ai' or confidence is null),
  constraint campaigns_confidence_range_chk
    check (confidence is null or confidence between 0 and 1),
  constraint campaigns_method_manual_upload_chk
    check (method <> 'manual' or source_upload_id is null),
  constraint campaigns_method_mapped_ai_upload_chk
    check (method in ('mapped','ai') or source_upload_id is null)
);
comment on table public.campaigns is
  'A company''s marketing campaign (FR-016). ends_on null means no known end.';

create index campaigns_tenant_company_dates_idx
  on public.campaigns (tenant_id, company_id, starts_on);

-- ---------------------------------------------------------------------------
-- 3. Promotions
-- ---------------------------------------------------------------------------
create table public.promotions (
  id               uuid primary key default gen_random_uuid(),
  tenant_id        uuid not null references public.tenants(id) on delete cascade,
  company_id       uuid not null,
  campaign_id      uuid null,
  product_id       uuid null,
  region_id        uuid null,
  location_id      uuid null,
  title            text not null,
  mechanic         app.promotion_mechanic not null,
  value            numeric null,
  value_kind       app.promotion_value_kind null,
  currency         text null,
  starts_on        date not null,
  ends_on          date null,
  review_state     app.review_state not null default 'draft',
  method           text not null check (method in ('manual','mapped','ai')),
  confidence       numeric(3,2) null,
  source_upload_id uuid null,
  source_locator   text null,
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now(),
  constraint promotions_tenant_id_key unique (tenant_id, id),
  constraint promotions_tenant_company_fkey
    foreign key (tenant_id, company_id)
    references public.companies (tenant_id, id) on delete cascade,
  constraint promotions_same_company_campaign_fkey
    foreign key (tenant_id, company_id, campaign_id)
    references public.campaigns (tenant_id, company_id, id),
  constraint promotions_same_company_product_fkey
    foreign key (tenant_id, company_id, product_id)
    references public.products (tenant_id, company_id, id),
  constraint promotions_same_company_location_fkey
    foreign key (tenant_id, company_id, location_id)
    references public.locations (tenant_id, company_id, id),
  constraint promotions_tenant_region_fkey
    foreign key (tenant_id, region_id)
    references public.regions (tenant_id, id),
  constraint promotions_area_chk
    check (region_id is null or location_id is null),
  constraint promotions_title_chk
    check (title ~ '[^[:space:]]' and char_length(title) <= 200),
  constraint promotions_dates_chk check (ends_on >= starts_on),
  constraint promotions_value_chk check (
    value is null or (
      value < 'Infinity'::numeric
      and pg_catalog.scale(value) <= 4
      and pg_catalog.length(pg_catalog.replace(value::text, '.', '')) <= 18
      and value > 0
      and (value_kind is distinct from 'percent' or value <= 100))
  ),
  constraint promotions_value_kind_chk
    check ((value is null) = (value_kind is null)),
  constraint promotions_currency_chk
    check ((value_kind is not distinct from 'amount') = (currency is not null)),
  constraint promotions_currency_shape_chk check (currency ~ '^[A-Z]{3}$'),
  constraint promotions_method_ai_confidence_chk
    check (method <> 'ai' or confidence is not null),
  constraint promotions_method_non_ai_confidence_chk
    check (method = 'ai' or confidence is null),
  constraint promotions_confidence_range_chk
    check (confidence is null or confidence between 0 and 1),
  constraint promotions_method_manual_upload_chk
    check (method <> 'manual' or source_upload_id is null),
  constraint promotions_method_mapped_ai_upload_chk
    check (method in ('mapped','ai') or source_upload_id is null)
);
comment on table public.promotions is
  'A company''s offer (FR-017), optionally part of a campaign and about one '
  'product, in one region or one branch. ends_on null means no known end.';

create index promotions_tenant_company_dates_idx
  on public.promotions (tenant_id, company_id, starts_on);
create index promotions_tenant_campaign_idx
  on public.promotions (tenant_id, campaign_id) where campaign_id is not null;
create index promotions_tenant_product_idx
  on public.promotions (tenant_id, product_id) where product_id is not null;
create index promotions_tenant_region_idx
  on public.promotions (tenant_id, region_id) where region_id is not null;
create index promotions_tenant_location_idx
  on public.promotions (tenant_id, location_id) where location_id is not null;

-- ---------------------------------------------------------------------------
-- 4. Registration as reviewable records (sql-interface.md §3)
-- ---------------------------------------------------------------------------
-- The auto-approval setting casts to the domain (0051), and Postgres refuses to
-- change a domain while a check uses an array of it. The check is dropped and
-- made again unchanged, in this transaction.
alter table public.tenants drop constraint tenants_auto_approve_dimensions_valid;
alter domain app.reviewable_dimension drop constraint reviewable_dimension_check;
alter domain app.reviewable_dimension add constraint reviewable_dimension_check
  check (value in ('companies','products','features','prices','revenue',
                   'market_share','reviews','messaging','headcount',
                   'locations','store_images','campaigns','promotions'));
alter table public.tenants
  add constraint tenants_auto_approve_dimensions_valid check (
    pg_catalog.array_position(auto_approve_dimensions, null) is null
    and (auto_approve_dimensions::app.reviewable_dimension[]) is not null);

do $do$
declare t text;
begin
  foreach t in array array['campaigns','promotions'] loop
    execute pg_catalog.format($sql$
      create trigger tg_%1$s_tenant_id_immutable
        before update of tenant_id on public.%1$I
        for each row execute function app.tg_tenant_id_immutable();
      create trigger tg_%1$s_updated_at
        before update on public.%1$I
        for each row execute function app.tg_set_updated_at();
      create trigger tg_%1$s_method_manual_only
        before insert or update on public.%1$I
        for each row execute function app.tg_method_manual_only();
      create trigger tg_%1$s_audit
        after insert or update or delete on public.%1$I
        for each row execute function app.tg_market_data_audit();
      create trigger tg_%1$s_review_state_immutable
        before update of review_state on public.%1$I
        for each row execute function app.tg_review_state_immutable();
      create trigger tg_%1$s_reviewed_row_lock
        before update or delete on public.%1$I
        for each row execute function app.tg_reviewed_row_lock();
      create trigger tg_%1$s_draft_edit_history
        after update on public.%1$I
        for each row when (old.review_state <> 'approved')
        execute function app.tg_draft_edit_history();

      alter table public.%1$I enable row level security;
      -- The rule of 0032, and no Field Supervisor at all (D66): their areas
      -- cannot be enforced yet.
      create policy %1$s_select on public.%1$I for select to authenticated
        using (
          app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[])
          or (app.has_role(tenant_id, array['viewer']::app.member_role[])
              and review_state = 'approved')
        );
      create policy %1$s_insert on public.%1$I for insert to authenticated
        with check (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));
      create policy %1$s_update on public.%1$I for update to authenticated
        using (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));
      create policy %1$s_delete on public.%1$I for delete to authenticated
        using (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));

      revoke all on public.%1$I from anon, authenticated, service_role;
      grant select, delete on public.%1$I to authenticated;
    $sql$, t);
  end loop;
end $do$;

grant insert (tenant_id, company_id, name, channel, objective, starts_on, ends_on,
              spend_estimate, currency, description,
              method, confidence, source_upload_id, source_locator),
      update (name, channel, objective, starts_on, ends_on,
              spend_estimate, currency, description,
              method, confidence, source_upload_id, source_locator)
  on public.campaigns to authenticated;
grant insert (tenant_id, company_id, campaign_id, product_id, region_id, location_id,
              title, mechanic, value, value_kind, currency, starts_on, ends_on,
              method, confidence, source_upload_id, source_locator),
      update (campaign_id, product_id, region_id, location_id,
              title, mechanic, value, value_kind, currency, starts_on, ends_on,
              method, confidence, source_upload_id, source_locator)
  on public.promotions to authenticated;

-- A company deletes both by cascade, which the row lock lets pass (0046). Its
-- guard is made again with the same children as before and these two.
do $do$
declare v_args text;
begin
  select pg_catalog.string_agg(pg_catalog.quote_literal(src.relname || ':' || a.attname),
                               ', ' order by src.relname, a.attname)
    into v_args
    from pg_constraint con
    join pg_class src on src.oid = con.conrelid
    join pg_attribute a on a.attrelid = con.conrelid and a.attnum = any (con.conkey)
                       and a.attname <> 'tenant_id'
   where con.contype = 'f' and con.confdeltype = 'c'
     and con.confrelid = 'public.companies'::regclass
     and exists (select 1 from pg_attribute ra
                  where ra.attrelid = con.conrelid
                    and ra.attname = 'review_state' and ra.attnum > 0);
  drop trigger tg_companies_reviewed_child_lock on public.companies;
  execute 'create trigger tg_companies_reviewed_child_lock
             before delete on public.companies for each row
             execute function app.tg_reviewed_child_lock(' || v_args || ')';
end $do$;

-- ---------------------------------------------------------------------------
-- 5. Approved rows, and the review queue
-- ---------------------------------------------------------------------------
create view public.v_approved_campaigns with (security_invoker = true) as
  select k.* from public.campaigns k
    join public.companies c on c.tenant_id = k.tenant_id and c.id = k.company_id
   where k.review_state = 'approved' and c.archived_at is null;
create view public.v_approved_promotions with (security_invoker = true) as
  select o.* from public.promotions o
    join public.companies c on c.tenant_id = o.tenant_id and c.id = o.company_id
   where o.review_state = 'approved' and c.archived_at is null;
revoke all on public.v_approved_campaigns, public.v_approved_promotions from anon, authenticated;
grant select on public.v_approved_campaigns, public.v_approved_promotions to authenticated;

-- The view of 0033 with two more branches; the rest is unchanged.
create or replace view public.v_review_queue with (security_invoker = true) as
with pending as (
  -- One branch per reviewable dimension, normalised to the shape contract §7
  -- names. fx_rates is absent: review-exempt (spec 004 §4.12), so it has no
  -- pending population to queue.
  select 'companies'::app.reviewable_dimension as entity_type,
         tenant_id, id, review_state, method, confidence, source_locator,
         created_at, updated_at
    from public.companies
  union all
  select 'products', tenant_id, id, review_state, method, confidence,
         source_locator, created_at, updated_at from public.products
  union all
  select 'features', tenant_id, id, review_state, method, confidence,
         source_locator, created_at, updated_at from public.features
  union all
  select 'prices', tenant_id, id, review_state, method, confidence,
         source_locator, created_at, updated_at from public.prices
  union all
  select 'revenue', tenant_id, id, review_state, method, confidence,
         source_locator, created_at, updated_at from public.revenue
  union all
  select 'market_share', tenant_id, id, review_state, method, confidence,
         source_locator, created_at, updated_at from public.market_share
  union all
  select 'reviews', tenant_id, id, review_state, method, confidence,
         source_locator, created_at, updated_at from public.reviews
  union all
  select 'messaging', tenant_id, id, review_state, method, confidence,
         source_locator, created_at, updated_at from public.messaging
  union all
  select 'headcount', tenant_id, id, review_state, method, confidence,
         source_locator, created_at, updated_at from public.headcount
  union all
  select 'locations', tenant_id, id, review_state, method, confidence,
         source_locator, created_at, updated_at from public.locations
  union all
  select 'store_images', tenant_id, id, review_state, method, confidence,
         source_locator, created_at, updated_at from public.store_images
  union all
  select 'campaigns', tenant_id, id, review_state, method, confidence,
         source_locator, created_at, updated_at from public.campaigns
  union all
  select 'promotions', tenant_id, id, review_state, method, confidence,
         source_locator, created_at, updated_at from public.promotions
)
select p.tenant_id,
       p.entity_type,
       p.id            as entity_id,
       p.review_state  as state,
       p.method,
       p.confidence,
       p.source_locator,
       p.created_at,
       p.updated_at,
       -- The submitter's own entry: who put this in the queue and when. Taken
       -- from the EARLIEST submitted entry rather than the latest, so a record
       -- that went round the correction loop still shows when it first entered
       -- review -- which is the age a reviewer triaging the queue cares about.
       sub.actor_id    as submitted_by,
       sub.created_at  as submitted_at
  from pending p
  left join lateral (
    select r.actor_id, r.created_at
      from public.record_reviews r
     where r.tenant_id   = p.tenant_id
       and r.entity_type = p.entity_type
       and r.entity_id   = p.id
       and r.to_state    = 'submitted'
     order by r.created_at
     limit 1
  ) sub on true
 where p.review_state in ('submitted', 'under_review',
                          'correction_requested', 'resubmitted');
comment on view public.v_review_queue is
  'The pending population across the thirteen reviewable dimensions (FR-014). '
  'Role gate is at the route; never read by any aggregate (research R8).';
