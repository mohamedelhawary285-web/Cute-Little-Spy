-- Migration 10 — P0.3f Invitations table + accept_invitation function

create table public.invitations (
  id                  uuid primary key default gen_random_uuid(),
  tenant_id           uuid not null references public.tenants(id) on delete cascade,
  email               text not null check (email = lower(btrim(email))
                         and email ~ '^[^@\s]+@[^@\s]+\.[^@\s]+$'),
  role                app.member_role not null,
  token_hash          bytea not null,
  pending_assignments jsonb not null default '[]'::jsonb
                        check (jsonb_typeof(pending_assignments) = 'array'),
  invited_by          uuid null references auth.users(id) on delete set null,
  expires_at          timestamptz not null,
  accepted_at         timestamptz null,
  revoked_at          timestamptz null,
  superseded_by       uuid null,
  created_at          timestamptz not null default now(),
  updated_at          timestamptz not null default now(),
  constraint invitations_tenant_id_key  unique (tenant_id, id),
  constraint invitations_token_hash_key unique (token_hash),
  constraint invitations_superseded_fk  foreign key (tenant_id, superseded_by)
                                        references public.invitations (tenant_id, id),
  constraint invitations_window         check (expires_at > created_at
                                               and expires_at <= created_at + interval '7 days'),
  constraint invitations_hash_length    check (octet_length(token_hash) = 32)
);
create unique index invitations_one_live_per_email on public.invitations (tenant_id, email)
  where accepted_at is null and revoked_at is null and superseded_by is null;

create or replace trigger tg_invitations_tenant_id_immutable
  before update of tenant_id on public.invitations
  for each row execute function app.tg_tenant_id_immutable();
create or replace trigger tg_invitations_updated_at
  before update on public.invitations
  for each row execute function app.tg_set_updated_at();
create or replace trigger tg_invitations_columns_immutable
  before update of tenant_id, email, token_hash, role on public.invitations
  for each row execute function app.tg_columns_immutable('tenant_id','email','token_hash','role');

alter table public.invitations enable row level security;
create policy invitations_select on public.invitations for select to authenticated
  using (app.has_role(tenant_id, array['owner','admin']::app.member_role[]) or app.is_platform_admin());
create policy invitations_insert on public.invitations for insert to authenticated
  with check (app.has_role(tenant_id, array['owner','admin']::app.member_role[]) or app.is_platform_admin());
create policy invitations_update on public.invitations for update to authenticated
  using (app.has_role(tenant_id, array['owner','admin']::app.member_role[]) or app.is_platform_admin());
create policy invitations_delete on public.invitations for delete to authenticated using (false);

grant select (id, tenant_id, email, role, pending_assignments, invited_by, expires_at,
              accepted_at, revoked_at, superseded_by, created_at, updated_at)
  on public.invitations to authenticated;
grant insert (tenant_id, email, role, token_hash, pending_assignments, invited_by, expires_at)
  on public.invitations to authenticated;
grant update (pending_assignments, accepted_at, revoked_at, superseded_by, updated_at)
  on public.invitations to authenticated;

create or replace function app.accept_invitation(p_token_hash bytea)
returns uuid language plpgsql security definer set search_path = '' as $fn$
declare
  v_inv public.invitations%rowtype;
  v_uid uuid := auth.uid();
  v_email text;
begin
  if v_uid is null then
    raise exception 'authentication required' using errcode = '28000';
  end if;
  select * into v_inv from public.invitations
    where token_hash = p_token_hash for update;
  select lower(u.email) into v_email from auth.users u where u.id = v_uid;
  if v_inv.id is null or v_inv.accepted_at is not null or v_inv.revoked_at is not null
     or v_inv.superseded_by is not null or v_inv.expires_at <= now()
     or v_inv.email <> v_email then
    raise exception 'invitation is not usable' using errcode = 'P0002';
  end if;
  insert into public.memberships (tenant_id, user_id, role, created_by)
    values (v_inv.tenant_id, v_uid, v_inv.role, v_inv.invited_by);
  update public.invitations set accepted_at = now() where id = v_inv.id;
  perform audit.write(v_inv.tenant_id, 'invitation.accepted', 'invitation', v_inv.id,
                      jsonb_build_object('role', v_inv.role));
  return v_inv.tenant_id;
end $fn$;

grant execute on function app.accept_invitation(bytea) to authenticated;