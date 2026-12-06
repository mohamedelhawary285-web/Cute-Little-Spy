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

create or replace function app.tg_columns_immutable() returns trigger
language plpgsql security invoker set search_path = '' as $fn$
declare col text; old_v jsonb := to_jsonb(old); new_v jsonb := to_jsonb(new);
begin
  foreach col in array tg_argv loop
    if old_v -> col is distinct from new_v -> col then
      raise exception 'column %.% is immutable', tg_table_name, col using errcode = '42501';
    end if;
  end loop;
  return new;
end $fn$;