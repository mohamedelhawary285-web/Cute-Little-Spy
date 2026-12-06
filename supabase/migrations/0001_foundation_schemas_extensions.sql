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
grant usage on schema app to authenticated;

alter default privileges in schema public revoke all on tables    from anon;
alter default privileges in schema public revoke all on sequences from anon;
alter default privileges in schema public revoke all on functions from anon, public;
revoke all on all tables    in schema public from anon;
revoke all on all sequences in schema public from anon;
revoke usage on schema public from anon;
