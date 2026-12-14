-- supabase/scripts/create_api_user.sql — P0.9, FR-052, D18
--
-- Run ONCE per project, as a privileged role, with the password supplied at
-- runtime so no credential enters the change history:
--
--   psql "$ADMIN_URL" -v api_user_password="$(openssl rand -base64 32)" \
--        -f supabase/scripts/create_api_user.sql
--
-- `noinherit` is the entire point. `api_user` holds no privilege at all until a
-- request runs `set local role authenticated` inside its transaction. Without
-- it the role would carry `authenticated`'s rights on every connection,
-- including outside any transaction that set the JWT claims — so RLS would
-- evaluate with `auth.uid()` null while the table grants still applied, and the
-- helpers would silently treat the caller as nobody rather than refuse them.
--
-- It is never granted `service_role`, `postgres` or `anon`, and never
-- BYPASSRLS. `supabase/tests/015_connection_role.sql` asserts all four
-- negatives, because an over-granted connection role works perfectly until the
-- day it matters.

\set ON_ERROR_STOP on

-- psql does NOT substitute `:'api_user_password'` inside a dollar-quoted body:
-- its lexer recognises the dollar quotes and leaves the text alone, so the
-- previous version of this script failed with `syntax error at or near ":"` and
-- had never been run. The value is placed in a session setting out here, where
-- substitution does happen, read back inside the block, and cleared at the end
-- so it is not left readable for the rest of the session.
-- `is not null` so the password value is never echoed to stdout; the setting is
-- still written for the DO block below (same pattern as the clear at the end).
select set_config('bootstrap.api_user_password', :'api_user_password', false) is not null
       as password_set;

do $$
declare v_pw text := current_setting('bootstrap.api_user_password', true);
begin
  if v_pw is null or v_pw = '' then
    raise exception 'api_user_password is required: pass -v api_user_password=<secret>';
  end if;
  if not exists (select 1 from pg_roles where rolname = 'api_user') then
    execute format('create role api_user with login noinherit password %L', v_pw);
  else
    execute format('alter role api_user with login noinherit password %L', v_pw);
    raise notice 'api_user already existed: password rotated, privileges reasserted';
  end if;
end $$;

-- The only role it may assume.
grant authenticated to api_user;

-- Migration 0053: the one narrow role the API assumes, in its own short
-- transaction, to record a refusal (FR-046a, FR-049). It can write a security
-- event and nothing else; see the migration header for why it is not service_role.
grant security_event_writer to api_user;

-- And the only one it holds. An allowlist rather than a single grant, because
-- this script also runs against an api_user that already exists: a membership
-- added by hand or by an earlier version — `service_role` above all — would
-- otherwise survive every rerun, and the closing SELECT would report the role
-- as correctly configured while it carried far more than `authenticated`.
do $$
declare r record;
begin
  for r in select g.rolname
             from pg_auth_members m
             join pg_roles g on g.oid = m.roleid
             join pg_roles u on u.oid = m.member
            where u.rolname = 'api_user'
              -- D57 adds exactly one role to D18's single allowed membership.
              and g.rolname not in ('authenticated', 'security_event_writer')
  loop
    execute format('revoke %I from api_user', r.rolname);
    raise warning 'revoked unexpected role membership % from api_user', r.rolname;
  end loop;
end $$;

-- Bounded by default rather than by hope: a statement that outlives the
-- request's own timeout, or a transaction abandoned mid-flight, holds a pooled
-- connection and the row locks taken inside it.
alter role api_user set statement_timeout                    = '15s';
alter role api_user set idle_in_transaction_session_timeout   = '30s';
alter role api_user set search_path                           = '';

-- The four negatives the pgTAP file asserts, restated here so the script that
-- creates the role is also the script that states its limits.
--
-- Setting them is attempted and not required: ALTER ROLE ... NOSUPERUSER and
-- NOBYPASSRLS may only be issued by a superuser, and the `postgres` role on a
-- Supabase project is not one — this script aborted on that statement with
-- "permission denied to alter role", before clearing the password setting
-- below. A newly created role has all five attributes off already, so the
-- statement is redundant in the normal case and unavailable in the one where it
-- would matter.
--
-- What replaces it is a check that refuses to report success on a role that
-- carries any of them, which is the part that was actually worth having: an
-- `api_user` someone had pre-created as a superuser would otherwise have been
-- reported as correctly configured.
do $$
declare r record;
begin
  begin
    execute 'alter role api_user with nobypassrls nosuperuser nocreatedb '
            'nocreaterole noreplication';
  exception when insufficient_privilege then
    raise notice 'not superuser: api_user attributes are verified, not set';
  end;

  select rolsuper, rolbypassrls, rolcreatedb, rolcreaterole, rolreplication, rolinherit
    into r from pg_roles where rolname = 'api_user';

  if r.rolsuper or r.rolbypassrls or r.rolcreatedb or r.rolcreaterole
     or r.rolreplication or r.rolinherit then
    raise exception 'api_user carries attributes it must not: '
                    'super=% bypassrls=% createdb=% createrole=% replication=% inherit=%',
                    r.rolsuper, r.rolbypassrls, r.rolcreatedb, r.rolcreaterole,
                    r.rolreplication, r.rolinherit;
  end if;
end $$;

select set_config('bootstrap.api_user_password', '', false) is not null as password_cleared;

select 'api_user configured' as status,
       rolinherit  as inherits_should_be_false,
       rolbypassrls as bypassrls_should_be_false,
       rolsuper     as superuser_should_be_false
  from pg_roles where rolname = 'api_user';
