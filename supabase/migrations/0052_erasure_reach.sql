-- 0052 — erasure reaches the invitations and ends access on the next request
-- (spec 001 FR-044, FR-045a). The two gaps PR #3's review found in 0050,
-- proven by `supabase/tests/145_erasure_reach.sql` (failed 12 of 16 before).
--
-- 1. THE ADDRESS IN INVITATIONS. 0050 replaced the address in `auth.users`
--    and `auth.identities`, but `public.invitations.email` kept it. That column
--    is readable by a tenant's Owners and Admins, and each accepted
--    invitation's `invitation.accepted` audit row carries the erased actor and
--    the invitation id, so a join read the real address straight back --
--    exactly what FR-044 forbids, and what 0050's own header set out to stop
--    ("the detail erased ... would survive one table over"). `erase_person`
--    now captures every address the account held (`auth.users.email` and each
--    identity's `email`) BEFORE replacing them, and rewrites every invitation
--    holding one of them to the account's placeholder. An invitation still
--    pending is also revoked: it can never be accepted by anyone now. Accepted,
--    revoked and superseded invitations keep their timestamps -- the history
--    is retained, only the address goes.
--
--    `tg_invitations_columns_immutable` refuses an email change only for a
--    client session (`auth.uid()` set); `erase_person` is service_role only,
--    so its update is not a client rewrite and needs no exemption. The one-
--    live-per-email index cannot be violated: at most one live invitation per
--    (tenant, address) existed, and the pending ones are revoked here.
--
-- 2. THE TOKEN WINDOW. Banning the account and deleting `auth.sessions`
--    stop sign-in and refresh, but an access token issued before the erasure
--    is verified locally (by the API and by PostgREST) until it expires -- an
--    hour here -- and the memberships are deliberately KEPT, because they are
--    part of the history the audit trail refers to. Without this change that
--    token kept every role it had. FR-045a says the account is disabled, and
--    `active_tenant`'s own rule is that a revocation "has to take effect on the
--    next call, not when a TTL expires".
--
--    So an erased caller is NOBODY: `app.current_uid()` returns null for them,
--    and `app.has_membership`, `app.is_member` and `app.has_role` -- the
--    helpers every RLS policy and the API's tenant pipeline go through --
--    resolve the caller through it. No policy reads `auth.uid()` directly
--    (checked when this was written), so these four functions are the whole
--    surface. The extra cost is one primary-key probe of `profiles` per call.
--
-- Deleting the memberships instead was rejected: it would erase the record of
-- who held which role when, and the last-owner guard (FR-028) would refuse
-- to erase a tenant's last Owner -- making a legal erasure depend on a
-- tenant's staffing.

-- 2. -------------------------------------------------------------------------
create or replace function app.current_uid() returns uuid
language plpgsql stable security definer set search_path = '' as $fn$
declare v_uid uuid := auth.uid();
begin
  if v_uid is not null
     and exists (select 1 from public.profiles p
                  where p.user_id = v_uid and p.erased_at is not null) then
    return null;   -- FR-045a: an erased account is disabled, token or no token
  end if;
  return v_uid;
end $fn$;

create or replace function app.has_membership(p_tenant uuid) returns boolean
language plpgsql stable security definer set search_path = '' as $fn$
begin
  if p_tenant is null then return false; end if;
  return exists (select 1 from public.memberships m
                  where m.tenant_id = p_tenant and m.user_id = app.current_uid());
end $fn$;

create or replace function app.is_member(p_tenant uuid) returns boolean
language plpgsql stable security definer set search_path = '' as $fn$
begin
  if p_tenant is null then return false; end if;
  return exists (select 1 from public.memberships m
                   join public.tenants t on t.id = m.tenant_id
                  where m.tenant_id = p_tenant
                    and m.user_id   = app.current_uid()
                    and t.status    = 'active');
end $fn$;

create or replace function app.has_role(p_tenant uuid, p_roles app.member_role[]) returns boolean
language plpgsql stable security definer set search_path = '' as $fn$
begin
  if p_tenant is null or p_roles is null then return false; end if;
  return exists (select 1 from public.memberships m
                   join public.tenants t on t.id = m.tenant_id
                  where m.tenant_id = p_tenant
                    and m.user_id   = app.current_uid()
                    and t.status    = 'active'
                    and m.role      = any (p_roles));
end $fn$;

-- 1. -------------------------------------------------------------------------
-- Same signature as 0006/0050, so `create or replace` keeps the ACL
-- (service_role only), which `110_profiles.sql` asserts.
create or replace function app.erase_person(p_user uuid) returns void
language plpgsql security definer set search_path = '' as $fn$
declare
  v_existing    timestamptz;
  v_placeholder text := 'erased+' || p_user::text || '@erased.invalid';
  v_addresses   text[];
begin
  if p_user is null then
    raise exception 'erase_person requires a user id' using errcode = '22004';
  end if;

  -- FOR UPDATE, so a second concurrent call blocks here and then reads the
  -- committed `erased_at` rather than its own stale snapshot (0006).
  select erased_at into v_existing from public.profiles
    where user_id = p_user for update;
  if not found then
    raise exception 'no profile for %', p_user using errcode = 'P0003';
  end if;
  if v_existing is not null then
    return;   -- idempotent: erasure is one-way and never re-stamped
  end if;

  -- Every address the account held, captured before any is replaced.
  select coalesce(pg_catalog.array_agg(distinct pg_catalog.lower(a)), '{}')
    into v_addresses
    from (select u.email::text as a from auth.users u where u.id = p_user
          union
          select i.identity_data ->> 'email' from auth.identities i
           where i.user_id = p_user) s
   where a is not null and a <> '';

  update public.profiles
     set full_name      = 'Erased person',
         last_tenant_id = null,
         erased_at      = pg_catalog.now()
   where user_id = p_user;

  -- FR-045a: retained, disabled, and unable to receive mail. Finite ban: see
  -- 0050's header (GoTrue cannot scan an infinite timestamp).
  update auth.users
     set email                      = v_placeholder,
         banned_until               = pg_catalog.now() + interval '1000 years',
         raw_user_meta_data         = coalesce(raw_user_meta_data, '{}'::jsonb)
                                        - 'full_name' - 'name' - 'email',
         email_change               = '',
         email_change_token_new     = '',
         email_change_token_current = '',
         recovery_token             = '',
         confirmation_token         = '',
         updated_at                 = pg_catalog.now()
   where id = p_user;

  update auth.identities
     set identity_data = pg_catalog.jsonb_set(identity_data, '{email}',
                                              pg_catalog.to_jsonb(v_placeholder))
                         - 'full_name' - 'name'
   where user_id = p_user and identity_data ? 'email';

  -- FR-044: the address leaves the invitations too. A pending one is revoked
  -- in the same statement, so the one-live-per-email index never sees two.
  update public.invitations i
     set email      = v_placeholder,
         revoked_at = case
                        when i.accepted_at is null and i.revoked_at is null
                             and i.superseded_by is null
                        then pg_catalog.now()
                        else i.revoked_at
                      end
   where pg_catalog.lower(i.email) = any (v_addresses);

  delete from auth.sessions where user_id = p_user;

  perform audit.write_platform('person.erased', 'profile', p_user,
                               pg_catalog.jsonb_build_object('erased_at', pg_catalog.now()));
end $fn$;
