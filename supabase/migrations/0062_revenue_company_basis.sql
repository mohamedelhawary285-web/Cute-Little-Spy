-- Migration 62 -- spec 015 T025: revenue gets a company, an optional product
-- and a basis (data-model.md Revenue §4, §9-§10, research R3 and R5,
-- contracts/sql-interface.md §1 and §4).
--
-- Today revenue MUST name a product, so a published company total cannot be
-- stored at all, and nothing says whether a figure was reported, estimated or
-- observed. This migration:
--
--   * adds `company_id` (required, backfilled from the product) and the
--     composite FK to companies;
--   * makes `product_id` nullable -- null means a company-level figure;
--   * adds `basis app.figure_basis`, default `estimated` (the product owner's
--     2026-12-22 decision: a request that names none is an estimate, never a
--     published figure);
--   * adds `app.tg_revenue_company`, which fills company_id from the product
--     when omitted and refuses a product/company pair that disagree;
--   * redefines `v_approved_revenue` to join the company directly, so a
--     company-level row is included instead of dropped by the product join;
--   * adds `v_revenue_base_currency`, converting at the period's LAST day
--     (research R5).
--
-- Forward-only and value-preserving: the backfill only fills the new column,
-- with the updated_at and audit triggers off inside this transaction, and the
-- block below proves row count, review_state and updated_at unchanged before
-- it commits.

-- ---------------------------------------------------------------------------
-- 1. The columns (data-model Revenue §4)
-- ---------------------------------------------------------------------------
alter table public.revenue
  add column company_id uuid null,
  -- A default, so existing rows and requests that name none become
  -- `estimated` without a second write. NOT NULL: every figure has a basis.
  add column basis app.figure_basis not null default 'estimated';

-- A company-level figure names no product. The column keeps its composite FK
-- to products, which a null product_id does not engage (MATCH SIMPLE).
alter table public.revenue
  alter column product_id drop not null;

-- Composite FK (house rule 3): a company id from another tenant cannot be
-- attached even if guessed. CASCADE matches the rest of the company chain (a
-- deleted company takes its revenue with it); the tenant FK stays as it is.
alter table public.revenue
  add constraint revenue_tenant_company_fkey
  foreign key (tenant_id, company_id)
  references public.companies (tenant_id, id) on delete cascade;

-- The company-scoped read path (house rule 7).
create index revenue_tenant_company_idx
  on public.revenue (tenant_id, company_id);

-- ---------------------------------------------------------------------------
-- 2. The backfill: company_id from the product.
-- ---------------------------------------------------------------------------
-- The two triggers a value-preserving backfill must not fire: updated_at would
-- stamp every row with now(), and audit would write one market_data.updated
-- row per revenue record for a change no user made. Both are disabled and
-- re-enabled in this same transaction; the DO block proves the three
-- invariants tasks.md names -- row count, review_state and updated_at -- and
-- that every row got a company and the estimated basis, raising (rolling the
-- whole file back) if any moved.
alter table public.revenue disable trigger tg_revenue_updated_at;
alter table public.revenue disable trigger tg_revenue_audit;

do $do$
declare
  v_rows_before  bigint;
  v_print_before text;
  v_rows_after   bigint;
  v_print_after  text;
begin
  select count(*),
         md5(coalesce(string_agg(
               id::text || ':' || review_state::text || ':' || updated_at::text,
               ',' order by id), ''))
    into v_rows_before, v_print_before
    from public.revenue;

  update public.revenue r
     set company_id = p.company_id
    from public.products p
   where p.tenant_id = r.tenant_id
     and p.id = r.product_id
     and r.company_id is null;

  select count(*),
         md5(coalesce(string_agg(
               id::text || ':' || review_state::text || ':' || updated_at::text,
               ',' order by id), ''))
    into v_rows_after, v_print_after
    from public.revenue;

  if v_rows_after <> v_rows_before
     or v_print_after is distinct from v_print_before then
    raise exception
      '0062 backfill changed revenue: rows % -> %, fingerprint % -> %',
      v_rows_before, v_rows_after, v_print_before, v_print_after;
  end if;
  if exists (select 1 from public.revenue where company_id is null) then
    raise exception '0062 backfill left revenue rows with no company';
  end if;
  if exists (select 1 from public.revenue where basis <> 'estimated') then
    raise exception '0062 left revenue rows with a basis other than estimated';
  end if;
end $do$;

alter table public.revenue enable trigger tg_revenue_updated_at;
alter table public.revenue enable trigger tg_revenue_audit;

alter table public.revenue alter column company_id set not null;

