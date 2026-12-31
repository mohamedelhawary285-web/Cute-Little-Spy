-- 0069 — the invitation workflow of spec 002 (T041, R7, R9; data-model.md
-- "Invitation", contracts/sql-interface.md).
-- Proven by `supabase/tests/570_invitation_workflow.sql`.
--
-- What `public.invitations` could not do until now:
--   * remember the language of its email and whether that email went out;
--   * stop blocking an address once it has expired: an index cannot compare
--     with the current time, so `invitations_one_live_per_email` counted
--     expired rows for ever (R7);
--   * refuse a current member, or planned regions that are not the tenant's;
--   * limit the emails a tenant sends in an hour (FR-022).
--
-- Deliberately not here: accepting (0071), the nightly job that stamps and
-- erases old rows (0072) and the member directory (0073).

-- ---------------------------------------------------------------------------
-- 1. Columns. Every default is constant for the statement, so no row is
--    rewritten. Rows that exist read `failed`: no email was ever sent for them.
-- ---------------------------------------------------------------------------
alter table public.invitations
  add column locale          text        not null default 'en',
  add column email_status    text        not null default 'failed',
  add column email_status_at timestamptz not null default now(),
  add column expired_at      timestamptz null,
  add column skipped_regions smallint    not null default 0,
  add column email_erased_at timestamptz null;
alter table public.invitations
  alter column email_status set default 'sending';

alter table public.invitations
  add constraint invitations_locale_check
    check (locale in ('en', 'ar')),
  add constraint invitations_email_status_check
    check (email_status in ('sending', 'sent', 'failed')),
  add constraint invitations_expired_after_expiry
    check (expired_at >= expires_at),
  add constraint invitations_skipped_regions_check
    check (skipped_regions between 0 and 100
           and (skipped_regions = 0 or accepted_at is not null)),
  add constraint invitations_accepted_keeps_email
    check (email_erased_at is null or accepted_at is null),
  add constraint invitations_email_length
    check (length(email) <= 320),
  -- CASE, because jsonb_array_length faults on anything but an array. That case
  -- belongs to `invitations_pending_assignments_check` (0010).
  add constraint invitations_pending_assignments_limit
    check (case when jsonb_typeof(pending_assignments) = 'array'
                then jsonb_array_length(pending_assignments) <= 100
                else true end);

-- ---------------------------------------------------------------------------
-- 2. Indexes.
-- ---------------------------------------------------------------------------
-- The API maps this name to `invitation_exists`, so it stays.
drop index public.invitations_one_live_per_email;
create unique index invitations_one_live_per_email on public.invitations (tenant_id, email)
  where accepted_at is null and revoked_at is null and superseded_by is null
    and expired_at is null;

-- Serves the count in app.invitation_send_wait and GET /invitations, which
-- lists a tenant's rows newest first.
create index invitations_tenant_created_idx
  on public.invitations (tenant_id, created_at desc, id desc);

-- ---------------------------------------------------------------------------
-- 3. Grants and immutable columns.
-- ---------------------------------------------------------------------------
grant select (locale, email_status, email_status_at, expired_at, skipped_regions, email_erased_at)
  on public.invitations to authenticated;
grant insert (locale) on public.invitations to authenticated;
grant update (email_status, email_status_at) on public.invitations to authenticated;
-- The regions are checked when the row is inserted, and only then. An update
-- could plan another tenant's region, and no screen needs one: a different
-- plan is a new invitation.
revoke update (pending_assignments) on public.invitations from authenticated;

create or replace trigger tg_invitations_columns_immutable
  before update of tenant_id, email, token_hash, role, locale on public.invitations
  for each row execute function app.tg_columns_immutable('tenant_id','email','token_hash','role','locale');

-- ---------------------------------------------------------------------------
-- 4. app.tg_invitations_before_insert
-- ---------------------------------------------------------------------------
-- Definer: it reads auth.users and writes `expired_at`, which no client may.
--
-- Two writers at the same moment:
--   * Two inserts for one address. Both may find the same expired row; the
--     second waits for the first one's row lock, then finds it stamped and
--     skips it. Neither can see the other's new row, so this trigger does not
--     try to: `invitations_one_live_per_email` makes the second insert wait and
--     end in 23505.
--   * A membership committed just after the P0026 check. The invitation is then
--     saved for somebody who is already a member. It gives nothing away and
--     nothing twice: `accept_invitation` refuses it (P0002) through the unique
--     key `memberships_tenant_user_key`, and it expires like any other.
--   * A region deleted just after the P0027 check. The plan is not a foreign
--     key; acceptance has to look each region up again.
create or replace function app.tg_invitations_before_insert() returns trigger
language plpgsql security definer set search_path = '' as $fn$
declare
  v_now     timestamptz := pg_catalog.clock_timestamp();
  v_email   text := pg_catalog.lower(pg_catalog.btrim(new.email));
  v_regions uuid[];
