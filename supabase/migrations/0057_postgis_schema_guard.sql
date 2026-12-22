-- Migration 57 - action A33: PostGIS must live in `extensions`, and every
-- PostGIS type a table uses must resolve there.
--
-- Why. 0001 installs PostGIS `with schema extensions`, but 0021 declares
-- `public.locations.geom` as a bare `geography(Point, 4326)`. That name
-- resolves only when the migrating session's `search_path` includes
-- `extensions`. The local stack always has it; on the hosted dev push of
-- 21 Dec 2026, `supabase db push` stopped at 0021 until the role setting was
-- confirmed. 0021 is on origin/main and is not edited (forward-only).
--
-- What this migration can and cannot do. A later migration cannot change how
-- 0021 resolves its names on a fresh project: 0021 runs first. That is closed
-- by the runbook precondition (`docs/phase-0-execution-checklist.md`): the
-- `search_path` of the role that runs `db push` must include `extensions`
-- before the push starts. What a migration CAN do is refuse to let a project
-- carry on in the wrong state, where the push did get through but resolved to
-- something other than `extensions` - PostGIS pre-installed into `public` (so
-- 0001's `if not exists` was a no-op), or a second `geography` type shadowing
-- it. Both would pass every later migration silently.
--
-- The column is not re-declared. A column stores its type by OID, not by
-- name, so `alter column geom type extensions.geography(Point, 4326)` would
-- change nothing on a correct project, and would only rebuild the GiST index
-- and take an ACCESS EXCLUSIVE lock to do it. The check below proves the same
-- thing without either.
--
-- Rule from here on: a migration names PostGIS types and functions with the
-- `extensions.` prefix (`extensions.geography`, `extensions.st_makepoint`),
-- as the API already does under `api_user`'s empty `search_path`.

do $$
declare
  v_schema text;
  v_bad    text;
begin
  select n.nspname into v_schema
    from pg_extension e
    join pg_namespace n on n.oid = e.extnamespace
   where e.extname = 'postgis';

  if v_schema is null then
    raise exception 'A33: postgis is not installed';
  end if;
  if v_schema <> 'extensions' then
    raise exception 'A33: postgis is installed in schema %, expected extensions', v_schema;
  end if;

  -- Every column in the application schemas whose type is a PostGIS type must
  -- resolve to the extension's own types in `extensions`.
  select string_agg(format('%s.%s (%s.%s)', c.relnamespace::regnamespace, a.attname,
                           t.typnamespace::regnamespace, t.typname), ', ')
    into v_bad
    from pg_attribute a
    join pg_class c on c.oid = a.attrelid
    join pg_type  t on t.oid = a.atttypid
   where c.relnamespace in ('public'::regnamespace, 'app'::regnamespace, 'audit'::regnamespace)
     and c.relkind in ('r', 'p')
     and a.attnum > 0 and not a.attisdropped
     and t.typname in ('geography', 'geometry', 'box2d', 'box3d')
     and t.typnamespace <> 'extensions'::regnamespace;

  if v_bad is not null then
    raise exception 'A33: PostGIS-typed columns resolve outside extensions: %', v_bad;
  end if;
end $$;
