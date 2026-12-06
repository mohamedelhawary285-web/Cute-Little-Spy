-- Migration 5 — P0.3e Audit tables: audit_log, platform_audit_log, audit.write

create table public.audit_log (
  id          bigint generated always as identity primary key,
  tenant_id   uuid        not null references public.tenants(id) on delete cascade,
  actor_id    uuid        null references auth.users(id) on delete restrict,
  actor_type  app.actor_type not null default 'user',
  action      text        not null check (action ~ '^[a-z][a-z_]*\\.[a-z][a-z_]*$'),
  entity_type text        not null,
  entity_id   uuid        null,
  metadata    jsonb       not null default '{}'::jsonb,
  ip          inet        null,
  created_at  timestamptz not null default now()
);
create index audit_log_tenant_created_idx on public.audit_log (tenant_id, created_at desc);
create index audit_log_tenant_entity_idx  on public.audit_log (tenant_id, entity_type, entity_id);

create table public.platform_audit_log (
  id          bigint generated always as identity primary key,
  actor_id    uuid null references auth.users(id) on delete restrict,
  actor_type  app.actor_type not null default 'user',
  action      text not null check (action ~ '^[a-z][a-z_]*\\.[a-z][a-z_]*$'),
  entity_type text not null,
  entity_id   uuid null,
  metadata    jsonb not null default '{}'::jsonb,
  ip          inet null,
  created_at  timestamptz not null default now()
);

grant select on public.audit_log to authenticated;
revoke insert, update, delete on public.audit_log from authenticated;
grant select on public.platform_audit_log to authenticated;
revoke insert, update, delete on public.platform_audit_log from authenticated;

create policy audit_log_select on public.audit_log for select to authenticated
  using (app.has_role(tenant_id, array['owner','admin']::app.member_role[]) or app.is_platform_admin());
create policy audit_log_insert on public.audit_log for insert to authenticated with check (false);
create policy audit_log_update on public.audit_log for update to authenticated using (false);
create policy audit_log_delete on public.audit_log for delete to authenticated using (false);

create or replace function audit.write(
  p_tenant uuid, p_action text, p_entity_type text, p_entity_id uuid default null,
  p_metadata jsonb default '{}'::jsonb, p_actor_type app.actor_type default 'user',
  p_actor_id uuid default null, p_ip inet default null) returns bigint
language plpgsql security definer set search_path = '' as $fn$
declare v_id bigint;
begin
  insert into public.audit_log (tenant_id, actor_id, actor_type, action,
                                entity_type, entity_id, metadata, ip)
  values (p_tenant, coalesce(p_actor_id, auth.uid()), p_actor_type, p_action,
          p_entity_type, p_entity_id, p_metadata, p_ip)
  returning id into v_id;
  return v_id;
end $fn$;

grant execute on function audit.write(uuid,text,text,uuid,jsonb,app.actor_type,uuid,inet)
  to authenticated;