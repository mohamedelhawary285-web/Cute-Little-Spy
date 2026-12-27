-- 0071 — joining with an invitation (spec 002 T052; R5, R6; FR-024 to FR-029,
-- FR-048; data-model.md `Person.full_name`, `Invitation.skipped_regions`).
-- Proven by `supabase/tests/571_accept_invitation.sql` and `100_invitations.sql`.
--
--   * `app.accept_invitation` also saves the name of a person who has none and
--     assigns the planned regions. Every guard of 0010 stays.
--   * `app.invitation_next_step` tells the API what a visitor without a session
--     does next.
--   * `app.record_invited_account` records the one service-role write (D21).

-- ---------------------------------------------------------------------------
-- 1. Accepting
-- ---------------------------------------------------------------------------
-- Dropped, not replaced: a function beside the new one would still accept
-- without asking for a name.
drop function app.accept_invitation(bytea);

create function app.accept_invitation(p_token_hash bytea, p_full_name text default null)
returns uuid language plpgsql security definer set search_path = '' as $fn$
declare
  v_inv      public.invitations%rowtype;
  -- An erased person is nobody, although their token still says who they were.
  v_uid      uuid := app.current_uid();
  v_email    text;
  v_active   boolean;
  v_nameless boolean;
  v_name     text;
  v_sub      text;
  v_claims   text;
  v_assigned integer;
begin
  if v_uid is null then
    raise exception 'authentication required' using errcode = '28000';
  end if;

  -- The row lock makes acceptance idempotent under concurrency: a second caller
  -- waits here, then reads `accepted_at` already set and is refused below.
  select * into v_inv from public.invitations
    where token_hash = p_token_hash for update;
  -- "No name of their own": 0006 makes a name from the address, so the column is
  -- never null. The account brought none, and the profile still holds that one.
  -- Locked by a statement before it, so that this one sees what somebody who
  -- joins two teams at once has saved with the other: the first name stays.
  perform 1 from public.profiles where user_id = v_uid for no key update;
  select lower(u.email),
         btrim(coalesce(u.raw_user_meta_data ->> 'full_name', '')) = ''
           and p.full_name = coalesce(nullif(btrim(split_part(u.email, '@', 1)), ''), 'New user')
    into v_email, v_nameless
    from auth.users u join public.profiles p on p.user_id = u.id
   where u.id = v_uid;
  select t.status = 'active' into v_active
    from public.tenants t where t.id = v_inv.tenant_id;

  -- ONE refusal for every cause, so that this function tells nobody which
  -- addresses were invited where. `is distinct from`, because an account may
  -- have no address. The clock, not now(): the invitation may expire while this
  -- transaction waits for the lock. A member is refused here, before the name is
  -- asked for; the insert below catches one who joins at this moment.
  if v_inv.id is null
     or v_inv.accepted_at is not null
     or v_inv.revoked_at is not null
     or v_inv.superseded_by is not null
     or v_inv.expires_at <= clock_timestamp()
     or v_inv.email is distinct from v_email
     or coalesce(v_active, false) = false
     or exists (select 1 from public.memberships m
                 where m.tenant_id = v_inv.tenant_id and m.user_id = v_uid) then
    raise exception 'invitation is not usable' using errcode = 'P0002';
  end if;

  -- Only now: asked any earlier, it would say that the link works.
  v_name := btrim(coalesce(p_full_name, ''));
  if v_nameless and v_name = '' then
    raise exception 'a name is required' using errcode = 'P0025';
  end if;

  -- A platform operator is refused by a trigger with P0005, on purpose: it
  -- describes the caller's own account. FR-030 is not checked again here; it was
  -- settled when the invitation was made (0010).
  begin
    insert into public.memberships (tenant_id, user_id, role, created_by)
      values (v_inv.tenant_id, v_uid, v_inv.role, v_inv.invited_by);
  exception when unique_violation then
    raise exception 'invitation is not usable' using errcode = 'P0002';
  end;

  if v_nameless then
    update public.profiles set full_name = v_name where user_id = v_uid;
  end if;
  -- The account is this person's own from now on. `created_by` marks one that
  -- 0072 may erase when nobody joined with it; the audit entry below cannot say
  -- so for ever, because it goes with its tenant. The name is kept here as well,
  -- or somebody really called what their address says would be asked again.
  update auth.users
     set raw_app_meta_data  = coalesce(raw_app_meta_data, '{}'::jsonb) - 'created_by',
         raw_user_meta_data = coalesce(raw_user_meta_data, '{}'::jsonb)
           || case when v_nameless then jsonb_build_object('full_name', v_name)
                   else '{}'::jsonb end
   where id = v_uid
     and (v_nameless or raw_app_meta_data ->> 'created_by' = 'invitation');

  -- `tg_assignment_role_guard` lets only an administrator assign regions, and it
  -- takes a session without a person for the system. That is what this insert is:
  -- an administrator planned these regions. The identity is set aside for this
  -- one statement and is back before the audit entry; an error undoes both.
  -- FOR KEY SHARE: a region that is being deleted is skipped, not half assigned.
  v_sub    := coalesce(current_setting('request.jwt.claim.sub', true), '');
  v_claims := coalesce(current_setting('request.jwt.claims', true), '');
  perform set_config('request.jwt.claim.sub', '', true);
  perform set_config('request.jwt.claims', '', true);
  insert into public.user_assignments (tenant_id, user_id, scope_type, region_id,
                                       can_submit, assigned_by)
  select v_inv.tenant_id, v_uid, 'region', r.id,
         coalesce((e ->> 'can_submit')::boolean, true), v_inv.invited_by
    from jsonb_array_elements(v_inv.pending_assignments) e
    join public.regions r on r.id = (e ->> 'region_id')::uuid
                         and r.tenant_id = v_inv.tenant_id
     for key share of r;
  get diagnostics v_assigned = row_count;
  perform set_config('request.jwt.claim.sub', v_sub, true);
  perform set_config('request.jwt.claims', v_claims, true);

  update public.invitations
     set accepted_at     = now(),
         skipped_regions = jsonb_array_length(v_inv.pending_assignments) - v_assigned
   where id = v_inv.id;
  perform audit.write(v_inv.tenant_id, 'invitation.accepted', 'invitation', v_inv.id,
                      jsonb_build_object('role', v_inv.role));
  return v_inv.tenant_id;
