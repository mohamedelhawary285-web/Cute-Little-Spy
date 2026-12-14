-- 0053 — the API's refusal-recording path (spec 001 T045, T046; FR-046a,
-- FR-047, FR-049). Proven by `supabase/tests/160_security_event_writer.sql`.
--
-- THE GAP. `audit.write_security_event` is granted to service_role only, and
-- for a good reason recorded in 0013: granted to `authenticated` it let any end
-- user fabricate an event naming somebody else. But the API connects as
-- `api_user`, which may assume `authenticated` and nothing else (D18), and the
-- service role is confined to the worker, `/platform/*` and one invitation
-- function (docs/architecture/security.md T9). So no API code path could record
-- a refusal at all, and FR-046a's four refusal points had nowhere to write.
--
-- THE CHOICE. A dedicated NOLOGIN, NOINHERIT role, `security_event_writer`,
-- that can do exactly two things -- write a security event, and record an
-- identifier probe -- with no table privilege of any kind, and that only
-- `api_user` may assume (`supabase/scripts/create_api_user.sql` grants the
-- membership, since `db reset` recreates `api_user`). End users reach the
-- database as `authenticated`, or through PostgREST's own authenticator, never
-- as `api_user`, so they still cannot forge an event; and the service role is
-- not widened. The API assumes the role in its OWN short transaction after the
-- response is decided (FR-049), never inside the caller's.
--
-- `audit.record_id_probe`. FR-046a's fourth refusal point is "an identifier
-- belonging to another tenant". The API answers a missing identifier with one
-- `not_found` whatever the reason (FR-003a: nothing may branch on "exists in
-- another tenant"), so it cannot know, on the response path, whether the miss
-- was a probe. This function decides AFTER the response: it looks the id up in
-- the named tenant-owned table and records `cross_tenant_read`/`_write`
-- naming the owning tenant only when the id exists elsewhere. An id that names
-- nothing, or one in the acting tenant, records nothing. The table name is
-- checked against the catalogue (a `public` table with a `tenant_id` column)
-- and used only through `%I`.

do $$
begin
  if not exists (select 1 from pg_roles where rolname = 'security_event_writer') then
    create role security_event_writer nologin noinherit;
  end if;
end $$;
-- No ALTER ROLE: the migration runs as `postgres`, which is not a superuser
-- in Supabase and may not set NOSUPERUSER/NOBYPASSRLS. Every such attribute
-- defaults to off for CREATE ROLE, and 160 asserts the role's shape.

grant usage on schema audit to security_event_writer;
grant execute on function audit.write_security_event(uuid,uuid,text,text,text,text,uuid,inet,text)
  to security_event_writer;

create or replace function audit.record_id_probe(
  p_actor          uuid,
  p_acting_tenant  uuid,
  p_table          text,
  p_entity_id      uuid,
  p_write          boolean,
  p_route          text,
  p_method         text,
  p_ip             inet default null,
  p_request_id     text default null
) returns boolean
language plpgsql volatile security definer set search_path = '' as $fn$
declare
  v_owner uuid;
begin
  if p_table is null or not exists (
       select 1
         from pg_catalog.pg_class c
         join pg_catalog.pg_namespace n on n.oid = c.relnamespace
         join pg_catalog.pg_attribute a on a.attrelid = c.oid
        where n.nspname = 'public' and c.relkind = 'r' and c.relname = p_table
          and a.attname = 'tenant_id' and not a.attisdropped) then
    raise exception 'record_id_probe: % is not a tenant-owned table', p_table
      using errcode = '22023';
  end if;
  if p_entity_id is null then
    return false;
  end if;

  if p_table = 'memberships' then
    -- A member is addressed by the PERSON (`/members/{user_id}`), not by the
    -- membership row, so a probe names a user_id. A person can belong to
    -- several tenants; any membership outside the acting tenant makes it a
    -- probe, and the earliest such tenant is the one named.
    select m.tenant_id into v_owner
      from public.memberships m
     where m.user_id = p_entity_id and m.tenant_id <> p_acting_tenant
     order by m.created_at, m.tenant_id
     limit 1;
  else
    execute pg_catalog.format('select tenant_id from public.%I where id = $1', p_table)
       into v_owner
      using p_entity_id;
  end if;

  if v_owner is null or v_owner = p_acting_tenant then
    return false;   -- names nothing, or names the caller's own row: not a probe
  end if;

  perform audit.write_security_event(
            p_actor, v_owner,
            case when p_write then 'cross_tenant_write' else 'cross_tenant_read' end,
            p_route, p_method, p_table, p_entity_id, p_ip, p_request_id);
  return true;
end $fn$;

revoke all on function audit.record_id_probe(uuid,uuid,text,uuid,boolean,text,text,inet,text) from public;
grant execute on function audit.record_id_probe(uuid,uuid,text,uuid,boolean,text,text,inet,text)
  to security_event_writer, service_role;

comment on function audit.record_id_probe(uuid,uuid,text,uuid,boolean,text,text,inet,text) is
  'FR-046a: after a not_found response, records cross_tenant_read/write naming '
  'the owning tenant only when the id exists in another tenant. Called by the '
  'API as security_event_writer, off the response path (FR-049).';

-- When api_user already exists (a migration applied to a provisioned database),
-- grant the membership now; after a reset, create_api_user.sql grants it.
do $$
begin
  if exists (select 1 from pg_roles where rolname = 'api_user') then
    grant security_event_writer to api_user;
  end if;
end $$;
