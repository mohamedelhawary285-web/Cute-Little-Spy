-- Migration 3 — P0.3c Generic trigger functions: tenant immutability, updated_at, append-only, column immutability

create or replace function app.tg_tenant_id_immutable() returns trigger
language plpgsql security invoker set search_path = '' as $fn$
begin
  if new.tenant_id is distinct from old.tenant_id then
    raise exception 'tenant_id is immutable (table %.%)', tg_table_schema, tg_table_name
      using errcode = '42501';
  end if;
  return new;
end $fn$;

create or replace function app.tg_set_updated_at() returns trigger
language plpgsql security invoker set search_path = '' as $fn$
begin new.updated_at := now(); return new; end $fn$;

create or replace function app.tg_append_only() returns trigger
language plpgsql security invoker set search_path = '' as $fn$
begin
  raise exception '%.% is append-only', tg_table_schema, tg_table_name using errcode = '42501';
end $fn$;

-- Guards the named columns against an END USER's write, and only that.
--
-- The gate on `auth.uid()` is load-bearing, not a loosening. Without it this
-- trigger refused writes that the product depends on, and both failures were
-- silent until exercised:
--
--   * `tenants.status` could never change, so a tenant could not be suspended or
--     reactivated by anyone — the one operation the column exists for (FR-011,
--     FR-050). `/platform/*` runs with the service role and no end-user
--     identity, so it lands in the exempt branch.
--   * deleting an account that had created a tenant failed outright: the
--     `created_by` foreign key's ON DELETE SET NULL fires this trigger as a
--     row update, and it raised 42501 from inside the FK action.
--
-- The end-user layer is not weakened by the gate, because a column guarded here
-- is also withheld from that table's column-level UPDATE grant. An end user is
-- refused by the grant first; this trigger is the second layer behind it, and
-- `auth.uid()` is still the end user's inside a SECURITY DEFINER function, so
-- the guard follows them through `app.*` entry points too.
--
-- Same idiom as `app.tg_membership_change_guard`'s owner check, for the same
-- reason: a system context has no end user to hold to a product rule.
create or replace function app.tg_columns_immutable() returns trigger
language plpgsql security invoker set search_path = '' as $fn$
declare col text; old_v jsonb; new_v jsonb;
begin
  if auth.uid() is null then
    return new;   -- migration, seed, service role, or an FK referential action
  end if;
  old_v := to_jsonb(old); new_v := to_jsonb(new);
  foreach col in array tg_argv loop
    if old_v -> col is distinct from new_v -> col then
      raise exception 'column %.% is immutable', tg_table_name, col using errcode = '42501';
    end if;
  end loop;
  return new;
end $fn$;

-- PUBLIC's built-in EXECUTE default cannot be revoked by default privileges
-- (see the note in migration 1), so it is revoked explicitly here. Trigger
-- functions need no grant at all: Postgres does not check EXECUTE on a function
-- invoked by a trigger, so withholding it costs nothing and closes a direct
-- call path.
revoke all on all functions in schema app from public;
