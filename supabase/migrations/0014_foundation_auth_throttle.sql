-- Migration 14 — P0.3g Sign-in throttle (new, RD-01, RD-07) — FR-021, FR-021b, FR-021d
--
-- Not entities the product talks about: two counters the sign-in path consults
-- through the `/auth/*` proxy. Neither holds an address or an IP in the clear,
-- so neither is itself an enumeration oracle.
--
-- Windows expire by themselves and the hourly prune below clears them, so a
-- refusal resolves with no administrator, no support request and no password
-- reset (FR-021a).

create table public.auth_throttle (
  id              bigint generated always as identity primary key,
  -- Independent caps per scope, so one source cannot cycle through many
  -- addresses while each address stays under its own limit.
  scope           text not null check (scope in ('email','origin')),
  -- SHA-256 of the lowercased address, or of the origin. 32 bytes, enforced:
  -- a shorter value would mean something other than a digest got stored.
  key_hash        bytea not null check (octet_length(key_hash) = 32),
  window_start    timestamptz not null,
  failure_count   integer not null default 0 check (failure_count >= 0),
  last_failure_at timestamptz not null default now(),
  constraint auth_throttle_window_key unique (scope, key_hash, window_start)
);
create index auth_throttle_window_idx on public.auth_throttle (window_start);

-- FR-021d caps the number of DISTINCT addresses one origin tries per hour at 20.
-- That is a cardinality question, and a counter cannot answer it: the pairs have
-- to be stored to be counted. With `on conflict do nothing`, the row count for
-- an origin and window IS the distinct-address count.
create table public.auth_throttle_pairs (
  id           bigint generated always as identity primary key,
  origin_hash  bytea not null check (octet_length(origin_hash) = 32),
  email_hash   bytea not null check (octet_length(email_hash)  = 32),
  window_start timestamptz not null,
  created_at   timestamptz not null default now(),
  constraint auth_throttle_pairs_key unique (origin_hash, email_hash, window_start)
);
create index auth_throttle_pairs_window_idx on public.auth_throttle_pairs (window_start);
create index auth_throttle_pairs_origin_idx on public.auth_throttle_pairs (origin_hash, window_start);

-- ---------------------------------------------------------------------------
-- Privileges: nothing at all for `authenticated`, nothing for `anon`
-- ---------------------------------------------------------------------------
-- No grant of any kind, `select` included: a client that could read these
-- counters could read how close any address is to its cap, which is the
-- enumeration signal the hashing exists to remove. Written and read only
-- through the security-definer functions below. RLS is still enabled with the
-- four deny policies, so the catalogue guard sees the same shape everywhere and
-- a future grant cannot quietly open the table.
-- Revoked rather than merely never granted: Supabase's recorded default ACL
-- grants anon, authenticated and service_role on every new table in `public`,
-- so a table that is meant to carry no grant has to say so.
revoke all on public.auth_throttle       from anon, authenticated, service_role;
revoke all on public.auth_throttle_pairs from anon, authenticated, service_role;

alter table public.auth_throttle       enable row level security;
alter table public.auth_throttle_pairs enable row level security;

create policy auth_throttle_select on public.auth_throttle for select to authenticated using (false);
create policy auth_throttle_insert on public.auth_throttle for insert to authenticated with check (false);
create policy auth_throttle_update on public.auth_throttle for update to authenticated using (false);
create policy auth_throttle_delete on public.auth_throttle for delete to authenticated using (false);

create policy auth_throttle_pairs_select on public.auth_throttle_pairs for select to authenticated using (false);
create policy auth_throttle_pairs_insert on public.auth_throttle_pairs for insert to authenticated with check (false);
create policy auth_throttle_pairs_update on public.auth_throttle_pairs for update to authenticated using (false);
create policy auth_throttle_pairs_delete on public.auth_throttle_pairs for delete to authenticated using (false);

-- ---------------------------------------------------------------------------
-- app.throttle_check_and_count — FR-021, FR-021b
-- ---------------------------------------------------------------------------
-- Counts this failure and returns the decision plus the delay the API should
-- await. The count happens first and the decision is read from the result, so a
-- caller cannot probe the limit without also paying into it.
create or replace function app.throttle_check_and_count(
  p_scope    text,
  p_key_hash bytea,
  p_limit    integer)
returns table (allowed boolean, retry_after_seconds integer)
language plpgsql security definer set search_path = '' as $fn$
declare
  v_window timestamptz := date_trunc('hour', now());
  v_count  integer;
