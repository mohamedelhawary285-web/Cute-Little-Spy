-- pgTAP: the privilege baseline — `anon` reaches nothing, and the audit tables
-- cannot be mutated by anyone (FR-004, FR-005, FR-040).
--
-- Catalogue-based on purpose: these assertions are written against pg_catalog
-- rather than against a list of table names, so a table added in a later phase
-- is covered on the day it is written and nobody has to remember to extend this
-- file.
--
-- Every check below is a real pgTAP assertion. The previous version of this file
-- opened with `has_no_privilege(...)`, which is not a pgTAP function at all, so
-- the file aborted on its first statement and the remaining three checks never
-- ran. Those three were written as bare `select count(*) = 0 as label` queries,
-- which return a result set and cannot fail a suite however they evaluate.

begin;
select plan(9);

-- ---------------------------------------------------------------------------
-- 1-2. anon cannot reach the schema at all
-- ---------------------------------------------------------------------------
-- Revoked from `public` (the pseudo-role), not only from `anon`: the `public`
-- schema carries `=U/pg_database_owner` by default and `anon` inherits it, so
-- revoking the explicit grant alone leaves usage in place.
select ok(not has_schema_privilege('anon', 'public', 'usage'),
          'anon has no USAGE on schema public');
select ok(not has_schema_privilege('anon', 'app', 'usage')
          and not has_schema_privilege('anon', 'audit', 'usage'),
          'anon has no USAGE on schema app or audit');

-- ---------------------------------------------------------------------------
-- 3-5. anon holds no object privilege anywhere in public
-- ---------------------------------------------------------------------------
-- `has_*_privilege` rather than `information_schema`, because the question is
-- what `anon` can actually DO. The information_schema views list grants whose
-- grantee is literally the role, so a privilege reaching `anon` by a grant to
-- PUBLIC, or through a role it is a member of, does not appear in them at all —
-- and a grant to PUBLIC is exactly the mistake most worth catching here, since
-- it is what `revoke ... from anon` leaves behind. Each assertion names the
-- offenders so a failure says which table and which privilege.
select is((select coalesce(string_agg(c.relname || ':' || p, ', '
                                      order by c.relname, p), '')
             from pg_class c,
                  unnest(array['select','insert','update','delete',
                               'truncate','references','trigger']) as p
            where c.relnamespace = 'public'::regnamespace
              and c.relkind = 'r'
              and has_table_privilege('anon', c.oid, p)),
          '',
          'anon can exercise no table privilege in public');

select is((select coalesce(string_agg(c.relname || '.' || a.attname || ':' || p, ', '
                                      order by c.relname, a.attname, p), '')
             from pg_class c
             join pg_attribute a on a.attrelid = c.oid
                                and a.attnum > 0 and not a.attisdropped,
                  unnest(array['select','insert','update','references']) as p
            where c.relnamespace = 'public'::regnamespace
              and c.relkind = 'r'
              and has_column_privilege('anon', c.oid, a.attnum, p)),
          '',
          'anon can exercise no column privilege in public');

select is((select coalesce(string_agg(c.relname || ':' || p, ', '
                                      order by c.relname, p), '')
             from pg_class c, unnest(array['select','update','usage']) as p
            where c.relnamespace = 'public'::regnamespace
              and c.relkind = 'S'
              and has_sequence_privilege('anon', c.oid, p)),
          '',
          'anon can exercise no sequence privilege in public');

-- ---------------------------------------------------------------------------
-- 6-7. no function in app or audit is reachable by anon or by PUBLIC
-- ---------------------------------------------------------------------------
-- PUBLIC's built-in EXECUTE default cannot be revoked through ALTER DEFAULT
-- PRIVILEGES (verified on 17.12 — see the note in migration 1), so each
-- migration revokes it explicitly. This is the assertion that catches the one
-- that forgets, and it matters most for the security-definer functions:
-- `app.erase_person` reachable by PUBLIC would let anyone erase anyone.
select is((select count(*) from pg_proc p
            where p.pronamespace in ('app'::regnamespace, 'audit'::regnamespace)
              and has_function_privilege('anon', p.oid, 'execute')),
          0::bigint,
          'no function in app or audit is executable by anon');

select is((select count(*) from pg_proc p, aclexplode(p.proacl) a
            where p.pronamespace in ('app'::regnamespace, 'audit'::regnamespace)
              and a.grantee = 0 and a.privilege_type = 'EXECUTE'),
          0::bigint,
          'no function in app or audit carries an explicit PUBLIC execute grant');

-- ---------------------------------------------------------------------------
-- 8. the audit tables take no mutating grant (FR-040, layer 1 of three)
-- ---------------------------------------------------------------------------
-- TRUNCATE is in the list because it is a privilege of its own that
-- `insert, update, delete` does not imply, Supabase's default ACL grants ALL on
-- new tables in `public`, and TRUNCATE fires no row trigger — so it would pass
-- layer 1 by default, be invisible to layer 2, and walk straight through layer
-- 3 to empty the audit trail in a single statement.
select is((select coalesce(string_agg(r || ' ' || t || ':' || p, ', '
                                      order by r, t, p), '')
             from unnest(array['anon','authenticated','service_role']) as r,
                  unnest(array['audit_log','platform_audit_log','security_events']) as t,
                  unnest(array['insert','update','delete','truncate']) as p
            where has_table_privilege(r, ('public.' || t)::regclass, p)),
          '',
          'no client role can insert, update, delete or truncate an append-only table');

-- ---------------------------------------------------------------------------
-- 9. the throttle counters are not readable by a client
-- ---------------------------------------------------------------------------
-- A client that could read these could read how close any address is to its
-- cap, which is the enumeration signal the hashing exists to remove.
select is((select coalesce(string_agg(r || ' ' || t || ':' || p, ', '
                                      order by r, t, p), '')
             from unnest(array['anon','authenticated','service_role']) as r,
                  unnest(array['auth_throttle','auth_throttle_pairs']) as t,
                  unnest(array['select','insert','update','delete','truncate']) as p
            where has_table_privilege(r, ('public.' || t)::regclass, p)),
          '',
          'no client role can touch auth_throttle or auth_throttle_pairs at all');

select * from finish();
rollback;
