-- pgTAP: the connection role — T023, FR-052.
--
-- Four negatives, because an over-granted connection role works perfectly until
-- the day it matters. `api_user` is created by `supabase/scripts/create_api_user.sql`
-- with the password supplied at runtime, so it is absent on a fresh local stack;
-- the assertions below are skipped there rather than failed, and run in every
-- environment where the role exists.

begin;

select plan(5);

-- ---------------------------------------------------------------------------
-- 1. No application role anywhere holds superuser
-- ---------------------------------------------------------------------------
-- Checked unconditionally: it needs no `api_user` to be meaningful, and it is
-- the one that would make every other assertion here beside the point.
select is((select coalesce(string_agg(rolname, ', ' order by rolname), '')
             from pg_roles
            where rolsuper
              and rolname in ('api_user', 'anon', 'authenticated', 'service_role')),
          '',
          'no application role holds superuser');

select * from (
  select case when exists (select 1 from pg_roles where rolname = 'api_user')
              then 1 else 0 end as present
) p \gset

\if :present
  -- -------------------------------------------------------------------------
  -- 2. noinherit — the whole point of the role
  -- -------------------------------------------------------------------------
  -- `api_user` holds no privilege at all until a request runs
  -- `set local role authenticated`. With inheritance it would carry
  -- `authenticated`'s rights on every connection, including outside a
  -- transaction that set the JWT claims — so RLS would see no claims and the
  -- helpers would resolve `auth.uid()` to null while the grants still applied.
  select ok((select not rolinherit from pg_roles where rolname = 'api_user'),
            'api_user is NOINHERIT');

  -- -------------------------------------------------------------------------
  -- 3. member of authenticated, and of nothing else
  -- -------------------------------------------------------------------------
  select is((select coalesce(string_agg(g.rolname, ', ' order by g.rolname), '')
               from pg_auth_members m
               join pg_roles g on g.oid = m.roleid
               join pg_roles u on u.oid = m.member
              where u.rolname = 'api_user'),
            'authenticated',
            'api_user may assume authenticated and nothing else');

  -- -------------------------------------------------------------------------
  -- 4. never BYPASSRLS (D18)
  -- -------------------------------------------------------------------------
  select ok((select not rolbypassrls from pg_roles where rolname = 'api_user'),
            'api_user does not hold BYPASSRLS');

  -- -------------------------------------------------------------------------
  -- 5. not a superuser either
  -- -------------------------------------------------------------------------
  select ok((select not rolsuper from pg_roles where rolname = 'api_user'),
            'api_user is not a superuser');
\else
  select skip('api_user does not exist here; run supabase/scripts/create_api_user.sql', 4);
\endif

select * from finish();
rollback;
