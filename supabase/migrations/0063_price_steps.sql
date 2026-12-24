-- Migration 63 -- spec 015 T098 (US12): where a price was seen, and each
-- approved price with the one before it.
--
-- Contracts: data-model.md §4, §7 and §8, sql-interface.md §1.

-- ---------------------------------------------------------------------------
-- 1. Where a price was seen (FR-066)
-- ---------------------------------------------------------------------------
create type app.price_source_kind as enum
  ('store_visit', 'website', 'campaign', 'flyer', 'other');

-- Nullable: the prices that exist today do not say. The note goes in the
-- existing source_locator.
alter table public.prices add column source_kind app.price_source_kind;
comment on column public.prices.source_kind is
  'Where the price was seen (FR-066). Null when not recorded.';

grant insert (source_kind), update (source_kind) on public.prices to authenticated;

-- `select pr.*` was expanded when 0031 created the view, so the new column is
-- not in it until the view is replaced. It is the last column of the table, so
-- the replacement only appends. v_prices_base_currency does not need it.
create or replace view public.v_approved_prices with (security_invoker = true) as
  select pr.* from public.prices pr
   join public.products p on p.tenant_id = pr.tenant_id and p.id = pr.product_id
   join public.companies c on c.tenant_id = p.tenant_id and c.id = p.company_id
   where pr.review_state = 'approved' and c.archived_at is null;

-- ---------------------------------------------------------------------------
-- 2. Today, in the tenant's timezone
-- ---------------------------------------------------------------------------
-- Invoker: null for a tenant the caller cannot see.
create or replace function app.tenant_today(p_tenant_id uuid) returns date
language sql stable security invoker set search_path = '' as $fn$
  select (pg_catalog.now() at time zone t.timezone)::date
    from public.tenants t
   where t.id = p_tenant_id
$fn$;
comment on function app.tenant_today(uuid) is
  'Today''s date in the tenant''s timezone; null for a tenant the caller cannot see.';
revoke all on function app.tenant_today(uuid) from public;
grant execute on function app.tenant_today(uuid) to authenticated, service_role;

-- ---------------------------------------------------------------------------
-- 3. Each approved price with the one before it
-- ---------------------------------------------------------------------------
-- One order decides everything: start date, then when it was recorded, then
-- id. So of two prices with one start date the later entry is current, and a
-- product never has two current prices.
--
-- A price is current when it has started and the next one has not. A price
-- that starts later is a step like any other, and is not current.
--
-- The window runs per product and the partition holds the tenant, so a filter
-- on either is applied before the window, not after it. `offset 0` keeps
-- app.tenant_today to one call per tenant instead of one per price.
create view public.v_approved_price_steps with (security_invoker = true) as
  select s.id, s.tenant_id, p.company_id, s.product_id,
         s.amount, s.currency, s.effective_from,
         s.source_kind, s.source_locator, s.created_at,
         s.previous_amount, s.previous_currency,
         case when s.previous_currency = s.currency
              then s.amount - s.previous_amount end as change,
         -- No percentage of nothing: a previous price of 0 has none.
         case when s.previous_currency = s.currency and s.previous_amount > 0
              then pg_catalog.round((s.amount - s.previous_amount) * 100
                                    / s.previous_amount, 1) end as change_pct,
         (s.effective_from <= d.today
          and (s.next_from is null or s.next_from > d.today)) as is_current
    from public.tenants t
   cross join lateral (select app.tenant_today(t.id) as today offset 0) d
    join (select ap.*,
                 pg_catalog.lag(ap.amount) over w as previous_amount,
                 pg_catalog.lag(ap.currency) over w as previous_currency,
                 pg_catalog.lead(ap.effective_from) over w as next_from
            from public.v_approved_prices ap
          window w as (partition by ap.tenant_id, ap.product_id
                       order by ap.effective_from, ap.created_at, ap.id)) s
      on s.tenant_id = t.id
    join public.products p on p.tenant_id = s.tenant_id and p.id = s.product_id;

comment on view public.v_approved_price_steps is
  'Approved prices of companies that are not archived, each with the approved '
  'price before it. change is null for a first price and across currencies; '
  'change_pct also when the previous price is 0. is_current is judged on '
  'today in the tenant''s timezone.';

revoke all on public.v_approved_price_steps from anon, authenticated;
grant select on public.v_approved_price_steps to authenticated;
