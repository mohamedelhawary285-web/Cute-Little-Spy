-- Migration 8 — P0.3f Platform admins table

create table public.platform_admins (
  user_id    uuid primary key references auth.users(id) on delete cascade,
  created_by uuid null references auth.users(id) on delete set null,
  created_at timestamptz not null default now()
);

-- ---------------------------------------------------------------------------
-- app.tg_platform_admin_no_membership — FR-024, FR-027, RD-04
-- ---------------------------------------------------------------------------
-- The mirror of `app.tg_membership_no_platform_admin` in migration 7. Both are
-- needed: without this one, granting platform status to somebody who already
-- holds a membership would succeed and leave the invariant broken in the
-- direction the other trigger cannot see.
create or replace function app.tg_platform_admin_no_membership() returns trigger
language plpgsql security definer set search_path = '' as $fn$
begin
  -- The same key as `app.tg_membership_no_platform_admin`, so the two inserts
  -- serialize against each other rather than both passing a stale check.
  perform pg_catalog.pg_advisory_xact_lock(
    pg_catalog.hashtextextended('app.user_role_exclusivity:' || new.user_id::text, 0));

  if exists (select 1 from public.memberships m where m.user_id = new.user_id) then
    raise exception 'a tenant member may not be a platform admin'
      using errcode = 'P0005';
  end if;
  return new;
end $fn$;

create trigger tg_platform_admin_no_membership
  before insert or update of user_id on public.platform_admins
  for each row execute function app.tg_platform_admin_no_membership();

alter table public.platform_admins enable row level security;
create policy platform_admins_select on public.platform_admins for select to authenticated
  using (app.is_platform_admin());
create policy platform_admins_insert on public.platform_admins for insert to authenticated with check (false);
create policy platform_admins_update on public.platform_admins for update to authenticated using (false);
create policy platform_admins_delete on public.platform_admins for delete to authenticated using (false);

grant select (user_id, created_by, created_at) on public.platform_admins to authenticated;

-- PUBLIC's built-in EXECUTE default cannot be revoked by default privileges
-- (see the note in migration 1), so it is revoked explicitly here. Trigger
-- functions need no grant at all: Postgres does not check EXECUTE on a function
-- invoked by a trigger, so withholding it costs nothing and closes a direct
-- call path.
revoke all on all functions in schema app from public;
