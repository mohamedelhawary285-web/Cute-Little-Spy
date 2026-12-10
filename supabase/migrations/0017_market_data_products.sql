-- Migration 17 — spec 004 M3 (T008): products and features.
-- Fields per data-model.md §4.2/§4.3. The products → companies composite FK is
-- ON DELETE RESTRICT (deleting a company that still has products raises
-- 23503 on DELETE, mapped to company_in_use 409); the separate tenant FK stays
-- ON DELETE CASCADE (house rule 1) — the two do not collide, as the foundation
-- verified on PostgreSQL 17.12 (data-model.md §4.2).
--
-- Delete behaviour of the dimension children (features here, and every other
-- dimension in M4–M8): ON DELETE CASCADE. data-model.md names RESTRICT only
-- for products → companies; a child record has no independent life, so
-- removing the product removes its records (their audit rows fire with it).

create table public.products (
  id               uuid primary key default gen_random_uuid(),
  tenant_id        uuid not null references public.tenants(id) on delete cascade,
  company_id       uuid not null,
  sku              text not null,
  name             text not null,
  category         text null,
  review_state     app.review_state not null default 'draft',
  method           text not null check (method in ('manual','mapped','ai')),
  confidence       numeric(3,2) null,
  source_upload_id uuid null,
  source_locator   text null,
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now(),
  constraint products_tenant_id_key unique (tenant_id, id),
  constraint products_tenant_company_fkey
    foreign key (tenant_id, company_id)
    references public.companies (tenant_id, id)
    on delete restrict,
  constraint products_tenant_company_sku_key unique (tenant_id, company_id, sku),
  constraint products_method_ai_confidence_chk
    check (method <> 'ai' or confidence is not null),
  constraint products_method_non_ai_confidence_chk
    check (method = 'ai' or confidence is null),
  constraint products_confidence_range_chk
    check (confidence is null or confidence between 0 and 1),
  constraint products_method_manual_upload_chk
    check (method <> 'manual' or source_upload_id is null),
  constraint products_method_mapped_ai_upload_chk
    check (method in ('mapped','ai') or source_upload_id is null)
);

create table public.features (
  id               uuid primary key default gen_random_uuid(),
  tenant_id        uuid not null references public.tenants(id) on delete cascade,
  product_id       uuid not null,
  name             text not null,
  description      text null,
  review_state     app.review_state not null default 'draft',
  method           text not null check (method in ('manual','mapped','ai')),
  confidence       numeric(3,2) null,
  source_upload_id uuid null,
  source_locator   text null,
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now(),
  constraint features_tenant_id_key unique (tenant_id, id),
  constraint features_tenant_product_fkey
    foreign key (tenant_id, product_id)
    references public.products (tenant_id, id)
    on delete cascade,
  constraint features_method_ai_confidence_chk
    check (method <> 'ai' or confidence is not null),
  constraint features_method_non_ai_confidence_chk
    check (method = 'ai' or confidence is null),
  constraint features_confidence_range_chk
    check (confidence is null or confidence between 0 and 1),
  constraint features_method_manual_upload_chk
    check (method <> 'manual' or source_upload_id is null),
  constraint features_method_mapped_ai_upload_chk
    check (method in ('mapped','ai') or source_upload_id is null)
);

create index products_tenant_company_idx on public.products (tenant_id, company_id);
create index features_tenant_product_idx on public.features (tenant_id, product_id);

create trigger tg_products_tenant_id_immutable
  before update of tenant_id on public.products
  for each row execute function app.tg_tenant_id_immutable();
create trigger tg_products_updated_at
  before update on public.products
  for each row execute function app.tg_set_updated_at();
create trigger tg_products_review_state_draft_only
  before insert or update on public.products
  for each row execute function app.tg_review_state_draft_only();
create trigger tg_products_method_manual_only
  before insert or update on public.products
  for each row execute function app.tg_method_manual_only();
create trigger tg_products_audit
  after insert or update or delete on public.products
  for each row execute function app.tg_market_data_audit();

create trigger tg_features_tenant_id_immutable
  before update of tenant_id on public.features
  for each row execute function app.tg_tenant_id_immutable();
create trigger tg_features_updated_at
  before update on public.features
  for each row execute function app.tg_set_updated_at();
create trigger tg_features_review_state_draft_only
  before insert or update on public.features
  for each row execute function app.tg_review_state_draft_only();
create trigger tg_features_method_manual_only
  before insert or update on public.features
  for each row execute function app.tg_method_manual_only();
create trigger tg_features_audit
  after insert or update or delete on public.features
  for each row execute function app.tg_market_data_audit();

alter table public.products enable row level security;
create policy products_select on public.products for select to authenticated
  using (app.is_member(tenant_id));
create policy products_insert on public.products for insert to authenticated
  with check (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));
create policy products_update on public.products for update to authenticated
  using (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));
create policy products_delete on public.products for delete to authenticated
  using (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));

alter table public.features enable row level security;
create policy features_select on public.features for select to authenticated
  using (app.is_member(tenant_id));
create policy features_insert on public.features for insert to authenticated
  with check (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));
create policy features_update on public.features for update to authenticated
  using (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));
create policy features_delete on public.features for delete to authenticated
  using (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));

revoke all on public.products  from anon, authenticated, service_role;
revoke all on public.features  from anon, authenticated, service_role;
grant select on public.products to authenticated;
grant select on public.features to authenticated;
grant insert (tenant_id, company_id, sku, name, category, method,
              confidence, source_upload_id, source_locator)
  on public.products to authenticated;
grant update (sku, name, category, method, confidence, source_upload_id, source_locator)
  on public.products to authenticated;
grant delete on public.products to authenticated;
grant insert (tenant_id, product_id, name, description, method,
              confidence, source_upload_id, source_locator)
  on public.features to authenticated;
grant update (name, description, method, confidence, source_upload_id, source_locator)
  on public.features to authenticated;
grant delete on public.features to authenticated;
