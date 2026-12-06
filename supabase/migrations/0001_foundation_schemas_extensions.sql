-- Migration 1 — P0.3a Foundation schemas, extensions, privilege baseline
-- Creates schemas app/audit, extensions postgis/pg_trgm/pgtap/pg_cron,
-- and revokes default privileges from anon so new tables are not leaked.

create schema if not exists app;
create schema if not exists audit;

create extension if not exists postgis  with schema extensions;
create extension if not exists pg_trgm  with schema extensions;
create extension if not exists pgtap    with schema extensions;
create extension if not exists pg_cron  with schema extensions;

revoke all on schema app, audit from public;
-- `authenticated` needs usage on BOTH schemas: `audit.write` is granted to it in
-- migration 9, and an execute grant is unreachable without usage on its schema.
grant usage on schema app, audit to authenticated;
-- `service_role` needs it too, and did not have it. Every function documented as
-- "called by the platform path with the service role" — `app.erase_person`,
-- `audit.write_platform`, `audit.write_security_event`, the throttle helpers —
-- was unreachable by that caller, because an execute grant cannot be used
-- without usage on the function's schema. The grant is usage only: the tables in
-- these schemas stay governed by their own grants.
grant usage on schema app, audit to service_role;

-- NOTE, verified on PostgreSQL 17.12, do not "simplify" this away:
-- `alter default privileges ... revoke execute on functions from public` CANNOT
-- suppress PUBLIC's built-in EXECUTE on new functions. That default lives in
-- acldefault() rather than in pg_default_acl, the REVOKE records no row, and it
-- is merged into every new function's ACL regardless. A revoke only shrinks a
-- default that ALTER DEFAULT PRIVILEGES itself granted.
--
-- The consequence: every migration that creates a function in `app` or `audit`
-- must revoke PUBLIC explicitly and then name its callers. Each one does, at the
-- end of the file. Relying on a default here would leave security-definer
-- functions such as `app.erase_person` callable by anyone.
--
-- The `public`-schema revokes below are a different case and do work: Supabase
-- records real default ACLs there granting `anon`, so there is something to
-- shrink.

alter default privileges in schema public revoke all on tables    from anon;
alter default privileges in schema public revoke all on sequences from anon;
alter default privileges in schema public revoke all on functions from anon, public;
revoke all on all tables    in schema public from anon;
revoke all on all sequences in schema public from anon;
-- Revoke from `public` (the pseudo-role), not only from `anon`. The `public`
-- schema carries `=U/pg_database_owner` by default, which `anon` inherits, so
-- revoking the explicit `anon` grant alone leaves usage in place — FR-005.
revoke usage on schema public from public, anon;
-- Re-grant explicitly to the roles that must keep it. Revoking from PUBLIC
-- removes it from every role that held it only by inheritance, and on a Supabase
-- project `authenticated` happens to carry its own grant while on a bare
-- Postgres it does not — so without this line the API works in one environment
-- and fails with "permission denied for schema public" in the other.
grant usage on schema public to authenticated, service_role;