begin
  insert into public.auth_throttle (scope, key_hash, window_start, failure_count, last_failure_at)
  values (p_scope, p_key_hash, v_window, 1, now())
  on conflict (scope, key_hash, window_start) do update
    set failure_count   = public.auth_throttle.failure_count + 1,
        last_failure_at = now()
  returning failure_count into v_count;

  return query select
    v_count <= p_limit,
    case when v_count <= p_limit then 0
         else greatest(1, ceil(extract(epoch from (v_window + interval '1 hour' - now())))::integer)
    end;
end $fn$;

-- ---------------------------------------------------------------------------
-- app.throttle_count_distinct_pair — FR-021d
-- ---------------------------------------------------------------------------
-- The cardinality half of the throttle, which the counter above cannot express.
-- T021 names only `throttle_check_and_count`, but the distinct-address cap needs
-- its own entry point: it answers "how many different addresses has this origin
-- tried this hour", and the cap fires at the twenty-first — far earlier than the
-- hundred-attempt cap, and far above the dozen attempts a shared office
-- connection produces on a bad morning.
create or replace function app.throttle_count_distinct_pair(
  p_origin_hash bytea,
  p_email_hash  bytea,
  p_limit       integer default 20)
returns table (allowed boolean, distinct_addresses integer)
language plpgsql security definer set search_path = '' as $fn$
declare
  v_window timestamptz := date_trunc('hour', now());
  v_count  integer;
begin
  -- One lock per origin and window. Counting rows after inserting is a
  -- cardinality check against a snapshot: with 19 addresses already recorded,
  -- two concurrent calls for two new addresses each counted 20, each found
  -- itself within the cap of 20, and 21 distinct addresses were admitted.
  perform pg_catalog.pg_advisory_xact_lock(
    pg_catalog.hashtextextended('app.throttle_pairs:' || encode(p_origin_hash, 'hex')
                                || ':' || v_window::text, 0));

  insert into public.auth_throttle_pairs (origin_hash, email_hash, window_start)
  values (p_origin_hash, p_email_hash, v_window)
  on conflict (origin_hash, email_hash, window_start) do nothing;

  select count(*) into v_count from public.auth_throttle_pairs
   where origin_hash = p_origin_hash and window_start = v_window;

  return query select v_count <= p_limit, v_count;
end $fn$;

-- `authenticated` is what the contract specifies for `throttle_check_and_count`,
-- so it is kept. But the sign-in path is the caller, and at sign-in there is no
-- authenticated session yet — so the service role is the role that actually
-- reaches these, and it held no grant at all. Both are named.
--
-- Note for the API: these take the hashes as arguments, so any role that can
-- call them can drive the counter for an address it chooses. The `/auth/*`
-- proxy must derive the hashes itself and must not expose either function as a
-- route, or an authenticated caller could lock another person out of sign-in.
grant execute on function app.throttle_check_and_count(text,bytea,integer)       to authenticated, service_role;
grant execute on function app.throttle_count_distinct_pair(bytea,bytea,integer)  to authenticated, service_role;

-- ---------------------------------------------------------------------------
-- The hourly prune
-- ---------------------------------------------------------------------------
-- Keeps the current and previous window so a request straddling the hour
-- boundary still sees its own count, and drops the rest.
create or replace function app.prune_auth_throttle() returns void
language plpgsql security definer set search_path = '' as $fn$
begin
  delete from public.auth_throttle
   where window_start < date_trunc('hour', now()) - interval '1 hour';
  delete from public.auth_throttle_pairs
   where window_start < date_trunc('hour', now()) - interval '1 hour';
end $fn$;

grant execute on function app.prune_auth_throttle() to service_role;

-- Scheduled only where pg_cron is actually installed. A local stack or a test
-- database may not have it, and a migration that hard-depends on it would fail
-- there — which is the sort of environment difference that gets discovered on
-- the day of a release rather than the day of the change.
do $$
begin
  if exists (select 1 from pg_extension where extname = 'pg_cron') then
    perform cron.unschedule('prune-auth-throttle')
      where exists (select 1 from cron.job where jobname = 'prune-auth-throttle');
    perform cron.schedule('prune-auth-throttle', '17 * * * *',
                          'select app.prune_auth_throttle()');
  else
    raise notice 'pg_cron not installed: prune-auth-throttle not scheduled';
  end if;
end $$;

-- PUBLIC's built-in EXECUTE default cannot be revoked by default privileges
-- (see the note in migration 1), so it is revoked explicitly here. Trigger
-- functions need no grant at all: Postgres does not check EXECUTE on a function
-- invoked by a trigger, so withholding it costs nothing and closes a direct
-- call path.
revoke all on all functions in schema app from public;
