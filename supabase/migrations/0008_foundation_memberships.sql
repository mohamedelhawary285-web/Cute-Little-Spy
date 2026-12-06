-- Migration 8 — P0.3f Memberships table + last-owner protection guard

create table public.memberships (
  id         uuid primary key default gen_random_uuid(),
  tenant_id  uuid not null references public.tenants(id) on delete cascade,
  user_id    uuid not null references auth.users(id)    on delete cascade,
  role       app.member_role not null,
  created_by uuid null references auth.users(id) on delete set null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint memberships_tenant_id_key   unique (tenant_id, id),
  constraint memberships_tenant_user_key unique (tenant_id, user_id)
);
create index memberships_user_idx on public.memberships (user_id, tenant_id);

create or replace function app.tg_membership_change_guard() returns trigger
language plpgsql security definer set search_path = '' as $fn$
declare v_owners int;
begin
  if (old.role = 'owner' or coalesce(new.role, old.role) = 'owner')
     and auth.uid() is not null
     and not app.has_role(old.tenant_id, array['owner']::app.member_role[]) then
    raise exception 'only an owner may change an owner' using errcode = '42501';
  end if;
  if old.role = 'owner' and (tg_op = 'DELETE' or new.role <> 'owner') then
    select count(*) into v_owners from public.memberships
      where tenant_id = old.tenant_id and role = 'owner' for update;
    if v_owners <= 1 then
      raise exception 'a tenant must keep at least one owner' using errcode = 'P0001';
    end if;
  end if;
  return case tg_op when 'DELETE' then old else new end;
end $fn$;

create trigger tg_membership_change_guard
  before update or delete on public.memberships
  for each row execute function app.tg_membership_change_guard();

create or replace trigger tg_memberships_tenant_id_immutable
  before update of tenant_id on public.memberships
  for each row execute function app.tg_tenant_id_immutable();
create or replace trigger tg_memberships_updated_at
  before update on public.memberships
  for each row execute function app.tg_set_updated_at();

alter table public.memberships enable row level security;
create policy memberships_select on public.memberships for select to authenticated
  using (user_id = app.current_uid() or app.has_role(tenant_id,
       array['owner','admin','analyst']::app.member_role[]) or app.is_platform_admin());
create policy memberships_insert on public.memberships for insert to authenticated with check (false);
create policy memberships_update on public.memberships for update to authenticated
  using (app.has_role(tenant_id, array['owner','admin']::app.member_role[]));
create policy memberships_delete on public.memberships for delete to authenticated
  using (app.has_role(tenant_id, array['owner','admin']::app.member_role[]));

grant select (id, tenant_id, user_id, role, created_by, created_at, updated_at)
  on public.memberships to authenticated;
grant insert (tenant_id, user_id, role, created_by)
  on public.memberships to authenticated;
grant update (role, updated_at)
  on public.memberships to authenticated;
grant delete on public.memberships to authenticated;