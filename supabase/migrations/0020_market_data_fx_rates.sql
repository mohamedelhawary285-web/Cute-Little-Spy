-- Migration 20 — spec 004 M6 (T014): fx_rates.
-- Fields per data-model.md §4.12: tenant-maintained operational config — it
-- carries the §2 provenance block but is exempt from the review gate (its rows
-- are consumed the moment they are inserted; v_prices_base_currency in spec
-- 005 reads them regardless of review_state, so a tenant's own rate never
-- waits for approval).
--
-- The base-currency anchor is a trigger, not a CHECK: whether
-- currency = tenants.base_currency can only be decided by reading another
-- table. It raises 23514 (validation_failed 422 — no §8 slug is defined for
-- it, so the generic CHECK-rejection outcome is the honest one).

create table public.fx_rates (
  id               uuid primary key default gen_random_uuid(),
  tenant_id        uuid not null references public.tenants(id) on delete cascade,
  currency         char(3) not null check (currency ~ '^[A-Z]{3}$'),
  rate_to_base     numeric not null check (rate_to_base > 0 and rate_to_base < 'Infinity'::numeric),
  valid_from       date not null,
  review_state     app.review_state not null default 'draft',
  method           text not null check (method in ('manual','mapped','ai')),
  confidence       numeric(3,2) null,
  source_upload_id uuid null,
  source_locator   text null,
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now(),
  constraint fx_rates_tenant_id_key unique (tenant_id, id),
  constraint fx_rates_tenant_currency_valid_from_key unique (tenant_id, currency, valid_from),
  constraint fx_rates_method_ai_confidence_chk
    check (method <> 'ai' or confidence is not null),
  constraint fx_rates_method_non_ai_confidence_chk
    check (method = 'ai' or confidence is null),
  constraint fx_rates_confidence_range_chk
    check (confidence is null or confidence between 0 and 1),
  constraint fx_rates_method_manual_upload_chk
    check (method <> 'manual' or source_upload_id is null),
  constraint fx_rates_method_mapped_ai_upload_chk
    check (method in ('mapped','ai') or source_upload_id is null)
);

create index fx_rates_tenant_currency_idx on public.fx_rates (tenant_id, currency, valid_from desc);

-- The anchor: for the row whose currency IS the tenant's base, rate_to_base
-- must be 1. SECURITY DEFINER so the tenants lookup is not narrowed by the
-- writer's RLS view of tenants — the invariant must hold for every writer,
-- including one whose tenants row it could not itself select.
create or replace function app.tg_fx_rates_base_is_one() returns trigger
language plpgsql security definer set search_path = '' as $fn$
declare v_base text;
begin
  select t.base_currency into v_base
    from public.tenants t where t.id = new.tenant_id;
  if new.currency = v_base and new.rate_to_base <> 1 then
    raise exception 'the base-currency rate must be exactly 1'
      using errcode = '23514';
  end if;
  return new;
end $fn$;

create trigger tg_fx_rates_base_is_one
  before insert or update of currency, rate_to_base on public.fx_rates
  for each row execute function app.tg_fx_rates_base_is_one();

-- The other half of the same anchor. tg_fx_rates_base_is_one fires on fx_rates
-- writes only, so it cannot see the inverse move: tenants.base_currency is in
-- 0005's update grant and is not one of tg_columns_immutable's guarded columns
-- ('status','slug','created_by'), so an Owner or Admin may change it at any
-- time. Switch the base from SAR to USD and the existing USD row — rate 3.75,
-- perfectly valid a moment ago — becomes the base row at a rate that is not 1,
-- with no fx_rates write to fire the trigger above. v_prices_base_currency
-- (spec 005) then converts every price against it, and fx_rates is exempt from
-- the review gate, so nothing holds the bad rate back. Same invariant, same
-- 23514, enforced from the tenants side.
--
-- DEFERRABLE INITIALLY DEFERRED so the check runs at COMMIT, not mid-statement:
-- re-basing a tenant legitimately means rewriting its rates and its
-- base_currency together, and a deferred constraint lets those statements
-- arrive in either order inside one transaction. An immediate trigger would
-- reject the correct sequence purely for being ordered tenants-first.
create or replace function app.tg_tenants_base_currency_fx_consistent() returns trigger
language plpgsql security definer set search_path = '' as $fn$
declare v_bad_rate numeric;
begin
  select f.rate_to_base into v_bad_rate
    from public.fx_rates f
   where f.tenant_id = new.id
     and f.currency = new.base_currency
     and f.rate_to_base <> 1
   limit 1;
  if v_bad_rate is not null then
    raise exception
      'base_currency % has an fx_rates row at rate %; the base-currency rate must be exactly 1',
      new.base_currency, v_bad_rate
      using errcode = '23514';
  end if;
  return null;
end $fn$;

create constraint trigger tg_tenants_base_currency_fx_consistent
  after update of base_currency on public.tenants
  deferrable initially deferred
  for each row execute function app.tg_tenants_base_currency_fx_consistent();

create trigger tg_fx_rates_tenant_id_immutable
  before update of tenant_id on public.fx_rates
  for each row execute function app.tg_tenant_id_immutable();
create trigger tg_fx_rates_updated_at
  before update on public.fx_rates
  for each row execute function app.tg_set_updated_at();
create trigger tg_fx_rates_review_state_draft_only
  before insert or update on public.fx_rates
  for each row execute function app.tg_review_state_draft_only();
create trigger tg_fx_rates_method_manual_only
  before insert or update on public.fx_rates
  for each row execute function app.tg_method_manual_only();
create trigger tg_fx_rates_audit
  after insert or update or delete on public.fx_rates
  for each row execute function app.tg_market_data_audit();

-- This migration created two functions in `app` (tg_fx_rates_base_is_one and
-- tg_tenants_base_currency_fx_consistent), and
-- CREATE FUNCTION grants EXECUTE to PUBLIC by default — the baseline
-- (010_grants.sql: no function in app or audit executable by anon) holds only
-- if every function-creating migration revokes explicitly, as the foundation
-- migrations each do.
revoke all on all functions in schema app from public;

alter table public.fx_rates enable row level security;
create policy fx_rates_select on public.fx_rates for select to authenticated
  using (app.is_member(tenant_id));
create policy fx_rates_insert on public.fx_rates for insert to authenticated
  with check (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));
create policy fx_rates_update on public.fx_rates for update to authenticated
  using (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));
create policy fx_rates_delete on public.fx_rates for delete to authenticated
  using (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));

revoke all on public.fx_rates from anon, authenticated, service_role;
grant select on public.fx_rates to authenticated;
grant insert (tenant_id, currency, rate_to_base, valid_from, method,
              confidence, source_upload_id, source_locator)
  on public.fx_rates to authenticated;
grant update (currency, rate_to_base, valid_from, method, confidence, source_upload_id, source_locator)
  on public.fx_rates to authenticated;
grant delete on public.fx_rates to authenticated;
