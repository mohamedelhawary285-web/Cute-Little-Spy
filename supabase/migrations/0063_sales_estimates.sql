-- Migration 63 -- spec 015 T026: sales estimates (data-model.md §5, §9,
-- contracts/sql-interface.md §5, research R4).
--
-- A sales estimate is a branch-level or unit-level figure: a value with a
-- product, a branch or a unit count. A company total with none of those is
-- revenue, and is refused here (sales_estimates_detail_chk) so the two
-- tables never hold the same kind of number.
--
-- It is REVIEWABLE, like every market-data table: it carries the provenance
-- block of spec 004 §2, the four guards of spec 005, the approved-only select
-- policy (which here also refuses Field Supervisors -- data-model §1, FR-003),
-- an approved view, a review-queue branch and column grants that omit
-- review_state. Every registration point of contracts/sql-interface.md §5 is
-- in this file, and 525_sales_estimates.sql checks each.

-- ---------------------------------------------------------------------------
-- 1. The same-company keys (data-model §7 note)
-- ---------------------------------------------------------------------------
-- "Must belong to company_id" is a composite FK, and a composite FK needs a
-- unique key on the parent triple. id is already the primary key, so these add
-- no new uniqueness of their own -- they are the reference targets only.
alter table public.products
  add constraint products_tenant_company_id_key unique (tenant_id, company_id, id);
alter table public.locations
  add constraint locations_tenant_company_id_key unique (tenant_id, company_id, id);

-- ---------------------------------------------------------------------------
-- 2. The reviewable_dimension domain gains sales_estimates
-- ---------------------------------------------------------------------------
-- A domain, not a per-table CHECK: dropping and re-adding its one constraint is
-- how a closed vocabulary grows. Rows in the existing tables are unaffected --
-- the new list is a superset.
--
-- `tenants_auto_approve_dimensions_valid` (0051) casts a column to the domain,
-- so Postgres refuses to alter the domain while it exists (0A000). It is
-- dropped and re-added verbatim around the change, inside this transaction --
-- no other session ever sees the tenants table without it.
alter table public.tenants
  drop constraint tenants_auto_approve_dimensions_valid;
alter domain app.reviewable_dimension
  drop constraint reviewable_dimension_check;
alter domain app.reviewable_dimension
  add constraint reviewable_dimension_check
  check (value in ('companies','products','features','prices','revenue',
                   'market_share','reviews','messaging','headcount',
                   'locations','store_images','sales_estimates'));
alter table public.tenants
  add constraint tenants_auto_approve_dimensions_valid check (
    pg_catalog.array_position(auto_approve_dimensions, null) is null
    and (auto_approve_dimensions::app.reviewable_dimension[]) is not null);

