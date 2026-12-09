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

-- House rule 4.
create or replace trigger tg_user_assignments_tenant_id_immutable
  before update of tenant_id on public.user_assignments
  for each row execute function app.tg_tenant_id_immutable();

-- ---------------------------------------------------------------------------
-- app.tg_assignment_role_guard — FR-033, RD-04
-- ---------------------------------------------------------------------------
-- An assignment is only meaningful for a `field_supervisor`: Owner, Admin and
-- Analyst are not scope-limited (contracts/sql-interface.md section 2), and a
-- Viewer has nothing to submit. Allowing a row for any other role would create a
-- scope that no policy consults — an administrator could believe they had
-- narrowed someone's access when they had not.
create or replace function app.tg_assignment_role_guard() returns trigger
language plpgsql security definer set search_path = '' as $fn$
declare v_role app.member_role;
begin
  -- This trigger is SECURITY DEFINER and reads `memberships` directly, and a
  -- BEFORE trigger runs ahead of the INSERT's RLS WITH CHECK — so an end user who
  -- is not owner/admin of the tenant must be turned away here, with a generic
  -- 42501, BEFORE the role lookup below. Otherwise the P0008 it raises would name
  -- the target's role to someone the policy would have refused outright. A context
  -- with no end user (auth.uid() null — the migration role, a background job) is
  -- exempt, the same carve-out audit.write makes.
  if auth.uid() is not null
     and not app.has_role(new.tenant_id, array['owner','admin']::app.member_role[]) then
    raise exception 'insufficient privilege' using errcode = '42501';
  end if;

  -- FOR SHARE, so a concurrent demotion out of `field_supervisor` cannot commit
  -- between this read and the insert. The table's own foreign key takes only a
  -- FOR KEY SHARE lock, which does not conflict with an UPDATE of `role`, so
  -- without this an assignment created against a role that was being withdrawn
  -- survived the withdrawal in migration 7 and stayed live and usable — FR-036a
  -- promises the opposite.
  select m.role into v_role from public.memberships m
   where m.tenant_id = new.tenant_id and m.user_id = new.user_id
   for share;
  if v_role is distinct from 'field_supervisor' then
    raise exception 'assignments apply only to a field_supervisor, not %',
      coalesce(v_role::text, 'a non-member') using errcode = 'P0008';
  end if;
  return new;
end $fn$;

create trigger tg_assignment_role_guard
  before insert or update of user_id, region_id, location_id on public.user_assignments
  for each row execute function app.tg_assignment_role_guard();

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

-- PUBLIC's built-in EXECUTE default cannot be revoked by default privileges
-- (see the note in migration 1), so it is revoked explicitly here. Trigger
-- functions need no grant at all: Postgres does not check EXECUTE on a function
-- invoked by a trigger, so withholding it costs nothing and closes a direct
-- call path.
revoke all on all functions in schema app from public;
