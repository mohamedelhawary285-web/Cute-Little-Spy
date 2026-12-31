-- 0072 — the nightly erasure of old addresses (spec 002 T060; R7, R14, D76;
-- FR-047, SC-012; data-model.md `Invitation.expired_at`, `Invitation.email_erased_at`).
-- Proven by `supabase/tests/572_invitation_housekeeping.sql`.

-- ---------------------------------------------------------------------------
-- 1. Which accounts nobody joined with (R14)
-- ---------------------------------------------------------------------------
-- Accepting takes the `created_by` mark away (0071). The audit entry is asked as
-- well, for whoever joined some other way. "No live invitation" is read widely:
-- none that still holds the address, because each keeps it for its own 90 days.
-- Volatile, so that every call sees what was committed until then.
create function app.is_unused_invited_account(p_user uuid)
returns boolean language sql volatile security definer set search_path = '' as $fn$
  select exists (
    select 1 from auth.users u
      join public.profiles p on p.user_id = u.id and p.erased_at is null
     where u.id = p_user
       and u.raw_app_meta_data ->> 'created_by' = 'invitation'
       and not exists (select 1 from public.memberships m where m.user_id = u.id)
       and not exists (select 1 from public.platform_admins a where a.user_id = u.id)
       and not exists (select 1 from public.audit_log l
                        where l.actor_id = u.id and l.action = 'invitation.accepted')
       and not exists (select 1 from public.invitations i where i.email = lower(u.email)))
$fn$;
revoke all on function app.is_unused_invited_account(uuid)
  from public, anon, authenticated, service_role;

-- ---------------------------------------------------------------------------
-- 2. The function
-- ---------------------------------------------------------------------------
-- Returns how many addresses it erased, invitations and accounts together.
-- `p_now` is a parameter for the tests; the job never passes it.
create function app.erase_stale_invitations(p_now timestamptz default now())
returns integer language plpgsql security definer set search_path = '' as $fn$
declare
  v_oldest      timestamptz := p_now - interval '90 days';
  v_invitations integer;
  v_accounts    integer := 0;
  v_user        uuid;
begin
  -- R7: an expired invitation stops blocking its address. The trigger of 0069
  -- does this for an address that is invited again; this is for the rest.
  update public.invitations
     set expired_at = p_now
   where accepted_at is null and revoked_at is null and superseded_by is null
     and expired_at is null and expires_at <= p_now;

  -- An invitation ended when it was revoked or when its time passed, whichever
  -- came first: sending an expired one again also stamps `revoked_at`, and must
  -- not start its ninety days anew.
  update public.invitations
     set email           = 'erased+' || id || '@erased.invalid',
         email_erased_at = p_now
   where accepted_at is null
     and email_erased_at is null
     and least(revoked_at, expires_at) <= v_oldest;
  get diagnostics v_invitations = row_count;

  -- The sign-in accounts of people who never joined. An account is looked at
  -- every night and not only when its invitation is erased, so one that was
  -- skipped for a while is not forgotten.
  for v_user in
    select u.id from auth.users u
     where u.raw_app_meta_data ->> 'created_by' = 'invitation'
       and app.is_unused_invited_account(u.id)
     order by u.id
  loop
    -- The lock holds back a membership (its foreign key reads this row), and the
    -- second look finds one that came in between. Only these accounts are locked:
    -- a lock on a person at work would hold up everything they do.
    perform 1 from auth.users where id = v_user for update;
    continue when not app.is_unused_invited_account(v_user);

    -- Whatever refers to the account with `on delete restrict` is its history.
    -- Asking the constraints covers the tables that later migrations add.
    begin
      delete from auth.users where id = v_user;
    -- Postgres 18 has a code of its own for `on delete restrict`.
    exception when foreign_key_violation or restrict_violation then
      perform app.erase_person(v_user);
      -- An unused password link still names the address.
      delete from auth.one_time_tokens where user_id = v_user;
    end;
    v_accounts := v_accounts + 1;
  end loop;

  if v_invitations + v_accounts > 0 then
    perform audit.write_platform('invitation.addresses_erased', 'invitation', null,
              jsonb_build_object('invitations', v_invitations, 'accounts', v_accounts),
              'system');
  end if;
  return v_invitations + v_accounts;
end $fn$;

revoke all on function app.erase_stale_invitations(timestamptz) from public, anon, authenticated;
grant execute on function app.erase_stale_invitations(timestamptz) to service_role;

-- ---------------------------------------------------------------------------
-- 3. The job. Only where pg_cron is installed, as in 0014.
-- ---------------------------------------------------------------------------
do $$
begin
  if exists (select 1 from pg_extension where extname = 'pg_cron') then
    perform cron.unschedule('invitation-housekeeping')
      where exists (select 1 from cron.job where jobname = 'invitation-housekeeping');
    perform cron.schedule('invitation-housekeeping', '23 2 * * *',
                          'select app.erase_stale_invitations()');
  else
    raise notice 'pg_cron not installed: invitation-housekeeping not scheduled';
  end if;
end $$;
