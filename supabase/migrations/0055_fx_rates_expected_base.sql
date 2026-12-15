-- Migration 55 — spec 004 data-model.md §4.12: every FX rate write names the
-- base currency it was computed against, on EVERY write path.
--
-- The contract (004 data-model.md §4.12, contracts/http-api.md §FX rates)
-- binds "the API service, security-definer functions, AND direct database
-- writes by any authorized role". Until now nothing enforced it: 0020 anchors
-- the base row at rate 1 but cannot tell a writer that the base moved
-- underneath it, so a rate computed in units of the OLD base would commit
-- unchanged straight after a base change. Enforcing it in the API alone would
-- leave a direct PostgREST write unbound, so it lives here, in a trigger
-- (user decision 2026-12-14, Wave 2).
--
-- How a writer names the base, checked in this order:
--   1. the transaction-local setting `app.expected_base_currency` -- what the
--      API sets (`set_config(..., true)`) from the body field or header;
--   2. the PostgREST request header `X-Expected-Base-Currency`, which
--      PostgREST exposes as `request.headers` -- so a direct client write can
--      satisfy the rule without an RPC.
-- Neither supplied -> P0024 expected_base_currency_required (422).
-- Supplied but not the tenant's current base -> P0023 base_currency_moved (409).
--
-- Ordering, as §4.12 fixes it: take the tenant's FX advisory lock FIRST, then
-- read tenants.base_currency. Under READ COMMITTED each statement takes a
-- fresh snapshot, so the read after the lock sees every base change committed
-- before the lock was granted. Under REPEATABLE READ / SERIALIZABLE the
-- transaction snapshot predates the lock, and §4.12 forbids using it, so such
-- a write is refused outright rather than checked against a stale base.
--
-- A base change takes the SAME lock (tg_tenants_base_currency_lock below), so
-- rate writes and base changes serialize instead of racing.
--
-- Exempt: the table OWNER (`postgres`: migrations, seed, operator SQL). It can
-- `alter table ... disable trigger` at will, so binding it would be theatre;
-- the rule is for the roles a client reaches -- authenticated (the API and
-- PostgREST) and service_role -- and those are all bound. The function is
-- SECURITY INVOKER precisely so `current_user` is the writer: a writing
-- member can read its own tenants row, and service_role bypasses RLS.
--
-- Exempt, by the two-part test 0009/§4.12 use: a DELETE fired by the tenant's
-- own ON DELETE CASCADE (pg_trigger_depth() > 1 AND no surviving tenants row).
-- That path cannot name a base -- the tenant is already gone from its
-- snapshot -- and binding it would make every tenant holding one rate
-- undeletable (FR-050).

create or replace function app.tg_fx_rates_expected_base() returns trigger
language plpgsql
set search_path = ''
as $$
declare
  v_tenant   uuid := case when tg_op = 'DELETE' then old.tenant_id else new.tenant_id end;
  v_expected text;
  v_base     text;
  v_headers  text;
