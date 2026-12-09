-- supabase/scripts/bootstrap_platform_admin.sql — P0.10, FR-051
--
-- Grants platform status to an account that already exists. Run as a privileged
-- role with the user id supplied at runtime:
--
--   psql "$ADMIN_URL" -v user_id="00000000-0000-0000-0000-000000000000" \
--        -f supabase/scripts/bootstrap_platform_admin.sql
--
-- The id is a parameter, not a literal in the file, so no credential and no
-- personal identifier enters the change history — the same reason
-- `create_api_user.sql` takes its password at runtime.
--
-- This is the one bootstrap that cannot be done through the product:
-- `platform_admins` denies every write by policy, and `app.is_platform_admin()`
-- is what the `/platform/*` surface checks, so without a first row by this path
-- there would be nobody able to create the second.
--
-- Runbook entry: docs/phase-0-execution-checklist.md, P0.10. Record who ran it,
-- when, and for whom — the row itself carries `created_by`, which is null for a
-- bootstrap by definition, and that null is the marker of this path.

\set ON_ERROR_STOP on

-- psql does NOT substitute `:'user_id'` inside a dollar-quoted body: its lexer
-- recognises the dollar quotes and leaves the text alone, so the previous
-- version of this script failed with `syntax error at or near ":"` and had
-- never been run. The value is placed in a session setting out here, where
-- substitution does happen, and read back inside the block.
select set_config('bootstrap.user_id', :'user_id', false);

do $$
declare
  v_raw  text := current_setting('bootstrap.user_id', true);
  v_user uuid;
  v_memberships int;
begin
  if v_raw is null or btrim(v_raw) = '' then
    raise exception 'user_id is required: pass -v user_id=<uuid>';
  end if;
  v_user := btrim(v_raw)::uuid;

  if not exists (select 1 from auth.users u where u.id = v_user) then
    raise exception 'no auth.users row for %: the account must exist first', v_user;
  end if;

  -- Platform status and tenant membership are mutually exclusive (FR-024). The
  -- trigger would refuse this anyway; failing here says why, and names the
  -- memberships that have to be removed first.
  select count(*) into v_memberships from public.memberships m where m.user_id = v_user;
  if v_memberships > 0 then
    raise exception
      'user % holds % tenant membership(s); platform status is mutually exclusive with membership (FR-024)',
      v_user, v_memberships;
  end if;

  insert into public.platform_admins (user_id) values (v_user)
    on conflict (user_id) do nothing;

  perform audit.write_platform('platform_admin.bootstrapped', 'platform_admin', v_user,
                               jsonb_build_object('path', 'bootstrap_platform_admin.sql'));
end $$;

select 'platform admin bootstrapped' as status, user_id, created_at
  from public.platform_admins
 where user_id = current_setting('bootstrap.user_id')::uuid;
