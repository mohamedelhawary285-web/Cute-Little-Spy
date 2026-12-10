-- Migration 21 — spec 004 M7 (T016): locations (PostGIS geom, GiST index).
-- Fields per data-model.md §4.10. research.md R2: the JSON field order is
-- (lat, long) but PostGIS point order is (x = longitude, y = latitude); the
-- API builds the point LONGITUDE-FIRST and this column stores WGS84 geography.
-- geom is nullable — a location may have no coordinates.
--
-- The user_assignments composite FK and the drop of the P0
-- CHECK (location_id IS NULL) are spec 006's (D40), not here; locations is
-- created now so that later migration has its target.

create extension if not exists postgis;

create table public.locations (
  id               uuid primary key default gen_random_uuid(),
  tenant_id        uuid not null references public.tenants(id) on delete cascade,
  region_id        uuid not null,
  name             text not null,
  address          text null,
  country          char(2) not null check (country ~ '^[A-Z]{2}$'),
  geom             geography(Point, 4326) null,
  review_state     app.review_state not null default 'draft',
  method           text not null check (method in ('manual','mapped','ai')),
  confidence       numeric(3,2) null,
  source_upload_id uuid null,
  source_locator   text null,
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now(),
  constraint locations_tenant_id_key unique (tenant_id, id),
  constraint locations_tenant_region_fkey
    foreign key (tenant_id, region_id) references public.regions (tenant_id, id) on delete cascade,
  constraint locations_method_ai_confidence_chk
    check (method <> 'ai' or confidence is not null),
  constraint locations_method_non_ai_confidence_chk
    check (method = 'ai' or confidence is null),
  constraint locations_confidence_range_chk
    check (confidence is null or confidence between 0 and 1),
  constraint locations_method_manual_upload_chk
    check (method <> 'manual' or source_upload_id is null),
  constraint locations_method_mapped_ai_upload_chk
    check (method in ('mapped','ai') or source_upload_id is null)
);

create index locations_tenant_region_idx on public.locations (tenant_id, region_id);
create index locations_geom_gix on public.locations using gist (geom);

create trigger tg_locations_tenant_id_immutable
  before update of tenant_id on public.locations
  for each row execute function app.tg_tenant_id_immutable();
create trigger tg_locations_updated_at
  before update on public.locations
  for each row execute function app.tg_set_updated_at();
create trigger tg_locations_review_state_draft_only
  before insert or update on public.locations
  for each row execute function app.tg_review_state_draft_only();
create trigger tg_locations_method_manual_only
  before insert or update on public.locations
  for each row execute function app.tg_method_manual_only();
create trigger tg_locations_audit
  after insert or update or delete on public.locations
  for each row execute function app.tg_market_data_audit();

alter table public.locations enable row level security;
create policy locations_select on public.locations for select to authenticated
  using (app.is_member(tenant_id));
create policy locations_insert on public.locations for insert to authenticated
  with check (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));
create policy locations_update on public.locations for update to authenticated
  using (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));
create policy locations_delete on public.locations for delete to authenticated
  using (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));

revoke all on public.locations from anon, authenticated, service_role;
grant select on public.locations to authenticated;
grant insert (tenant_id, region_id, name, address, country, geom, method,
              confidence, source_upload_id, source_locator)
  on public.locations to authenticated;
grant update (region_id, name, address, country, geom, method, confidence, source_upload_id, source_locator)
  on public.locations to authenticated;
grant delete on public.locations to authenticated;

-- `create extension postgis` adds functions to public; the grants baseline
-- only constrains the app/audit schemas, so no function revoke is needed here
-- — but postgis must not be writable by client roles either: its default ACL
-- already grants EXECUTE on its functions to PUBLIC, which is read-only
-- utility surface and stays as installed.