-- ---------------------------------------------------------------------------
-- 3. public.sales_estimates
-- ---------------------------------------------------------------------------
create table public.sales_estimates (
  id               uuid primary key default gen_random_uuid(),
  tenant_id        uuid not null references public.tenants(id) on delete cascade,
  company_id       uuid not null,
  product_id       uuid null,
  location_id      uuid null,
  period           text not null,
  value            numeric not null,
  currency         char(3) not null check (currency ~ '^[A-Z]{3}$'),
  units            numeric null,
  -- No default: a caller must say whether the figure is reported,
  -- estimated or observed (data-model §5).
  basis            app.figure_basis not null,
  -- The §2 provenance + review block.
  review_state     app.review_state not null default 'draft',
  method           text not null check (method in ('manual','mapped','ai')),
  confidence       numeric(3,2) null,
  source_upload_id uuid null,
  source_locator   text null,
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now(),
  constraint sales_estimates_tenant_id_key unique (tenant_id, id),
  constraint sales_estimates_tenant_company_fkey
    foreign key (tenant_id, company_id)
    references public.companies (tenant_id, id) on delete cascade,
  -- Named *_same_company_* so the API maps the refusal to company_mismatch
  -- (sql-interface §4 names the pattern for both the FK and the CHECK form).
  constraint sales_estimates_product_same_company_fkey
    foreign key (tenant_id, company_id, product_id)
    references public.products (tenant_id, company_id, id) on delete cascade,
  constraint sales_estimates_location_same_company_fkey
    foreign key (tenant_id, company_id, location_id)
    references public.locations (tenant_id, company_id, id) on delete cascade,
  -- At least one of product, branch and units: otherwise this is company
  -- revenue, which belongs in `revenue` (research R4).
  constraint sales_estimates_detail_chk
    check (pg_catalog.num_nonnulls(product_id, location_id, units) >= 1),
  -- The value bounds of 0018, with the sign flipped: a sales figure is 0 or
  -- more. The two bound comparisons are load-bearing: scale() returns NULL for
  -- NaN and infinities, so only the comparisons reject them.
  constraint sales_estimates_value_bounds_chk check (
    value >= 0
    and value < 'Infinity'::numeric
    and pg_catalog.scale(value) <= 4
    and pg_catalog.length(pg_catalog.replace(pg_catalog.replace(value::text, '-', ''), '.', '')) <= 18
  ),
  constraint sales_estimates_units_bounds_chk check (
    units is null or (
      units >= 0
      and units < 'Infinity'::numeric
      and pg_catalog.scale(units) <= 4
      and pg_catalog.length(pg_catalog.replace(pg_catalog.replace(units::text, '-', ''), '.', '')) <= 18)
  ),
  constraint sales_estimates_method_ai_confidence_chk
    check (method <> 'ai' or confidence is not null),
  constraint sales_estimates_method_non_ai_confidence_chk
    check (method = 'ai' or confidence is null),
  constraint sales_estimates_confidence_range_chk
    check (confidence is null or confidence between 0 and 1),
  constraint sales_estimates_method_manual_upload_chk
    check (method <> 'manual' or source_upload_id is null),
  constraint sales_estimates_method_mapped_ai_upload_chk
    check (method in ('mapped','ai') or source_upload_id is null)
);

create index sales_estimates_tenant_company_idx
  on public.sales_estimates (tenant_id, company_id);
create index sales_estimates_tenant_product_idx
  on public.sales_estimates (tenant_id, product_id) where product_id is not null;
create index sales_estimates_tenant_location_idx
  on public.sales_estimates (tenant_id, location_id) where location_id is not null;
create index sales_estimates_tenant_period_idx
  on public.sales_estimates (tenant_id, period);

comment on table public.sales_estimates is
  'Branch- or unit-level sales figures. A company total with no product, '
  'branch or units is revenue, not a sales estimate (data-model.md section 5).';

-- ---------------------------------------------------------------------------
-- 4. The triggers: the four guards, the audit, and the period label
-- ---------------------------------------------------------------------------
create trigger tg_sales_estimates_tenant_id_immutable
  before update of tenant_id on public.sales_estimates
  for each row execute function app.tg_tenant_id_immutable();
create trigger tg_sales_estimates_updated_at
  before update on public.sales_estimates
  for each row execute function app.tg_set_updated_at();
create trigger tg_sales_estimates_review_state_immutable
  before update of review_state on public.sales_estimates
  for each row execute function app.tg_review_state_immutable();
create trigger tg_sales_estimates_reviewed_row_lock
  before update or delete on public.sales_estimates
  for each row execute function app.tg_reviewed_row_lock();
create trigger tg_sales_estimates_method_manual_only
  before insert or update on public.sales_estimates
  for each row execute function app.tg_method_manual_only();
create trigger tg_sales_estimates_audit
  after insert or update or delete on public.sales_estimates
  for each row execute function app.tg_market_data_audit();
create trigger tg_sales_estimates_period_label_valid
  before insert or update of period on public.sales_estimates
  for each row execute function app.tg_period_label_valid();

-- ---------------------------------------------------------------------------
-- 5. RLS: the four policies, with the Field Supervisor refused on read
-- ---------------------------------------------------------------------------
alter table public.sales_estimates enable row level security;

-- Read: members, except a Field Supervisor -- refused outright until their
-- assigned areas can be enforced (FR-003, data-model §1) -- and a Viewer sees
-- approved rows only (0032's rule, written here rather than narrowed later).
create policy sales_estimates_select on public.sales_estimates
  for select to authenticated
  using (
    app.is_member(tenant_id)
    and not app.has_role(tenant_id, array['field_supervisor']::app.member_role[])
    and (
      not app.has_role(tenant_id, array['viewer']::app.member_role[])
      or review_state = 'approved'
    )
  );
create policy sales_estimates_insert on public.sales_estimates
  for insert to authenticated
  with check (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));