begin
  -- A BEFORE trigger runs before the policy's WITH CHECK. Without this refusal,
  -- P0026 would tell any signed-in caller who belongs to another tenant, and
  -- P0027 which regions it has. `invitations_insert` still decides which role
  -- the caller may invite. The operator needs a live identity as well:
  -- until 0070, `is_platform_admin` answers true for one who has been erased.
  if not app.is_trusted_execution()
     and not app.has_role(new.tenant_id, array['owner','admin']::app.member_role[])
     and not (app.current_uid() is not null and app.is_platform_admin()) then
    raise exception 'only an owner or an admin may invite' using errcode = '42501';
  end if;

  -- R7: an expired invitation stops blocking its address. The clock, not now():
  -- `accept_invitation` judges expiry by the clock too.
  update public.invitations i
     set expired_at = v_now
   where i.tenant_id = new.tenant_id
     and i.email = v_email
     and i.accepted_at is null
     and i.revoked_at is null
     and i.superseded_by is null
     and i.expired_at is null
     and i.expires_at <= v_now;

  if exists (select 1 from public.memberships m
               join auth.users u on u.id = m.user_id
              where m.tenant_id = new.tenant_id
                and pg_catalog.lower(u.email) = v_email) then
    raise exception 'this address already belongs to a member' using errcode = 'P0026';
  end if;

  -- One refusal for every bad plan, so another tenant's region and one that
  -- does not exist look the same. More than 100 good entries pass here and end
  -- in `invitations_pending_assignments_limit`. Null is left to NOT NULL.
  if new.pending_assignments is not null
     and new.pending_assignments <> '[]'::jsonb then
    if new.role is distinct from 'field_supervisor'
       or pg_catalog.jsonb_typeof(new.pending_assignments) <> 'array' then
      raise exception 'planned regions are not valid' using errcode = 'P0027';
    end if;

    -- An entry holds what acceptance will copy into `user_assignments`, and
    -- nothing else. CASE, because taking keys off a scalar faults and OR does
    -- not promise an order. pg_input_is_valid tests the id without a cast.
    if exists (
      select 1 from pg_catalog.jsonb_array_elements(new.pending_assignments) e
       where case when pg_catalog.jsonb_typeof(e) <> 'object' then true
                  else e - array['scope_type','region_id','location_id','can_submit'] <> '{}'::jsonb
                    or e ->> 'scope_type' is distinct from 'region'
                    or not coalesce(pg_catalog.pg_input_is_valid(e ->> 'region_id', 'uuid'), false)
                    or coalesce(pg_catalog.jsonb_typeof(e -> 'location_id'), 'null') <> 'null'
                    or coalesce(pg_catalog.jsonb_typeof(e -> 'can_submit'), 'boolean') <> 'boolean'
             end) then
      raise exception 'planned regions are not valid' using errcode = 'P0027';
    end if;

    select pg_catalog.array_agg((e ->> 'region_id')::uuid) into v_regions
      from pg_catalog.jsonb_array_elements(new.pending_assignments) e;

    -- Each region matches once, so a repeated, foreign or unknown one leaves
    -- fewer rows than entries.
    if (select pg_catalog.count(*) from public.regions r
         where r.tenant_id = new.tenant_id and r.id = any (v_regions))
       <> pg_catalog.cardinality(v_regions) then
      raise exception 'planned regions are not valid' using errcode = 'P0027';
    end if;
  end if;

  return new;
end $fn$;

-- Triggers of one kind fire in name order: this one runs before
-- `tg_invitations_stamp_inviter`.
create or replace trigger tg_invitations_before_insert
  before insert on public.invitations
  for each row execute function app.tg_invitations_before_insert();

-- ---------------------------------------------------------------------------
-- 5. app.invitation_send_wait — FR-022, R9
-- ---------------------------------------------------------------------------
-- Every email is one row, resends included, so the rows are the counter. The
-- lock lasts until the caller's transaction ends: ask, then insert, in ONE
-- transaction. Two requests that each saw 49 would otherwise both send.
create or replace function app.invitation_send_wait(p_tenant uuid, p_limit integer default 50)
returns integer
language plpgsql volatile security definer set search_path = '' as $fn$
declare
  v_now     timestamptz;
  v_blocker timestamptz;
begin
  -- No exemption for a trusted role: only a tenant's own Owner or Admin asks.
  -- Refused before the lock, so an outsider cannot hold up another tenant.
  if not app.has_role(p_tenant, array['owner','admin']::app.member_role[]) then
    raise exception 'only an owner or an admin may ask' using errcode = '42501';
  end if;
  if p_limit is null or p_limit < 1 then
    raise exception 'the limit must be at least 1' using errcode = '22023';
  end if;

  perform pg_catalog.pg_advisory_xact_lock(
    pg_catalog.hashtextextended('app.invitation_send:' || p_tenant::text, 0));

  -- Read after the lock: the clock has moved on if we waited, and this
  -- statement sees what the previous holder committed.
  v_now := pg_catalog.clock_timestamp();

  -- The p_limit-th newest row of the last hour. While it is there the limit is
  -- reached; once it is an hour old, p_limit - 1 are left.
  select i.created_at into v_blocker
    from public.invitations i
   where i.tenant_id = p_tenant
     and i.created_at > v_now - interval '60 minutes'
   order by i.created_at desc
  offset p_limit - 1
   limit 1;

  if v_blocker is null then
    return 0;
  end if;
  return greatest(1, pg_catalog.ceil(pg_catalog.date_part(
           'epoch', v_blocker + interval '60 minutes' - v_now))::integer);
end $fn$;

comment on function app.invitation_send_wait(uuid, integer) is
  'Seconds until this tenant may send another invitation email, 0 when it may now. '
  'Holds a per-tenant lock until the transaction ends, so insert in the same one.';

-- PUBLIC's built-in EXECUTE default cannot be revoked by default privileges.
revoke all on function app.tg_invitations_before_insert() from public, anon;
revoke all on function app.invitation_send_wait(uuid, integer) from public, anon;
grant execute on function app.invitation_send_wait(uuid, integer) to authenticated;
