-- Migration 18 — spec 004 M4 (T010): prices and revenue.
-- Fields per data-model.md §4.4/§4.6. Stored in original currency only — no
-- pre-converted base amount (FR-005); conversion is read-only via
-- v_prices_base_currency (spec 005+) over fx_rates.
--
-- Precision is enforced in the DATABASE so a direct write cannot bypass it:
-- the two bound comparisons are load-bearing — scale() returns NULL for NaN
-- and ±Infinity, so the scale and digit-length tests would pass them on their
-- own; `amount < 'Infinity'` is what rejects NaN (numeric NaN orders above
-- every other value) and +Infinity, and `amount > '-Infinity'` rejects
-- -Infinity. Accepted amounts keep their original value (FR-005).

create table public.prices (
  id               uuid primary key default gen_random_uuid(),
  tenant_id        uuid not null references public.tenants(id) on delete cascade,
  product_id       uuid not null,
  amount           numeric not null,
  currency         char(3) not null check (currency ~ '^[A-Z]{3}$'),
  effective_from   date not null,
  review_state     app.review_state not null default 'draft',
  method           text not null check (method in ('manual','mapped','ai')),
  confidence       numeric(3,2) null,
  source_upload_id uuid null,
  source_locator   text null,
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now(),
  constraint prices_tenant_id_key unique (tenant_id, id),
  constraint prices_tenant_product_fkey
    foreign key (tenant_id, product_id)
    references public.products (tenant_id, id)
    on delete cascade,
  constraint prices_amount_bounds_chk check (
    amount > '-Infinity'::numeric
    and amount < 'Infinity'::numeric
    and pg_catalog.scale(amount) <= 4
    and pg_catalog.length(pg_catalog.replace(pg_catalog.replace(amount::text, '-', ''), '.', '')) <= 18
  ),
  constraint prices_method_ai_confidence_chk
    check (method <> 'ai' or confidence is not null),
  constraint prices_method_non_ai_confidence_chk
    check (method = 'ai' or confidence is null),
  constraint prices_confidence_range_chk
    check (confidence is null or confidence between 0 and 1),
  constraint prices_method_manual_upload_chk
    check (method <> 'manual' or source_upload_id is null),
  constraint prices_method_mapped_ai_upload_chk
    check (method in ('mapped','ai') or source_upload_id is null)
);

create table public.revenue (
  id               uuid primary key default gen_random_uuid(),
  tenant_id        uuid not null references public.tenants(id) on delete cascade,
  product_id       uuid not null,
  amount           numeric not null,
  currency         char(3) not null check (currency ~ '^[A-Z]{3}$'),
  period           text not null,
  review_state     app.review_state not null default 'draft',
  method           text not null check (method in ('manual','mapped','ai')),
  confidence       numeric(3,2) null,
  source_upload_id uuid null,
  source_locator   text null,
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now(),
  constraint revenue_tenant_id_key unique (tenant_id, id),
  constraint revenue_tenant_product_fkey
    foreign key (tenant_id, product_id)
    references public.products (tenant_id, id)
    on delete cascade,
  constraint revenue_amount_bounds_chk check (
    amount > '-Infinity'::numeric
    and amount < 'Infinity'::numeric
    and pg_catalog.scale(amount) <= 4
    and pg_catalog.length(pg_catalog.replace(pg_catalog.replace(amount::text, '-', ''), '.', '')) <= 18
  ),
  constraint revenue_method_ai_confidence_chk
    check (method <> 'ai' or confidence is not null),
  constraint revenue_method_non_ai_confidence_chk
    check (method = 'ai' or confidence is null),
  constraint revenue_confidence_range_chk
    check (confidence is null or confidence between 0 and 1),
  constraint revenue_method_manual_upload_chk
    check (method <> 'manual' or source_upload_id is null),
  constraint revenue_method_mapped_ai_upload_chk
    check (method in ('mapped','ai') or source_upload_id is null)
);

create index prices_tenant_product_idx  on public.prices  (tenant_id, product_id);
create index revenue_tenant_product_idx on public.revenue (tenant_id, product_id);

create trigger tg_prices_tenant_id_immutable
  before update of tenant_id on public.prices
  for each row execute function app.tg_tenant_id_immutable();
create trigger tg_prices_updated_at
  before update on public.prices
  for each row execute function app.tg_set_updated_at();
create trigger tg_prices_review_state_draft_only
  before insert or update on public.prices
  for each row execute function app.tg_review_state_draft_only();
create trigger tg_prices_method_manual_only
  before insert or update on public.prices
  for each row execute function app.tg_method_manual_only();
create trigger tg_prices_audit
  after insert or update or delete on public.prices
  for each row execute function app.tg_market_data_audit();

create trigger tg_revenue_tenant_id_immutable
  before update of tenant_id on public.revenue
  for each row execute function app.tg_tenant_id_immutable();
create trigger tg_revenue_updated_at
  before update on public.revenue
  for each row execute function app.tg_set_updated_at();
create trigger tg_revenue_review_state_draft_only
  before insert or update on public.revenue
  for each row execute function app.tg_review_state_draft_only();
create trigger tg_revenue_method_manual_only
  before insert or update on public.revenue
  for each row execute function app.tg_method_manual_only();
create trigger tg_revenue_audit
  after insert or update or delete on public.revenue
  for each row execute function app.tg_market_data_audit();

alter table public.prices enable row level security;
create policy prices_select on public.prices for select to authenticated
  using (app.is_member(tenant_id));
create policy prices_insert on public.prices for insert to authenticated
  with check (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));
create policy prices_update on public.prices for update to authenticated
  using (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));
create policy prices_delete on public.prices for delete to authenticated
  using (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));

alter table public.revenue enable row level security;
create policy revenue_select on public.revenue for select to authenticated
  using (app.is_member(tenant_id));
create policy revenue_insert on public.revenue for insert to authenticated
  with check (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));
create policy revenue_update on public.revenue for update to authenticated
  using (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));
create policy revenue_delete on public.revenue for delete to authenticated
  using (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));

revoke all on public.prices  from anon, authenticated, service_role;
revoke all on public.revenue from anon, authenticated, service_role;
grant select on public.prices to authenticated;
grant select on public.revenue to authenticated;
grant insert (tenant_id, product_id, amount, currency, effective_from, method,
              confidence, source_upload_id, source_locator)
  on public.prices to authenticated;
grant update (amount, currency, effective_from, method, confidence, source_upload_id, source_locator)
  on public.prices to authenticated;
grant delete on public.prices to authenticated;
grant insert (tenant_id, product_id, amount, currency, period, method,
              confidence, source_upload_id, source_locator)
  on public.revenue to authenticated;
grant update (amount, currency, period, method, confidence, source_upload_id, source_locator)
  on public.revenue to authenticated;
grant delete on public.revenue to authenticated;
