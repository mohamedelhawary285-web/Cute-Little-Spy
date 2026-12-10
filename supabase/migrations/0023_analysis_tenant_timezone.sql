-- Migration 23 — spec 010 T006/T007: tenants.timezone.
--
-- FR-002a resolves a reporting period in the tenant's timezone, and "whole
-- calendar month" has no meaning without one: a Gulf tenant's January is not
-- UTC's January at either boundary. `tenants` (migration 0005) carries
-- default_locale, base_currency, country, auto_approve_enabled,
-- ai_confidence_threshold, approved_edit_policy and ai_external_allowed -- and
-- no timezone. The default is the Gulf default the project already assumes
-- (research R9).
--
-- Forward-only: 0005_foundation_tenants.sql is on origin/main and is NOT
-- edited. The column, its default, its validation and its grants all arrive
-- here (Principle VIII).

alter table public.tenants
  add column timezone text not null default 'Asia/Riyadh';

-- A CHECK cannot do this validation: testing a name against
-- pg_catalog.pg_timezone_names requires a subquery, which CHECK forbids. The
-- trigger is the only correct enforcement (research R9).
--
-- The body re-validates only when the value actually arrives or changes. That
-- is not merely an optimisation -- pg_timezone_names is a view over the tz
-- database and scanning it on every unrelated `update public.tenants` would
-- tax every tenant-settings write. An invalid value still cannot be stored by
-- any path, which is the whole contract.
create or replace function app.tg_tenants_timezone_valid() returns trigger
language plpgsql security invoker set search_path = '' as $fn$
begin
  if tg_op = 'INSERT' or new.timezone is distinct from old.timezone then
    if not exists (select 1 from pg_catalog.pg_timezone_names z
                    where z.name = new.timezone) then
      raise exception 'unknown timezone: %', new.timezone
        using errcode = 'P0020';
    end if;
  end if;
  return new;
end $fn$;

create trigger tg_tenants_timezone_valid
  before insert or update on public.tenants
  for each row execute function app.tg_tenants_timezone_valid();

-- This migration created a function in `app`, and CREATE FUNCTION grants
-- EXECUTE to PUBLIC by default -- the 010_grants.sql baseline (no function in
-- app or audit executable by anon) holds only if every function-creating
-- migration revokes explicitly, as the foundation migrations each do.
revoke all on all functions in schema app from public;

-- The column joins the tenant-settings grant beside default_locale and
-- base_currency, so an Admin may read and change it through PATCH /tenant.
-- Both grants are needed: 0005 lists those siblings in its select grant as
-- well as its update grant, and the API cannot resolve a period against a
-- column it may not read.
--
-- app.tg_columns_immutable is deliberately NOT extended to timezone: unlike
-- status, slug and created_by, this is a setting a tenant administers. Spec
-- 010's invalidation trigger is what keeps already-computed figures honest
-- when it changes (contracts/sql-interface.md §7) -- the column is mutable by
-- design, and the snapshots follow it.
grant select (timezone) on public.tenants to authenticated;
grant update (timezone) on public.tenants to authenticated;