begin
  if current_user = 'postgres' then
    return case when tg_op = 'DELETE' then old else new end;
  end if;

  -- A caller with no write role is refused by RLS, with RLS's own answer
  -- (42501), exactly as before this migration: the 030/035/040/130 sweeps
  -- assert that answer, and naming a base must not change who may write.
  -- Only `authenticated` is subject to RLS here; service_role bypasses it,
  -- so it is never let through on this branch.
  if current_user = 'authenticated'
     and not app.has_role(v_tenant, array['owner', 'admin', 'analyst']::app.member_role[]) then
    return case when tg_op = 'DELETE' then old else new end;
  end if;

  if tg_op = 'DELETE'
     and pg_catalog.pg_trigger_depth() > 1
     and not exists (select 1 from public.tenants t where t.id = v_tenant) then
    return old;
  end if;

  if pg_catalog.current_setting('transaction_isolation') <> 'read committed' then
    raise exception 'fx_rates writes must run under READ COMMITTED'
      using errcode = '0A000',
            hint = 'the expected-base check needs a snapshot taken after the FX lock';
  end if;

  v_expected := nullif(pg_catalog.current_setting('app.expected_base_currency', true), '');
  if v_expected is null then
    v_headers := nullif(pg_catalog.current_setting('request.headers', true), '');
    if v_headers is not null then
      v_expected := nullif(v_headers::json ->> 'x-expected-base-currency', '');
    end if;
  end if;
  if v_expected is null then
    raise exception 'an fx_rates write must name the base currency it expects'
      using errcode = 'P0024';
  end if;

  perform pg_catalog.pg_advisory_xact_lock(
    pg_catalog.hashtextextended('app.fx_rates:' || v_tenant::text, 0));
  select t.base_currency into v_base from public.tenants t where t.id = v_tenant;
  if v_base is distinct from pg_catalog.upper(v_expected) then
    raise exception 'the base currency has moved'
      using errcode = 'P0023';
  end if;

  -- The base-row anchor, re-checked against the SAME post-lock base.
  -- tg_fx_rates_base_is_one (0020) still runs earlier, unlocked: it can read
  -- a base a concurrent change is about to replace, so on its own it could
  -- pass a non-1 rate for what is, by commit time, the base. Checking here,
  -- after the lock and against v_base, closes that; the earlier check can at
  -- worst refuse conservatively, never admit.
  if tg_op <> 'DELETE' and new.currency = v_base and new.rate_to_base <> 1 then
    raise exception 'the base-currency rate must be exactly 1'
      using errcode = '23514';
  end if;

  return case when tg_op = 'DELETE' then old else new end;
end;
$$;

-- Named to sort LAST among fx_rates' BEFORE triggers (Postgres fires them in
-- name order): every other guard -- tenant_id immutability, the draft-only and
-- manual-only rules, the base-row anchor -- reports its own, more specific
-- refusal first, and the lock is taken only by a write that passed them all.
create trigger tg_fx_rates_zz_expected_base
  before insert or update or delete on public.fx_rates
  for each row execute function app.tg_fx_rates_expected_base();

-- Lock ORDER. PostgreSQL locks an UPDATE/DELETE target row before it calls
-- that row's BEFORE trigger, so a row-level lock alone is taken AFTER the row
-- lock: two multi-row statements on one tenant could each hold a row the
-- other wants while waiting for the other's advisory lock -- a deadlock. A
-- BEFORE ... FOR EACH STATEMENT trigger fires before any row is touched, so it
-- takes the advisory lock(s) first; the row-level trigger's own request is
-- then re-entrant. It cannot see the rows yet, so it locks every tenant the
-- caller belongs to, in tenant_id order (one, in practice). The owner role is
-- exempt here for the same reason as in the row trigger.
create or replace function app.tg_fx_rates_lock_first() returns trigger
language plpgsql
set search_path = ''
as $$
begin
  if current_user = 'postgres' then
    return null;
  end if;
  perform pg_catalog.pg_advisory_xact_lock(
            pg_catalog.hashtextextended('app.fx_rates:' || m.tenant_id::text, 0))
     from (select tenant_id from public.memberships
            where user_id = auth.uid()
            order by tenant_id) m;
  return null;
end;
$$;

create trigger tg_fx_rates_aa_lock_first
  before insert or update or delete on public.fx_rates
  for each statement execute function app.tg_fx_rates_lock_first();

create or replace function app.tg_tenants_base_currency_lock() returns trigger
language plpgsql
set search_path = ''
as $$
begin
  -- The same key tg_fx_rates_expected_base takes.
  perform pg_catalog.pg_advisory_xact_lock(
    pg_catalog.hashtextextended('app.fx_rates:' || new.id::text, 0));
  return new;
end;
$$;

create trigger tg_tenants_base_currency_lock
  before update of base_currency on public.tenants
  for each row
  when (old.base_currency is distinct from new.base_currency)
  execute function app.tg_tenants_base_currency_lock();

-- CREATE FUNCTION grants EXECUTE to PUBLIC; the 010_grants baseline holds only
-- if every function-creating migration revokes explicitly.
revoke all on function app.tg_fx_rates_expected_base() from public;
revoke all on function app.tg_tenants_base_currency_lock() from public;
revoke all on function app.tg_fx_rates_lock_first() from public;
