-- Migration 9 — P0.3e Audit tables: audit_log, platform_audit_log, audit.write
--
-- Two tables, because an operator action has no tenant to file it under (D37,
-- FR-041). Both are append-only three ways, per FR-040: no mutating grant, a
-- deny policy for each write, and `app.tg_append_only()` on update and delete.
-- Any one of those alone is a single point of failure — the grant can be widened
-- by a later migration, and a policy is inert on a table whose RLS was never
-- enabled, which is precisely how this file first shipped.

create table public.audit_log (
  id          bigint generated always as identity primary key,
  tenant_id   uuid        not null references public.tenants(id) on delete cascade,
  -- ON DELETE RESTRICT, not SET NULL (D50 / RD-03): an audit row must keep
  -- naming a distinct individual even after erasure, so the account is retained
  -- and disabled rather than deleted. FR-043 to FR-045.
  actor_id    uuid        null references auth.users(id) on delete restrict,
  actor_type  app.actor_type not null default 'user',
  -- `\.` is one backslash: with standard_conforming_strings on (the default),
  -- '\\.' would be a literal backslash followed by any character, which rejects
  -- every real action name and made this constraint refuse all audit writes.
  action      text        not null check (action ~ '^[a-z][a-z_]*\.[a-z][a-z_]*$'),
  entity_type text        not null,
  entity_id   uuid        null,
  metadata    jsonb       not null default '{}'::jsonb,
  ip          inet        null,
  created_at  timestamptz not null default now(),
  constraint audit_log_tenant_id_key unique (tenant_id, id)
);
create index audit_log_tenant_created_idx on public.audit_log (tenant_id, created_at desc);
create index audit_log_tenant_entity_idx  on public.audit_log (tenant_id, entity_type, entity_id);

create table public.platform_audit_log (
  id          bigint generated always as identity primary key,
  actor_id    uuid null references auth.users(id) on delete restrict,
  actor_type  app.actor_type not null default 'user',
  action      text not null check (action ~ '^[a-z][a-z_]*\.[a-z][a-z_]*$'),
  entity_type text not null,
  entity_id   uuid null,
  metadata    jsonb not null default '{}'::jsonb,
  ip          inet null,
  created_at  timestamptz not null default now()
);
create index platform_audit_log_created_idx on public.platform_audit_log (created_at desc);
create index platform_audit_log_entity_idx  on public.platform_audit_log (entity_type, entity_id);

-- ---------------------------------------------------------------------------
-- Append-only, layer 1: grants
-- ---------------------------------------------------------------------------
grant select on public.audit_log          to authenticated;
grant select on public.platform_audit_log to authenticated;
-- `service_role` is named too: Supabase records a default ACL granting it every
-- privilege on new tables in `public`, so revoking only `authenticated` would
-- leave the worker and the platform path able to rewrite history directly. They
-- do not need it — both go through `audit.write` / `audit.write_platform`, which
-- are security definer and unaffected by this revoke.
-- TRUNCATE is named explicitly because it is a privilege of its own that
-- `insert, update, delete` does not cover, and Supabase's recorded default ACL
-- grants ALL on new tables in `public`. TRUNCATE also fires no row trigger, so
-- it would walk straight past layer 3 and empty the audit trail in one
-- statement — the single worst thing that can happen to an append-only table.
revoke insert, update, delete, truncate on public.audit_log          from authenticated, service_role, anon;
revoke insert, update, delete, truncate on public.platform_audit_log from authenticated, service_role, anon;

-- ---------------------------------------------------------------------------
-- Append-only, layer 2: RLS and the four policies per table
-- ---------------------------------------------------------------------------
alter table public.audit_log          enable row level security;
alter table public.platform_audit_log enable row level security;

create policy audit_log_select on public.audit_log for select to authenticated
  using (app.has_role(tenant_id, array['owner','admin']::app.member_role[])
         or app.is_platform_admin());
create policy audit_log_insert on public.audit_log for insert to authenticated with check (false);
create policy audit_log_update on public.audit_log for update to authenticated using (false);
create policy audit_log_delete on public.audit_log for delete to authenticated using (false);

-- An operator action has no tenant, so there is no membership that could confer
-- a right to read it: platform admins only.
create policy platform_audit_log_select on public.platform_audit_log for select to authenticated
  using (app.is_platform_admin());
create policy platform_audit_log_insert on public.platform_audit_log for insert to authenticated with check (false);
create policy platform_audit_log_update on public.platform_audit_log for update to authenticated using (false);
create policy platform_audit_log_delete on public.platform_audit_log for delete to authenticated using (false);

-- ---------------------------------------------------------------------------
-- Append-only, layer 3: triggers
-- ---------------------------------------------------------------------------
-- Update and delete only. A BEFORE INSERT trigger here would also refuse
-- `audit.write`, which is the one legitimate way a row arrives.
-- audit_log cannot reuse the generic `app.tg_append_only()` unmodified: its
-- tenant_id cascades on tenant deletion, and an RI cascade fires row DELETE
-- triggers exactly like a plain delete. Unmodified, the cascade raised 42501
-- from inside the foreign key, so any tenant with a single audit row was
-- permanently undeletable (FR-050) — the rows cannot be removed first, because
-- the table is append-only for every caller. SECURITY DEFINER so the tenants
-- lookup sees the row the way the table owner does, not the way a possibly
-- RLS-constrained invoker does: the exemption must fire only when the tenant
-- row is REALLY gone, not merely invisible to the caller.
create or replace function app.tg_audit_log_append_only() returns trigger
language plpgsql security definer set search_path = '' as $fn$
begin
  -- Same precedent as the cascade exemption in app.tg_membership_change_guard:
  -- the parent row is already absent from this transaction's snapshot when its
  -- ON DELETE CASCADE fires, and audit history scoped to a destroyed tenant
  -- has nothing left to protect.
  --
  -- Both halves are required. The missing-tenant test alone would also permit
  -- a direct `delete from public.audit_log where tenant_id = X` issued later in
  -- the same transaction as the tenant delete. pg_trigger_depth() > 1 says this
  -- DELETE was issued BY another trigger — here the foreign key's own RI
  -- cascade — and not by a statement of the caller's, whose own trigger
  -- depth is 1. Only the table owner can reach a direct delete today (the grant is
  -- revoked from anon, authenticated and service_role), so this closes the hole
  -- before a later migration widening that grant can inherit it.
  if tg_op = 'DELETE'
     and pg_catalog.pg_trigger_depth() > 1
     and not exists (select 1 from public.tenants t where t.id = old.tenant_id) then
    return old;
  end if;
  raise exception '%.% is append-only', tg_table_schema, tg_table_name using errcode = '42501';
