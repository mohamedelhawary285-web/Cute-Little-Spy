-- Migration 9 — P0.3f Platform admins table

create table public.platform_admins (
  user_id    uuid primary key references auth.users(id) on delete cascade,
  created_by uuid null references auth.users(id) on delete set null,
  created_at timestamptz not null default now()
);

alter table public.platform_admins enable row level security;
create policy platform_admins_select on public.platform_admins for select to authenticated
  using (app.is_platform_admin());
create policy platform_admins_insert on public.platform_admins for insert to authenticated with check (false);
create policy platform_admins_update on public.platform_admins for update to authenticated using (false);
create policy platform_admins_delete on public.platform_admins for delete to authenticated using (false);

grant select (user_id, created_by, created_at) on public.platform_admins to authenticated;