-- ---------------------------------------------------------------------------
-- 3. app.tg_revenue_company -- fills or checks company_id (contract §1)
-- ---------------------------------------------------------------------------
-- Invoker, like the other guards: it reads products under the caller's own RLS.
-- A product the caller cannot see is reported as the composite-key refusal the
-- FK would have raised anyway (23503), so a cross-tenant probe learns nothing
-- new. A product/company pair that disagree raise 23514 with the constraint
-- name the API maps to company_mismatch (contract §4).
create or replace function app.tg_revenue_company() returns trigger
language plpgsql security invoker set search_path = '' as $fn$
declare
  v_company uuid;
begin
  if new.product_id is not null then
    select p.company_id into v_company
      from public.products p
     where p.tenant_id = new.tenant_id and p.id = new.product_id;
    if v_company is null then
      raise exception 'revenue product is not in this tenant'
        using errcode = '23503',
              constraint = 'revenue_tenant_product_fkey';
    end if;
    if new.company_id is null then
      new.company_id := v_company;
    elsif new.company_id <> v_company then
      raise exception 'revenue company does not match its product'
        using errcode = '23514',
              constraint = 'revenue_same_company_chk';
    end if;
  end if;
  -- With no product and no company the row is refused by company_id's NOT
  -- NULL -- deliberately NOT raised here: a BEFORE trigger runs before the RLS
  -- WITH CHECK, and raising first would answer a cross-tenant probe with a
  -- constraint error instead of the policy's 42501 (030_isolation sweeps for
  -- exactly that). The API's own model requires one of the two first.
  return new;
end $fn$;

revoke all on function app.tg_revenue_company() from public;

-- Attached AFTER the backfill: the backfill writes company_id itself, and the
-- trigger's product read belongs to the request path, not to a migration.
create trigger tg_revenue_company
  before insert or update of product_id, company_id on public.revenue
  for each row execute function app.tg_revenue_company();

-- ---------------------------------------------------------------------------
-- 4. v_approved_revenue -- join the COMPANY, not the product
-- ---------------------------------------------------------------------------
-- The old definition joined products on product_id, so a company-level row
-- (product_id null) was silently dropped. The archive rule is about the owning
-- company, and company_id is now on the row, so the join is direct.
-- CREATE OR REPLACE appends nothing here (no new columns in the view's own
-- list): the column list is exactly the table's, in table order.
create or replace view public.v_approved_revenue with (security_invoker = true) as
  select r.* from public.revenue r
   join public.companies c
     on c.tenant_id = r.tenant_id and c.id = r.company_id
   where r.review_state = 'approved'
     and c.archived_at is null;

-- ---------------------------------------------------------------------------
-- 5. v_revenue_base_currency -- research R5: the period's LAST day
-- ---------------------------------------------------------------------------
-- A period is a label, not a date, so the rate is the one in force on the
-- last day the label spans: upper(period_label_range(period)) is the exclusive
-- bound, one day less is the last day. A legacy label that is not a period has
-- no range and therefore no rate -- such a row is excluded and counted as
-- unconvertible, exactly like a currency with no rate. Excluded, never zeroed
-- and never passed through unconverted: zeroing would be silently wrong
-- money, and passing it through would mix currencies in one total.
create view public.v_revenue_base_currency with (security_invoker = true) as
  select ar.*,
         fx.rate_to_base             as rate,
         ar.amount * fx.rate_to_base as base_amount
    from public.v_approved_revenue ar
   cross join lateral (
     select f.rate_to_base
       from public.fx_rates f
      where f.tenant_id = ar.tenant_id
        and f.currency  = ar.currency
        and f.valid_from <= (pg_catalog.upper(app.period_label_range(ar.period)) - 1)
      order by f.valid_from desc
      limit 1
   ) fx;

revoke all on public.v_revenue_base_currency from anon, authenticated;
grant select on public.v_revenue_base_currency to authenticated;

comment on view public.v_revenue_base_currency is
  'Approved revenue converted at the rate in force on the period label''s '
  'last day (research R5). A row with no rate by then is excluded, not zeroed.';

-- ---------------------------------------------------------------------------
-- 6. Client grants: the two new columns, never review_state
-- ---------------------------------------------------------------------------
-- company_id is create-only, like product_id: a figure does not change company.
grant insert (company_id, basis), update (basis)
  on public.revenue to authenticated;

-- ---------------------------------------------------------------------------
-- 7. The parent guard on companies names its new child
-- ---------------------------------------------------------------------------
-- revenue_tenant_company_fkey is a new cascade into a reviewable table. 0046
-- derived the guard's arguments from the FK catalog when it ran, so the pair is
-- added here; 490_cascade_parent_guard.sql checks every pair by name.
create or replace trigger tg_companies_reviewed_child_lock
  before delete on public.companies
  for each row execute function app.tg_reviewed_child_lock(
    'headcount:company_id', 'locations:company_id',
    'market_share:subject_company_id', 'revenue:company_id');
