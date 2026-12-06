-- Migration 12 — P0.3f User assignments table + location deferred CHECK (P0 only; replaced in P2)

create table public.user_assignments (
  id          uuid primary key default gen_random_uuid(),
  tenant_id   uuid not null references public.tenants(id) on delete cascade,
  user_id     uuid not null,
  scope_type  app.assignment_scope not null,
  region_id   uuid null,
  location_id uuid null,
  can_submit  boolean not null default true,
  assigned_by uuid null references auth.users(id) on delete set null,
  created_at  timestamptz not null default now(),
  revoked_at  timestamptz null,
  constraint user_assignments_tenant_id_key unique (tenant_id, id),
  constraint user_assignments_member_fk foreign key (tenant_id, user_id)
    references public.memberships (tenant_id, user_id) on delete cascade,
  constraint user_assignments_region_fk foreign key (tenant_id, region_id)
    references public.regions (tenant_id, id) on delete restrict,
  constraint user_assignments_one_target check (num_nonnulls(region_id, location_id) = 1),
  constraint user_assignments_scope_matches check (
    (scope_type = 'region'   and region_id   is not null) or
    (scope_type = 'location' and location_id is not null)),
  constraint user_assignments_location_deferred check (location_id is null)
);
create unique index user_assignments_live_unique on public.user_assignments
  (tenant_id, user_id, coalesce(region_id, location_id)) where revoked_at is null;
create index user_assignments_user_idx on public.user_assignments (tenant_id, user_id)
  where revoked_at is null;

alter table public.user_assignments enable row level security;
create policy user_assignments_select on public.user_assignments for select to authenticated
  using (user_id = app.current_uid() or app.has_role(tenant_id,
       array['owner','admin','analyst']::app.member_role[]) or app.is_platform_admin());
create policy user_assignments_insert on public.user_assignments for insert to authenticated
  with check (app.has_role(tenant_id, array['owner','admin']::app.member_role[]));
create policy user_assignments_update on public.user_assignments for update to authenticated
  using (app.has_role(tenant_id, array['owner','admin']::app.member_role[]));
create policy user_assignments_delete on public.user_assignments for delete to authenticated
  using (app.has_role(tenant_id, array['owner','admin']::app.member_role[]));

grant select (id, tenant_id, user_id, scope_type, region_id, location_id, can_submit,
              assigned_by, created_at, revoked_at)
  on public.user_assignments to authenticated;
grant insert (tenant_id, user_id, scope_type, region_id, location_id, can_submit, assigned_by)
  on public.user_assignments to authenticated;
grant update (can_submit, revoked_at)
  on public.user_assignments to authenticated;
grant delete on public.user_assignments to authenticated;