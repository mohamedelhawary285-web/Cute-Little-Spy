-- Migration 11 — P0.3f Regions table + cycle guard

create table public.regions (
  id               uuid not null default gen_random_uuid(),
  tenant_id        uuid not null references public.tenants(id) on delete cascade,
  name_en          text not null check (length(btrim(name_en)) between 1 and 160),
  name_ar          text not null check (length(btrim(name_ar)) between 1 and 160),
  parent_region_id uuid null,
  country          text not null check (country ~ '^[A-Z]{2}$'),
  geom             extensions.geometry(MultiPolygon, 4326) null,
  created_by       uuid null references auth.users(id) on delete set null,
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now(),
  primary key (id),
  constraint regions_tenant_id_key unique (tenant_id, id),
  constraint regions_parent_fk foreign key (tenant_id, parent_region_id)
    references public.regions (tenant_id, id) on delete restrict,
  constraint regions_name_en_unique unique (tenant_id, name_en)
);
create index regions_tenant_parent_idx on public.regions (tenant_id, parent_region_id);
create index regions_geom_gist on public.regions using gist (geom);

create or replace trigger tg_regions_tenant_id_immutable
  before update of tenant_id on public.regions
  for each row execute function app.tg_tenant_id_immutable();
create or replace trigger tg_regions_updated_at
  before update on public.regions
  for each row execute function app.tg_set_updated_at();

alter table public.regions enable row level security;
create policy regions_select on public.regions for select to authenticated
  using (app.is_member(tenant_id) or app.is_platform_admin());
create policy regions_insert on public.regions for insert to authenticated
  with check (app.has_role(tenant_id, array['owner','admin']::app.member_role[]));
create policy regions_update on public.regions for update to authenticated
  using (app.has_role(tenant_id, array['owner','admin']::app.member_role[]));
create policy regions_delete on public.regions for delete to authenticated
  using (app.has_role(tenant_id, array['owner','admin']::app.member_role[]));

grant select (id, tenant_id, name_en, name_ar, parent_region_id, country, geom,
              created_by, created_at, updated_at)
  on public.regions to authenticated;
grant insert (tenant_id, name_en, name_ar, parent_region_id, country, geom, created_by)
  on public.regions to authenticated;
grant update (name_en, name_ar, parent_region_id, country, geom, updated_at)
  on public.regions to authenticated;
grant delete on public.regions to authenticated;