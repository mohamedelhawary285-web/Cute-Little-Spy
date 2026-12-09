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

-- FR-030 provenance, stamped rather than trusted. `invited_by` is nullable, has
-- no default, sits in the client INSERT grant and is ON DELETE SET NULL, so the
-- column cannot carry authority: a checker that reads it later either trusts a
-- value the client chose, or refuses a legitimate invitation whose inviter was
-- demoted, handed ownership over, or had their account deleted in the meantime.
-- So the inserting principal is recorded here, and the owner-mint question is
-- decided once, at insert, against that principal — the same subject the
-- `invitations_insert` policy authorises. Acceptance then needs no re-check.
create or replace function app.tg_invitations_stamp_inviter() returns trigger
language plpgsql security definer set search_path = '' as $fn$
begin
  -- A null auth.uid() means the table owner or a security-definer caller, for
  -- which RLS does not apply either; such a writer sets its own provenance and
  -- is not second-guessed here.
  if auth.uid() is null then
    return new;
  end if;
  new.invited_by := auth.uid();
  if new.role = 'owner'
     and not app.has_role(new.tenant_id, array['owner']::app.member_role[])
     and not app.is_platform_admin() then
    raise exception 'only an owner may invite an owner' using errcode = '42501';
  end if;
  return new;
end $fn$;

create or replace trigger tg_invitations_stamp_inviter
  before insert on public.invitations
  for each row execute function app.tg_invitations_stamp_inviter();

alter table public.invitations enable row level security;
create policy invitations_select on public.invitations for select to authenticated
  using (app.has_role(tenant_id, array['owner','admin']::app.member_role[]) or app.is_platform_admin());
-- FR-030: an admin may administer every role except Owner — so an admin may
-- invite every role except Owner. The memberships guard cannot see an
-- invitation become a membership (accept_invitation inserts it inside a
-- SECURITY DEFINER function, and the guard fires on update and delete only),
-- so the invitation row itself is where the owner mint is gated. The platform
-- admin branch stays: the operator invites a tenant's FIRST owner, when no
-- membership could vouch for anyone.
create policy invitations_insert on public.invitations for insert to authenticated
  with check (
    (role = 'owner'
     and (app.has_role(tenant_id, array['owner']::app.member_role[]) or app.is_platform_admin()))
    or (role <> 'owner'
        and app.has_role(tenant_id, array['owner','admin']::app.member_role[])));
create policy invitations_update on public.invitations for update to authenticated
  using (app.has_role(tenant_id, array['owner','admin']::app.member_role[]) or app.is_platform_admin());
create policy invitations_delete on public.invitations for delete to authenticated using (false);

-- Supabase's recorded default ACL grants anon/authenticated/service_role ALL on
-- every new table in public. That table-wide grant hands every client role
-- SELECT and UPDATE on `token_hash` — a readable hash is a usable hash, and
-- `accept_invitation` takes exactly that value — defeating the column-scoped
-- grants below. A column grant cannot shrink a table-wide one, so the default is
-- revoked first and only the intended columns are granted back (as migration 9
-- does for the audit tables).
revoke all on public.invitations from anon, authenticated, service_role;
grant select (id, tenant_id, email, role, pending_assignments, invited_by, expires_at,
              accepted_at, revoked_at, superseded_by, created_at, updated_at)
  on public.invitations to authenticated;
grant insert (tenant_id, email, role, token_hash, pending_assignments, invited_by, expires_at)
  on public.invitations to authenticated;
-- `accepted_at` is deliberately absent from the UPDATE grant: acceptance is
-- stamped only by `app.accept_invitation` (security definer, so it needs no
-- grant of its own), and letting a client write it would allow an invitation to
-- be marked accepted out of band. `revoked_at` stays, for cancellation.
grant update (pending_assignments, revoked_at, superseded_by, updated_at)
  on public.invitations to authenticated;

create or replace function app.accept_invitation(p_token_hash bytea)
returns uuid language plpgsql security definer set search_path = '' as $fn$
declare
  v_inv    public.invitations%rowtype;
  v_uid    uuid := auth.uid();
  v_email  text;
  v_active boolean;
begin
  if v_uid is null then
    raise exception 'authentication required' using errcode = '28000';
  end if;

  -- The row lock makes acceptance idempotent under concurrency: a second caller
  -- blocks here, then re-reads the row with `accepted_at` already set and falls
  -- into the single refusal below (FR-014, data-model section 6).
  select * into v_inv from public.invitations
    where token_hash = p_token_hash for update;
  select lower(u.email) into v_email from auth.users u where u.id = v_uid;

  select t.status = 'active' into v_active
    from public.tenants t where t.id = v_inv.tenant_id;

  -- ONE identical refusal for every cause — unusable token, wrong address,
  -- expired, revoked, superseded, already accepted, or a suspended tenant.
  -- Distinguishable errors here would turn this function into an oracle for
  -- which addresses have been invited to which tenant.
  --
  -- `is distinct from`, not `<>`: an account can hold a null email (a phone or
  -- OIDC identity), and `v_inv.email <> null` is null, not true. That left the
  -- whole OR chain null, the IF untaken, and the invitation accepted by an
  -- account whose address was never checked.
  if v_inv.id is null
     or v_inv.accepted_at is not null
     or v_inv.revoked_at is not null
     or v_inv.superseded_by is not null
     -- clock_timestamp(), not now(): now() is fixed at transaction start, so an
     -- invitation that expires while this transaction waits on the row lock above
     -- would still read as valid. The wall clock after the lock is the honest check.
     or v_inv.expires_at <= clock_timestamp()
     or v_inv.email is distinct from v_email
     or coalesce(v_active, false) = false then
    raise exception 'invitation is not usable' using errcode = 'P0002';
  end if;

  -- Already a member of this tenant: the unique `(tenant_id, user_id)` key
  -- raises 23505, which would be a second, distinguishable outcome and would
  -- disclose that the address already belongs to the tenant. Fold it into the
  -- same refusal. The platform-admin conflict below is left to raise P0005 on
  -- purpose: it describes the caller's own account, which the caller knows.
  --
  -- The FR-030 owner-mint rule is NOT re-checked here. It is settled at insert
  -- time, by `invitations_insert` and `tg_invitations_stamp_inviter`, against
  -- the principal that actually created the row. Re-deriving it here from
  -- `v_inv.invited_by` would make a live invitation permanently unacceptable
  -- whenever that inviter is later demoted, hands ownership over, or has their
  -- account deleted (which nulls the column) — refusing the invited user
  -- with no way to repair the row, since `role` and `token_hash` are immutable.
  --
  begin
    insert into public.memberships (tenant_id, user_id, role, created_by)
      values (v_inv.tenant_id, v_uid, v_inv.role, v_inv.invited_by);
  exception when unique_violation then
    raise exception 'invitation is not usable' using errcode = 'P0002';
  end;

  update public.invitations set accepted_at = now() where id = v_inv.id;
  perform audit.write(v_inv.tenant_id, 'invitation.accepted', 'invitation', v_inv.id,
                      jsonb_build_object('role', v_inv.role));
  return v_inv.tenant_id;
end $fn$;

grant execute on function app.accept_invitation(bytea) to authenticated;

-- PUBLIC's built-in EXECUTE default cannot be revoked by default privileges
-- (see the note in migration 1), so it is revoked explicitly here. Trigger
-- functions need no grant at all: Postgres does not check EXECUTE on a function
-- invoked by a trigger, so withholding it costs nothing and closes a direct
-- call path.
revoke all on all functions in schema app from public;
