-- Migration 7 — P0.3f Profiles table + auth.users trigger

create table public.profiles (
  user_id        uuid primary key references auth.users(id) on delete cascade,
  full_name      text not null check (length(btrim(full_name)) between 1 and 200),
  locale         text not null default 'en' check (locale in ('en','ar')),
  last_tenant_id uuid null references public.tenants(id) on delete set null,
  created_at     timestamptz not null default now(),
  updated_at     timestamptz not null default now()
);

create or replace function app.tg_create_profile() returns trigger
language plpgsql security definer set search_path = '' as $fn$
begin
  insert into public.profiles (user_id, full_name, locale)
  values (new.id,
          coalesce(nullif(btrim(new.raw_user_meta_data ->> 'full_name'), ''),
                   split_part(new.email, '@', 1)),
          coalesce(nullif(new.raw_user_meta_data ->> 'locale', ''), 'en'))
  on conflict (user_id) do nothing;
  return new;
end $fn$;

create trigger create_profile after insert on auth.users
  for each row execute function app.tg_create_profile();

alter table public.profiles enable row level security;
create policy profiles_select on public.profiles for select to authenticated
  using (user_id = app.current_uid() or app.shares_active_tenant(user_id) or app.is_platform_admin());
create policy profiles_insert on public.profiles for insert to authenticated with check (false);
create policy profiles_update on public.profiles for update to authenticated
  using (user_id = app.current_uid());
create policy profiles_delete on public.profiles for delete to authenticated using (false);

grant select (user_id, full_name, locale, last_tenant_id, created_at, updated_at)
  on public.profiles to authenticated;
grant update (full_name, locale, last_tenant_id, updated_at)
  on public.profiles to authenticated;