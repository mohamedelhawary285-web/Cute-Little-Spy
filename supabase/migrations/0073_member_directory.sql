-- 0073 — the member directory reads (spec 002 T070; R13; contracts/
-- sql-interface.md lines 12-13). Proven by `supabase/tests/573_member_directory.sql`.
--
-- Two reads a client session cannot do under its own grants:
--   * member addresses live in `auth.users`, which no client may read, while
--     the member list (FR-032) must show them to Owner, Admin and Analyst;
--   * audit actor names must be read at reading time (FR-044) for people who
--     may no longer be members, which the profiles policy (shares an active
--     tenant, or self) does not reach.
--
-- Both are security definer and check the caller inside, through
-- `app.has_role`, so a null identity (signed out, or an erased caller, for
-- whom `app.current_uid()` is null since 0052) and a suspended tenant answer
-- exactly like a wrong role. Deliberately not here: changing memberships,
-- and anything about assignments -- a person who rejoins gets only the new
-- invitation's planned regions (0071), and leaving the supervisor role ends
-- theirs (0007); neither function reads or writes `user_assignments`.

-- ---------------------------------------------------------------------------
-- 1. app.member_emails — FR-032, R13
-- ---------------------------------------------------------------------------
-- Anyone outside Owner/Admin/Analyst gets no rows, not an error: the
-- memberships SELECT policy already answers the same way, and an error would
-- tell a refused role apart from a tenant with nobody in it.
create function app.member_emails(p_tenant uuid)
returns table (user_id uuid, email text)
language plpgsql stable security definer set search_path = '' as $fn$
begin
  if not app.has_role(p_tenant, array['owner','admin','analyst']::app.member_role[]) then
    return;
  end if;

  return query
    select m.user_id, u.email::text
      from public.memberships m
      join auth.users u on u.id = m.user_id
     where m.tenant_id = p_tenant;
end $fn$;

comment on function app.member_emails(uuid) is
  'Addresses of a tenant''s current members, for its Owner, Admin or Analyst. '
  'No rows for anyone else, a suspended tenant, or a null caller.';

-- ---------------------------------------------------------------------------
-- 2. app.audit_actor_names — FR-044, R13
-- ---------------------------------------------------------------------------
-- Owner or Admin only, refused with 42501 like `app.invitation_send_wait`
-- (0069): the audit log itself is theirs alone to read (FR-043). Only ids
-- that acted in THIS tenant's log answer, one row per person however often
-- they acted or however often they are asked for; membership is not asked,
-- so former members keep their name. Erasure follows the one convention
-- everywhere (0006, 0052, 0070): `profiles.erased_at` set means the person
-- is erased -- their name (by then the placeholder) is never returned, and
-- `erased` marks the row so two erased people stay distinguishable.
create function app.audit_actor_names(p_tenant uuid, p_ids uuid[])
returns table (user_id uuid, full_name text, erased boolean)
language plpgsql stable security definer set search_path = '' as $fn$
begin
  if not app.has_role(p_tenant, array['owner','admin']::app.member_role[]) then
    raise exception 'only an owner or an admin may read actor names' using errcode = '42501';
  end if;

  return query
    select a.actor_id,
           case when pr.erased_at is not null then null else pr.full_name end,
           pr.erased_at is not null
      from public.audit_log a
      left join public.profiles pr on pr.user_id = a.actor_id
     where a.tenant_id = p_tenant
       and a.actor_id = any (p_ids)
     group by a.actor_id, pr.full_name, pr.erased_at
     order by a.actor_id;
end $fn$;

comment on function app.audit_actor_names(uuid, uuid[]) is
  'Current names of the given ids that acted in a tenant''s audit log, for its '
  'Owner or Admin. Erased people return a null name with erased = true.';

-- ---------------------------------------------------------------------------
-- 3. Who may call them
-- ---------------------------------------------------------------------------
-- PUBLIC's built-in EXECUTE default cannot be revoked by default privileges.
revoke all on function app.member_emails(uuid),
                        app.audit_actor_names(uuid, uuid[])
  from public, anon;
grant execute on function app.member_emails(uuid),
                           app.audit_actor_names(uuid, uuid[])
  to authenticated;
