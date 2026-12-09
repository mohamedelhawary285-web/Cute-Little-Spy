-- Migration 7 — P0.3f Memberships table + last-owner protection guard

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
  -- A cascade from `tenants` deletes every membership including the last owner,
  -- and the guard below would refuse it: deleting a tenant failed with P0001,
  -- however it was attempted. The rule protects a LIVING tenant from losing its
  -- last owner; once the tenant row is gone there is nothing left to protect,
  -- and the parent row is already absent from this transaction's snapshot when
  -- its ON DELETE CASCADE fires.
  if tg_op = 'DELETE'
     and not exists (select 1 from public.tenants t where t.id = old.tenant_id) then
    return old;
  end if;

  -- FR-030: only an owner may touch an owner.
  -- Asked directly of `memberships` rather than through `app.has_role`, which
  -- also requires the tenant to be active. Gating this on tenant status would
  -- make owner changes impossible on a suspended tenant — exactly when an
  -- operator may need to hand ownership over before reactivating it.
  -- `new.role` is readable on UPDATE only: in a row-level DELETE trigger NEW is
  -- not assigned, so the unconditional `coalesce(new.role, old.role)` raised
  -- 55000 ("record "new" is not assigned yet") for every delete of a NON-owner
  -- row — precisely the flow the delete grant and the `memberships_delete`
  -- policy exist for, and the cascade that fires when an auth.users account
  -- with live memberships is deleted. On DELETE the owner branch alone is what
  -- matters: removing an owner row needs the guard, removing anyone else does
  -- not.
  if (old.role = 'owner' or (tg_op <> 'DELETE' and new.role = 'owner'))
     and auth.uid() is not null
     and not exists (select 1 from public.memberships m
                      where m.tenant_id = old.tenant_id
                        and m.user_id   = auth.uid()
                        and m.role      = 'owner') then
    raise exception 'only an owner may change an owner' using errcode = '42501';
  end if;

  -- FR-028: the last owner can be neither removed nor downgraded, under
  -- concurrency too. The lock has to be taken before the count is trusted, but
  -- `select count(*) ... for update` is rejected outright by Postgres
  -- ("FOR UPDATE is not allowed with aggregate functions"), which made this
  -- guard raise 0A000 for every owner change instead of ever evaluating.
  -- Locking in a sub-select and aggregating outside it is legal and keeps the
  -- rows pinned for the rest of the transaction, so two concurrent demotions
  -- cannot both observe two owners.
  if old.role = 'owner' and (tg_op = 'DELETE' or new.role <> 'owner') then
    -- One lock per tenant, taken before any owner row is read. The row that
    -- fired this trigger is already locked by its own UPDATE/DELETE, so two
    -- concurrent demotions of different owners would each hold one owner row and
    -- then block on the other inside the `for update` below — a deadlock, not a
    -- clean serialization. Serializing on a single per-tenant key first makes the
    -- count reliable without depending on lock-acquisition order across rows.
    perform pg_catalog.pg_advisory_xact_lock(
      pg_catalog.hashtextextended('app.tenant_owners:' || old.tenant_id::text, 0));
    select count(*) into v_owners
      from (select 1 from public.memberships
             where tenant_id = old.tenant_id and role = 'owner'
             for update) locked_owners;
    if v_owners <= 1 then
      raise exception 'a tenant must keep at least one owner' using errcode = 'P0001';
    end if;
  end if;
  return case tg_op when 'DELETE' then old else new end;
end $fn$;

-- ---------------------------------------------------------------------------
-- app.tg_membership_no_platform_admin — FR-024, RD-04
-- ---------------------------------------------------------------------------
-- Platform status and tenant membership are mutually exclusive, and the rule is
-- enforced from both sides: this trigger, and its mirror on `platform_admins`
-- in migration 8. Either alone leaves the other insert order open.
create or replace function app.tg_membership_no_platform_admin() returns trigger
language plpgsql security definer set search_path = '' as $fn$
begin
  -- Both sides of the exclusivity take this lock on the same key before looking,
  -- because two existence checks alone do not make an invariant: a membership
  -- insert and a platform-admin insert for the same person in concurrent
  -- transactions each saw the other's row missing, both committed, and the
  -- invariant was broken with no error anywhere. Keyed on the user, so it
  -- serializes only the two writes that can conflict.
  perform pg_catalog.pg_advisory_xact_lock(
    pg_catalog.hashtextextended('app.user_role_exclusivity:' || new.user_id::text, 0));

  if exists (select 1 from public.platform_admins p where p.user_id = new.user_id) then
    raise exception 'a platform admin may not hold a tenant membership'
      using errcode = 'P0005';
  end if;
  return new;
end $fn$;

create trigger tg_membership_no_platform_admin
  before insert or update of user_id on public.memberships
  for each row execute function app.tg_membership_no_platform_admin();

-- ---------------------------------------------------------------------------
-- app.tg_withdraw_assignments_on_role_change — FR-036a, RD-04
-- ---------------------------------------------------------------------------
-- Leaving `field_supervisor` revokes every live assignment. Returning to the
-- role grants nothing back: `revoked_at` is never cleared, so a re-promoted
-- supervisor starts with an empty scope, and FR-035 makes an empty scope mean
-- "nothing" rather than "everything".
create or replace function app.tg_withdraw_assignments_on_role_change() returns trigger
language plpgsql security definer set search_path = '' as $fn$
begin
  if old.role = 'field_supervisor' and new.role <> 'field_supervisor' then
    update public.user_assignments
       set revoked_at = now()
     where tenant_id = old.tenant_id
       and user_id   = old.user_id
       and revoked_at is null;
  end if;
  return new;
end $fn$;

create trigger tg_withdraw_assignments_on_role_change
  after update of role on public.memberships
  for each row execute function app.tg_withdraw_assignments_on_role_change();

create trigger tg_membership_change_guard
  before update or delete on public.memberships
  for each row execute function app.tg_membership_change_guard();

create or replace trigger tg_memberships_tenant_id_immutable
  before update of tenant_id on public.memberships
  for each row execute function app.tg_tenant_id_immutable();
create or replace trigger tg_memberships_updated_at
  before update on public.memberships
  for each row execute function app.tg_set_updated_at();
-- `(tenant_id, user_id)` is both the one-role-per-tenant rule and the foreign-key
-- target for `user_assignments`. Moving either would silently retarget a
-- supervisor's whole scope, so both are immutable at the row level and not only
-- withheld from the column grant.
create or replace trigger tg_memberships_columns_immutable
  before update of tenant_id, user_id on public.memberships
  for each row execute function app.tg_columns_immutable('tenant_id','user_id');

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
-- No insert grant. D39 denies the insert policy outright, and a membership is
-- created only by `app.accept_invitation` (security definer). Granting insert
-- here would leave the deny resting on the policy alone.
grant update (role, updated_at)
  on public.memberships to authenticated;
grant delete on public.memberships to authenticated;

-- PUBLIC's built-in EXECUTE default cannot be revoked by default privileges
-- (see the note in migration 1), so it is revoked explicitly here. Trigger
-- functions need no grant at all: Postgres does not check EXECUTE on a function
-- invoked by a trigger, so withholding it costs nothing and closes a direct
-- call path.
revoke all on all functions in schema app from public;