end $fn$;

create trigger tg_audit_log_append_only
  before update or delete on public.audit_log
  for each row execute function app.tg_audit_log_append_only();
create trigger tg_platform_audit_log_append_only
  before update or delete on public.platform_audit_log
  for each row execute function app.tg_append_only();

-- House rule 4. Redundant while the append-only trigger stands, and kept so the
-- catalogue guard in 020_rls_coverage.sql finds the same shape on every
-- tenant-owned table rather than carrying an exception for this one.
create or replace trigger tg_audit_log_tenant_id_immutable
  before update of tenant_id on public.audit_log
  for each row execute function app.tg_tenant_id_immutable();

-- ---------------------------------------------------------------------------
-- audit.write — the tenant-scoped write path (FR-039, FR-042)
-- ---------------------------------------------------------------------------
-- Called in the same transaction as the change it records, so a committed change
-- always has its audit row and a rolled-back one leaves none behind.
create or replace function audit.write(
  p_tenant uuid, p_action text, p_entity_type text, p_entity_id uuid default null,
  p_metadata jsonb default '{}'::jsonb, p_actor_type app.actor_type default 'user',
  p_actor_id uuid default null, p_ip inet default null) returns bigint
language plpgsql security definer set search_path = '' as $fn$
declare v_id bigint; v_actor uuid;
begin
  if p_tenant is null then
    raise exception 'audit.write requires a tenant' using errcode = '22004';
  end if;

  -- This function is SECURITY DEFINER and granted to `authenticated` (the
  -- contract fixes both), and it takes the tenant and the actor as arguments.
  -- Unguarded, that let ANY authenticated caller insert a row into ANY tenant's
  -- audit trail attributed to ANY person — verified against the built schema.
  -- An audit trail that an outsider can write to is worse than none, because it
  -- is trusted: it is append-only precisely so that what it says can be relied
  -- on, and the forged row cannot afterwards be deleted.
  --
  -- So when there is an end user, the arguments stop being theirs to choose:
  -- the tenant must be one they belong to, and the actor is who they are. A
  -- context with no end user — the service role, a background job — keeps the
  -- explicit actor, which is the only way to record an action taken on behalf
  -- of someone who is not the caller.
  if auth.uid() is not null then
    if not app.has_membership(p_tenant) then
      raise exception 'audit.write: no membership in tenant %', p_tenant
        using errcode = '42501';
    end if;
    v_actor := auth.uid();
    -- The writer type is not an end user's to choose either: 'service' and
    -- 'system' name machine writers, and a member planting a 'system' row
    -- would forge machine-attributed provenance in a trail that is trusted
    -- precisely because it is append-only. Same rationale as the tenant and
    -- actor guard above.
    p_actor_type := 'user';
  else
    v_actor := coalesce(p_actor_id, auth.uid());
  end if;

  insert into public.audit_log (tenant_id, actor_id, actor_type, action,
                                entity_type, entity_id, metadata, ip)
  values (p_tenant, v_actor, p_actor_type, p_action,
          p_entity_type, p_entity_id, p_metadata, p_ip)
  returning id into v_id;
  return v_id;
end $fn$;

-- ---------------------------------------------------------------------------
-- audit.write_platform — the untenanted write path (D37, FR-041)
-- ---------------------------------------------------------------------------
create or replace function audit.write_platform(
  p_action text, p_entity_type text, p_entity_id uuid default null,
  p_metadata jsonb default '{}'::jsonb, p_actor_type app.actor_type default 'user',
  p_actor_id uuid default null, p_ip inet default null) returns bigint
language plpgsql security definer set search_path = '' as $fn$
declare v_id bigint;
begin
  insert into public.platform_audit_log (actor_id, actor_type, action,
                                         entity_type, entity_id, metadata, ip)
  values (coalesce(p_actor_id, auth.uid()), p_actor_type, p_action,
          p_entity_type, p_entity_id, p_metadata, p_ip)
  returning id into v_id;
  return v_id;
end $fn$;

-- Migration 1 revokes PUBLIC's default execute in this schema, so each caller is
-- named. `audit.write` is reachable by `authenticated` because tenant-scoped
-- write paths call it inline; `audit.write_platform` is not, because every
-- action it records is an operator action made with the service role.
grant execute on function audit.write(uuid,text,text,uuid,jsonb,app.actor_type,uuid,inet)
  to authenticated, service_role;
-- `audit.write_platform` records operator actions, so the service role is its
-- only caller and had to be named: it held no execute grant at all.
grant execute on function audit.write_platform(text,text,uuid,jsonb,app.actor_type,uuid,inet)
  to service_role;

-- As in migration 1's note: PUBLIC's default EXECUTE is revoked explicitly,
-- after which each caller is named.
revoke all on all functions in schema audit from public;
