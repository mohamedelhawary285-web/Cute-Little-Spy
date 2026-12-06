-- Migration 4 — P0.3d Authorization helpers: current_uid, has_membership, is_member, has_role,
-- is_platform_admin, shares_active_tenant, region_descendants, assigned_region_ids, in_assigned_scope.
-- All PL/pgSQL, stable, security definer, set search_path = ''.

create or replace function app.current_uid() returns uuid
language plpgsql stable security definer set search_path = '' as $fn$
begin return auth.uid(); end $fn$;

create or replace function app.has_membership(p_tenant uuid) returns boolean
language plpgsql stable security definer set search_path = '' as $fn$
begin
  if p_tenant is null then return false; end if;
  return exists (select 1 from public.memberships m
                  where m.tenant_id = p_tenant and m.user_id = auth.uid());
end $fn$;

create or replace function app.is_member(p_tenant uuid) returns boolean
language plpgsql stable security definer set search_path = '' as $fn$
begin
  if p_tenant is null then return false; end if;
  return exists (select 1 from public.memberships m
                   join public.tenants t on t.id = m.tenant_id
                  where m.tenant_id = p_tenant
                    and m.user_id   = auth.uid()
                    and t.status    = 'active');
end $fn$;

create or replace function app.has_role(p_tenant uuid, p_roles app.member_role[])
returns boolean language plpgsql stable security definer set search_path = '' as $fn$
begin
  if p_tenant is null or p_roles is null then return false; end if;
  return exists (select 1 from public.memberships m
                   join public.tenants t on t.id = m.tenant_id
                  where m.tenant_id = p_tenant
                    and m.user_id   = auth.uid()
                    and t.status    = 'active'
                    and m.role      = any (p_roles));
end $fn$;

create or replace function app.is_platform_admin() returns boolean
language plpgsql stable security definer set search_path = '' as $fn$
begin
  return exists (select 1 from public.platform_admins p where p.user_id = auth.uid());
end $fn$;

create or replace function app.shares_active_tenant(p_user uuid) returns boolean
language plpgsql stable security definer set search_path = '' as $fn$
begin
  return exists (select 1
                   from public.memberships mine
                   join public.memberships theirs on theirs.tenant_id = mine.tenant_id
                   join public.tenants t on t.id = mine.tenant_id
                  where mine.user_id = auth.uid() and theirs.user_id = p_user
                    and t.status = 'active');
end $fn$;

create or replace function app.region_descendants(p_tenant uuid, p_region uuid)
returns setof uuid language plpgsql stable security definer set search_path = '' as $fn$
begin
  return query
    with recursive r as (
      select id, 1 as depth from public.regions
        where tenant_id = p_tenant and id = p_region
      union all
      select c.id, r.depth + 1 from public.regions c
        join r on c.parent_region_id = r.id
       where c.tenant_id = p_tenant and r.depth < 8)
    select id from r;
end $fn$;

create or replace function app.assigned_region_ids(p_tenant uuid)
returns setof uuid language plpgsql stable security definer set search_path = '' as $fn$
begin
  return query
    select distinct d.id
      from public.user_assignments a
      cross join lateral app.region_descendants(p_tenant, a.region_id) as d(id)
     where a.tenant_id = p_tenant and a.user_id = auth.uid()
       and a.revoked_at is null and a.region_id is not null;
end $fn$;

create or replace function app.in_assigned_scope(p_tenant uuid, p_location uuid)
returns boolean language plpgsql stable security definer set search_path = '' as $fn$
begin
  if p_tenant is null or p_location is null then return false; end if;
  return exists (select 1 from public.user_assignments a
                  where a.tenant_id = p_tenant and a.user_id = auth.uid()
                    and a.revoked_at is null and a.location_id = p_location);
end $fn$;
-- ---------------------------------------------------------------------------
-- Execute grants — `authenticated` only (T011)
-- ---------------------------------------------------------------------------
-- Migration 1 revokes PUBLIC's default execute on this schema, so without these
-- the RLS policies that call these helpers would fail for every caller. Granting
-- each one by name is deliberate: a helper that nobody may call is a helper that
-- should not exist, and a silent PUBLIC grant is how `anon` would reach them.
revoke all on all functions in schema app from public;

grant execute on function app.current_uid()                                        to authenticated;
grant execute on function app.has_membership(uuid)                                  to authenticated;
grant execute on function app.is_member(uuid)                                       to authenticated;
grant execute on function app.has_role(uuid, app.member_role[])                     to authenticated;
grant execute on function app.is_platform_admin()                                   to authenticated;
grant execute on function app.shares_active_tenant(uuid)                            to authenticated;
grant execute on function app.region_descendants(uuid, uuid)                        to authenticated;
grant execute on function app.assigned_region_ids(uuid)                             to authenticated;
grant execute on function app.in_assigned_scope(uuid, uuid)                         to authenticated;

-- `app.in_assigned_scope` deliberately resolves DIRECT store assignments only.
-- That is the frozen P0 body (contracts/sql-interface.md section 2): migration 12
-- carries `CHECK (location_id is null)` for P0, so the function correctly returns
-- false for every row that can exist yet, and spec `008` replaces the body under
-- the same signature once stores arrive. It is not dead code to be "repaired"
-- into reading region assignments — the two helpers answer different questions,
-- and a policy combines them explicitly at the point of use.
comment on function app.in_assigned_scope(uuid, uuid) is
  'Does a live assignment cover this store? Frozen signature, P0 body: direct '
  'store assignments only until spec 008 replaces the body (contracts/sql-interface.md).';