create policy sales_estimates_update on public.sales_estimates
  for update to authenticated
  using (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));
create policy sales_estimates_delete on public.sales_estimates
  for delete to authenticated
  using (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));

-- ---------------------------------------------------------------------------
-- 6. Grants: every data column, and never review_state
-- ---------------------------------------------------------------------------
revoke all on public.sales_estimates from anon, authenticated, service_role;
grant select on public.sales_estimates to authenticated, service_role;
grant insert (tenant_id, company_id, product_id, location_id, period, value,
              currency, units, basis, method, confidence, source_upload_id,
              source_locator)
  on public.sales_estimates to authenticated;
-- company_id is create-only: the owning company of a record does not change.
grant update (product_id, location_id, period, value, currency, units, basis,
              method, confidence, source_upload_id, source_locator)
  on public.sales_estimates to authenticated;
grant delete on public.sales_estimates to authenticated;

-- ---------------------------------------------------------------------------
-- 6b. The parent guards on locations, companies and products
-- ---------------------------------------------------------------------------
-- `sales_estimates_location_same_company_fkey` is a new ON DELETE CASCADE into
-- a table that carries review_state, so the drift guard in
-- 490_cascade_parent_guard.sql requires a parent guard: a client deleting a
-- branch must not destroy under-review or approved sales estimates through the
-- cascade (which runs as the table owner and would pass the row lock).
-- 0046 derived these pairs from the FK catalog when it ran; this is the one it
-- has not seen yet, in the same shape it would generate.
create trigger tg_locations_reviewed_child_lock
  before delete on public.locations
  for each row execute function app.tg_reviewed_child_lock('sales_estimates:location_id');
-- companies and products already have a guard; each gains the new child.
create or replace trigger tg_companies_reviewed_child_lock
  before delete on public.companies
  for each row execute function app.tg_reviewed_child_lock(
    'headcount:company_id', 'locations:company_id',
    'market_share:subject_company_id', 'revenue:company_id',
    'sales_estimates:company_id');
create or replace trigger tg_products_reviewed_child_lock
  before delete on public.products
  for each row execute function app.tg_reviewed_child_lock(
    'features:product_id', 'market_share:subject_product_id',
    'messaging:product_id', 'prices:product_id', 'revenue:product_id',
    'reviews:product_id', 'sales_estimates:product_id',
    'store_images:product_id');

-- ---------------------------------------------------------------------------
-- 7. The approved view and the base-currency view (data-model §9)
-- ---------------------------------------------------------------------------
create view public.v_approved_sales_estimates with (security_invoker = true) as
  select s.* from public.sales_estimates s
   join public.companies c
     on c.tenant_id = s.tenant_id and c.id = s.company_id
   where s.review_state = 'approved'
     and c.archived_at is null;

-- Conversion at the period label's last day, exactly as v_revenue_base_currency
-- (research R5): a row with no rate by then is excluded, never zeroed.
create view public.v_sales_base_currency with (security_invoker = true) as
  select ase.*,
         fx.rate_to_base            as rate,
         ase.value * fx.rate_to_base as base_amount
    from public.v_approved_sales_estimates ase
   cross join lateral (
     select f.rate_to_base
       from public.fx_rates f
      where f.tenant_id = ase.tenant_id
        and f.currency  = ase.currency
        and f.valid_from <= (pg_catalog.upper(app.period_label_range(ase.period)) - 1)
      order by f.valid_from desc
      limit 1
   ) fx;

revoke all on public.v_approved_sales_estimates from anon, authenticated;
revoke all on public.v_sales_base_currency from anon, authenticated;
grant select on public.v_approved_sales_estimates to authenticated;
grant select on public.v_sales_base_currency to authenticated;

-- ---------------------------------------------------------------------------
-- 8. v_review_queue gains its branch (sql-interface §5)
-- ---------------------------------------------------------------------------
-- Restated from 0033 with one more union branch. The role gate stays at the
-- route; the view is security_invoker, so the policies above apply to it.
create or replace view public.v_review_queue with (security_invoker = true) as
with pending as (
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
  select 'sales_estimates', tenant_id, id, review_state, method, confidence,
         source_locator, created_at, updated_at from public.sales_estimates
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