end $fn$;

-- ---------------------------------------------------------------------------
-- 2. What a visitor without a session does next
-- ---------------------------------------------------------------------------
-- Only the holder of the secret learns anything, and never an address they do
-- not need: the API sends a password email to it, or nothing at all.
create function app.invitation_next_step(p_token_hash bytea)
returns table (step text, email text)
language plpgsql stable security definer set search_path = '' as $fn$
declare
  v_email   text;
  v_account uuid;
  v_used    boolean;
begin
  select i.email into v_email
    from public.invitations i
    join public.tenants t on t.id = i.tenant_id and t.status = 'active'
   where i.token_hash = p_token_hash
     and i.accepted_at is null and i.revoked_at is null and i.superseded_by is null
     and i.expires_at > clock_timestamp();
  if v_email is null then
    return query select 'invalid'::text, null::text;
    return;
  end if;

  select u.id, u.last_sign_in_at is not null into v_account, v_used
    from auth.users u where lower(u.email) = v_email
   order by u.last_sign_in_at desc nulls last limit 1;

  if v_account is null then
    return query select 'create_account'::text, v_email;
  elsif v_used then
    return query select 'sign_in'::text, null::text;
  else
    return query select 'set_password'::text, v_email;
  end if;
end $fn$;

-- ---------------------------------------------------------------------------
-- 3. The record of the service-role write
-- ---------------------------------------------------------------------------
-- `audit.write` refuses a caller who is not a member, and this one is signed
-- out. So the two entries are fixed here: the caller chooses neither the action
-- nor the actor, and can record nothing without a working secret.
create function app.record_invited_account(p_token_hash bytea, p_user_id uuid default null)
returns void language plpgsql security definer set search_path = '' as $fn$
declare
  v_id     uuid;
  v_tenant uuid;
  v_email  text;
begin
  select i.id, i.tenant_id, i.email into v_id, v_tenant, v_email
    from public.invitations i
    join public.tenants t on t.id = i.tenant_id and t.status = 'active'
   where i.token_hash = p_token_hash
     and i.accepted_at is null and i.revoked_at is null and i.superseded_by is null
     and i.expires_at > clock_timestamp();
  if v_id is null
     or (p_user_id is not null
         and not exists (select 1 from auth.users u
                          where u.id = p_user_id and lower(u.email) = v_email)) then
    raise exception 'invitation is not usable' using errcode = 'P0002';
  end if;

  insert into public.audit_log (tenant_id, actor_id, actor_type, action, entity_type, entity_id)
    values (v_tenant, null, 'service',
            case when p_user_id is null then 'invitation.account_requested'
                 else 'invitation.account_created' end,
            'invitation', v_id);
end $fn$;

-- ---------------------------------------------------------------------------
-- 4. Who may call them
-- ---------------------------------------------------------------------------
revoke all on function app.accept_invitation(bytea, text),
                       app.invitation_next_step(bytea),
                       app.record_invited_account(bytea, uuid)
  from public, anon;
grant execute on function app.accept_invitation(bytea, text),
                          app.invitation_next_step(bytea),
                          app.record_invited_account(bytea, uuid)
  to authenticated;
