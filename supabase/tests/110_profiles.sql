-- pgTAP: profiles — T014, FR-022, FR-043, FR-044, FR-045, FR-045a.

begin;
select plan(12);

-- ---------------------------------------------------------------------------
-- 1-4. FR-022: exactly one profile per account, created by the trigger
-- ---------------------------------------------------------------------------
-- `tests.create_user` inserts into `auth.users` and lets
-- `app.tg_create_profile` fill `public.profiles`, so this exercises the trigger
-- rather than working around it.
select tests.create_user('pat@example.com') as pat_id \gset

select is((select count(*) from public.profiles where user_id = :'pat_id'),
          1::bigint,
          'one profile row exists for a new account (FR-022)');
select is((select theme from public.profiles where user_id = :'pat_id'),
          'dark',
          'theme defaults to dark (D47)');
select is((select locale from public.profiles where user_id = :'pat_id'),
          'en',
          'locale defaults to en');
select ok((select erased_at is null from public.profiles where user_id = :'pat_id'),
          'a new profile is not erased');

-- ---------------------------------------------------------------------------
-- 5. an account with NO email must still get a profile
-- ---------------------------------------------------------------------------
-- `full_name` is NOT NULL with a length check and this trigger runs inside the
-- `auth.users` insert, so a null name aborts the registration itself. A phone or
-- OIDC identity arrives with no address, where `split_part(null,'@',1)` is null.
select lives_ok(
  $$insert into auth.users (id, instance_id, aud, role, email, created_at, updated_at,
                            raw_app_meta_data, raw_user_meta_data)
    values ('99999999-9999-9999-9999-999999999999',
            '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated',
            null, now(), now(), '{}'::jsonb, '{}'::jsonb)$$,
  'an account with no email address can still be created');
select is((select full_name from public.profiles
            where user_id = '99999999-9999-9999-9999-999999999999'),
          'New user',
          'and its name fell back to the placeholder (proving the row, and the fallback)');

-- ---------------------------------------------------------------------------
-- 7-9. policies: own row readable and writable, others are not
-- ---------------------------------------------------------------------------
select tests.create_user('quinn@example.com') as quinn_id \gset
select tests.create_tenant('shared', 'active') as shared   \gset
select tests.join(:'shared', :'pat_id',   'owner');
select tests.join(:'shared', :'quinn_id', 'viewer');

select tests.create_user('stranger@example.com') as stranger_id \gset

select tests.authenticate_as('pat@example.com');

select is((select count(*) from public.profiles where user_id = :'quinn_id'),
          1::bigint,
          'a profile is visible to someone sharing an active tenant');
select is((select count(*) from public.profiles where user_id = :'stranger_id'),
          0::bigint,
          'a profile is not visible to someone sharing no tenant');
select lives_ok(
  $$update public.profiles set theme = 'light' where user_id = app.current_uid()$$,
  'a person may change their own theme');
select is((select theme from public.profiles where user_id = :'pat_id'),
          'light',
          'and the change took effect');

-- ---------------------------------------------------------------------------
-- 11-12. erasure (FR-043 to FR-045)
-- ---------------------------------------------------------------------------
-- `app.erase_person` is reachable by neither `anon` nor `authenticated`: it is a
-- platform action run with the service role. A client being able to call it
-- would be a one-line way to erase anybody.
select ok(not has_function_privilege('authenticated', 'app.erase_person(uuid)', 'execute'),
          'app.erase_person is not callable by authenticated');

select tests.authenticate_as('pat@example.com');
select throws_ok(
  format('select app.erase_person(%L)', :'quinn_id'),
  '42501'::char(5), NULL::text,
  'a tenant owner cannot erase another person'::text);

select * from finish();
rollback;
