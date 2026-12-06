-- Migration 6 — P0.3f Profiles table + auth.users trigger + erasure

create table public.profiles (
  user_id        uuid primary key references auth.users(id) on delete cascade,
  full_name      text not null check (length(btrim(full_name)) between 1 and 200),
  locale         text not null default 'en' check (locale in ('en','ar')),
  theme          text not null default 'dark' check (theme in ('dark','light')),
  last_tenant_id uuid null references public.tenants(id) on delete set null,
  erased_at      timestamptz null,
  created_at     timestamptz not null default now(),
  updated_at     timestamptz not null default now()
);

create or replace function app.tg_create_profile() returns trigger
language plpgsql security definer set search_path = '' as $fn$
begin
  -- `full_name` is NOT NULL with a length check, and this trigger runs inside the
  -- `auth.users` insert: a null here aborts the sign-up itself. An account can
  -- legitimately arrive with no email (a phone or OIDC identity), where
  -- `split_part(null,'@',1)` is null, so the chain ends in a literal that always
  -- satisfies the check. The person renames themselves later; a blocked
  -- registration is not recoverable.
  insert into public.profiles (user_id, full_name, locale)
  values (new.id,
          coalesce(
            -- Each candidate must satisfy full_name's 1–200 length check or it is
            -- skipped: an over-length metadata name would abort the very sign-up
            -- this trigger exists to keep alive, so it falls through instead.
            (case when length(btrim(coalesce(new.raw_user_meta_data ->> 'full_name', '')))
                       between 1 and 200
                  then btrim(new.raw_user_meta_data ->> 'full_name') end),
            (case when length(btrim(split_part(coalesce(new.email, ''), '@', 1)))
                       between 1 and 200
                  then btrim(split_part(coalesce(new.email, ''), '@', 1)) end),
            'New user'),
          -- `locale` is CHECKed against ('en','ar'), and the raw claim is not.
          -- An identity provider sends a BCP 47 tag — `en-US`, `ar-SA` — which
          -- failed the check and aborted the sign-up itself, the same
          -- unrecoverable failure the `full_name` chain above exists to avoid.
          -- The language subtag is taken and anything unsupported falls back to
          -- 'en'; the person changes it later from their profile.
          case lower(split_part(btrim(coalesce(new.raw_user_meta_data ->> 'locale', '')), '-', 1))
            when 'ar' then 'ar' else 'en'
          end)
  on conflict (user_id) do nothing;
  return new;
end $fn$;

create trigger create_profile after insert on auth.users
  for each row execute function app.tg_create_profile();

alter table public.profiles enable row level security;
create policy profiles_select on public.profiles for select to authenticated
  using (user_id = app.current_uid() or app.shares_active_tenant(user_id) or app.is_platform_admin());
create policy profiles_insert on public.profiles for insert to authenticated with check (false);
-- `erased_at is null`: once a profile is erased its name is pseudonymised and
-- must stay so (FR-045). Without this clause an erased person holding a still
-- valid session could UPDATE their own row and write their real name back,
-- undoing the erasure through the ordinary self-service path.
create policy profiles_update on public.profiles for update to authenticated
  using (user_id = app.current_uid() and erased_at is null);
create policy profiles_delete on public.profiles for delete to authenticated using (false);

-- Supabase's recorded default ACL grants `authenticated` every privilege on new
-- public tables, which would include UPDATE on `erased_at` — the one column the
-- grant below withholds so erasure cannot be undone. A column grant cannot shrink
-- a table-wide one, so the default is revoked first and only the intended columns
-- are granted back (as migration 9 does for the audit tables).
revoke all on public.profiles from anon, authenticated;
grant select (user_id, full_name, locale, theme, last_tenant_id, erased_at,
              created_at, updated_at)
  on public.profiles to authenticated;
-- `erased_at` is absent: erasure is a platform action through `app.erase_person`.
grant update (full_name, locale, theme, last_tenant_id, updated_at)
  on public.profiles to authenticated;

comment on column public.profiles.last_tenant_id is
  'UI default for the tenant switcher. NEVER an authorization input: active_tenant() '
  'resolves the acting tenant from the X-Tenant-Id header and the memberships table '
  'on every request, and must never read this column (FR-007).';
comment on column public.profiles.erased_at is
  'Set once by app.erase_person and never cleared (RD-03). The row is retained so '
  'that audit entries naming this person stay attributable and two erased people '
  'remain distinguishable (FR-044, FR-045).';

-- ---------------------------------------------------------------------------
-- app.erase_person — FR-043 to FR-045
-- ---------------------------------------------------------------------------
-- Replaces the identifying name, drops the UI default, stamps `erased_at`, and
-- records the act in `platform_audit_log`. It touches NO audit row: FR-040 keeps
-- no exception, which is what lets the audit trail stay append-only and still
-- show that a distinct individual acted. Replacing the address in `auth.users`
-- and banning the account is the platform path's half, not this function's.
create or replace function app.erase_person(p_user uuid) returns void
language plpgsql security definer set search_path = '' as $fn$
declare v_existing timestamptz;
begin
  if p_user is null then
    raise exception 'erase_person requires a user id' using errcode = '22004';
  end if;

  -- FOR UPDATE, so a second concurrent call blocks here and then reads the
  -- committed `erased_at` rather than its own stale snapshot. Without the lock
  -- two callers both saw null, both stamped the row, and both wrote a
  -- `person.erased` audit entry for one erasure.
  select erased_at into v_existing from public.profiles
    where user_id = p_user for update;
  if not found then
    raise exception 'no profile for %', p_user using errcode = 'P0003';
  end if;
  if v_existing is not null then
    return;   -- idempotent: erasure is one-way and never re-stamped
  end if;

  update public.profiles
     set full_name      = 'Erased person',
         last_tenant_id = null,
         erased_at      = now()
   where user_id = p_user;

  perform audit.write_platform('person.erased', 'profile', p_user,
                               jsonb_build_object('erased_at', now()));
end $fn$;

-- No grant to `authenticated`: the only caller is the platform path, which
-- connects with the service role — and that caller has to be named, or the
-- documented path cannot run. It was not, so this function was callable by
-- nobody at all.
grant execute on function app.erase_person(uuid) to service_role;

-- PUBLIC's built-in EXECUTE default cannot be revoked by default privileges
-- (see the note in migration 1), so it is revoked explicitly here. Trigger
-- functions need no grant at all: Postgres does not check EXECUTE on a function
-- invoked by a trigger, so withholding it costs nothing and closes a direct
-- call path.
revoke all on all functions in schema app from public;
