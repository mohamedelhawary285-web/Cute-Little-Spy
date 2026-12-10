-- Migration 22 — spec 004 M8 (T018): store_images. Fields per data-model.md
-- §4.11. The binary lives in a private Storage bucket introduced by spec 006;
-- `url` is the reference only, so it is plain text here (no FK, no bucket yet).

create table public.store_images (
  id               uuid primary key default gen_random_uuid(),
  tenant_id        uuid not null references public.tenants(id) on delete cascade,
  product_id       uuid not null,
  url              text not null,
  alt_text         text null,
  review_state     app.review_state not null default 'draft',
  method           text not null check (method in ('manual','mapped','ai')),
  confidence       numeric(3,2) null,
  source_upload_id uuid null,
  source_locator   text null,
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now(),
  constraint store_images_tenant_id_key unique (tenant_id, id),
  constraint store_images_tenant_product_fkey
    foreign key (tenant_id, product_id) references public.products (tenant_id, id) on delete cascade,
  constraint store_images_method_ai_confidence_chk
    check (method <> 'ai' or confidence is not null),
  constraint store_images_method_non_ai_confidence_chk
    check (method = 'ai' or confidence is null),
  constraint store_images_confidence_range_chk
    check (confidence is null or confidence between 0 and 1),
  constraint store_images_method_manual_upload_chk
    check (method <> 'manual' or source_upload_id is null),
  constraint store_images_method_mapped_ai_upload_chk
    check (method in ('mapped','ai') or source_upload_id is null)
);

create index store_images_tenant_product_idx on public.store_images (tenant_id, product_id);

create trigger tg_store_images_tenant_id_immutable
  before update of tenant_id on public.store_images
  for each row execute function app.tg_tenant_id_immutable();
create trigger tg_store_images_updated_at
  before update on public.store_images
  for each row execute function app.tg_set_updated_at();
create trigger tg_store_images_review_state_draft_only
  before insert or update on public.store_images
  for each row execute function app.tg_review_state_draft_only();
create trigger tg_store_images_method_manual_only
  before insert or update on public.store_images
  for each row execute function app.tg_method_manual_only();
create trigger tg_store_images_audit
  after insert or update or delete on public.store_images
  for each row execute function app.tg_market_data_audit();

alter table public.store_images enable row level security;
create policy store_images_select on public.store_images for select to authenticated
  using (app.is_member(tenant_id));
create policy store_images_insert on public.store_images for insert to authenticated
  with check (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));
create policy store_images_update on public.store_images for update to authenticated
  using (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));
create policy store_images_delete on public.store_images for delete to authenticated
  using (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));

revoke all on public.store_images from anon, authenticated, service_role;
grant select on public.store_images to authenticated;
grant insert (tenant_id, product_id, url, alt_text, method,
              confidence, source_upload_id, source_locator)
  on public.store_images to authenticated;
grant update (url, alt_text, method, confidence, source_upload_id, source_locator)
  on public.store_images to authenticated;
grant delete on public.store_images to authenticated;
