-- 0070 — an erased caller is nobody for every helper (spec 001 FR-044, FR-045a).
-- Proven by `supabase/tests/146_erased_callers.sql` (13 of 22 failed before).
--
-- 1. THE HELPERS 0052 MISSED. 0052 made `app.current_uid()` null for an erased
--    person and called its four helpers the whole surface. Four more read
--    `auth.uid()` directly, so a token issued before the erasure still worked
--    there until it expired:
--      * `is_platform_admin` opens twelve policies. An erased operator read every
--        tenant, membership and audit entry, and could change invitations;
--      * `shares_active_tenant` showed an erased member the names of colleagues;
--      * `assigned_region_ids` and `in_assigned_scope` kept their regions.
--    The bodies are otherwise those of 0004, and the grants stay. The row in
--    `platform_admins` is kept, like the memberships: it is history.
--
-- 2. EXPIRED STAYS EXPIRED. `erase_person` revoked every invitation that was not
--    accepted, revoked or replaced. Since 0069 one can also be expired, and it
--    then read "revoked", which nobody had done. The rest is 0052's body.

-- 1. -------------------------------------------------------------------------
create or replace function app.is_platform_admin() returns boolean
language plpgsql stable security definer set search_path = '' as $fn$
begin
  return exists (select 1 from public.platform_admins p where p.user_id = app.current_uid());
end $fn$;

create or replace function app.shares_active_tenant(p_user uuid) returns boolean
language plpgsql stable security definer set search_path = '' as $fn$
begin
  return exists (select 1
                   from public.memberships mine
                   join public.memberships theirs on theirs.tenant_id = mine.tenant_id
                   join public.tenants t on t.id = mine.tenant_id
                  where mine.user_id = app.current_uid() and theirs.user_id = p_user
                    and t.status = 'active');
end $fn$;

create or replace function app.assigned_region_ids(p_tenant uuid) returns setof uuid
language plpgsql stable security definer set search_path = '' as $fn$
begin
  return query
    select distinct d.id
      from public.user_assignments a
      cross join lateral app.region_descendants(p_tenant, a.region_id) as d(id)
     where a.tenant_id = p_tenant and a.user_id = app.current_uid()
       and a.revoked_at is null and a.region_id is not null;
end $fn$;

create or replace function app.in_assigned_scope(p_tenant uuid, p_location uuid) returns boolean
language plpgsql stable security definer set search_path = '' as $fn$
begin
  if p_tenant is null or p_location is null then return false; end if;
  return exists (select 1 from public.user_assignments a
                  where a.tenant_id = p_tenant and a.user_id = app.current_uid()
                    and a.revoked_at is null and a.location_id = p_location);
end $fn$;

-- 2. -------------------------------------------------------------------------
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

  -- FR-044: the address leaves the invitations too. One still open is closed in
  -- the same statement, so the one-live-per-email index never sees two: revoked,
  -- or stamped as expired when its time had already passed.
  update public.invitations i
     set email      = v_placeholder,
         revoked_at = case when i.accepted_at is null and i.revoked_at is null
                                and i.superseded_by is null and i.expired_at is null
                                and i.expires_at > pg_catalog.now()
                           then pg_catalog.now() else i.revoked_at end,
         expired_at = case when i.accepted_at is null and i.revoked_at is null
                                and i.superseded_by is null and i.expired_at is null
                                and i.expires_at <= pg_catalog.now()
                           then pg_catalog.now() else i.expired_at end
   where pg_catalog.lower(i.email) = any (v_addresses);

  delete from auth.sessions where user_id = p_user;

  perform audit.write_platform('person.erased', 'profile', p_user,
                               pg_catalog.jsonb_build_object('erased_at', pg_catalog.now()));
end $fn$;
