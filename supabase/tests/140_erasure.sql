-- pgTAP: erasure pseudonymises a person without touching the audit trail —
-- spec 001 T077, FR-043, FR-044, FR-045, FR-045a.
--
-- `110_profiles.sql` covers who may call `app.erase_person`. This file is what
-- an erasure does: every audit row stays byte-identical, two erased people
-- stay two actors, the account survives but is disabled and can receive no
-- mail, and the account cannot be deleted out from under the audit rows.

begin;
select plan(13);

select tests.create_user('pat@er.example') as pat \gset
select tests.create_user('sam@er.example') as sam \gset
select tests.create_tenant('er-acme', 'active') as t \gset
select tests.join(:'t', :'pat', 'owner');
select tests.join(:'t', :'sam', 'admin');

-- Each of them takes an audited action in the tenant.
select tests.authenticate_as('pat@er.example');
select audit.write(:'t', 'tenant.suspended', 'tenant', :'t');
select tests.authenticate_as('sam@er.example');
select audit.write(:'t', 'tenant.suspended', 'tenant', :'t');
select tests.act_as_operator();

-- A fingerprint of every audit row naming either of them, taken before.
select md5(string_agg(a::text, '|' order by a.id)) as audit_before
  from public.audit_log a where a.actor_id in (:'pat', :'sam') \gset

select app.erase_person(:'pat');
select app.erase_person(:'sam');

-- 1-2. FR-044: the audit trail is untouched
select is(
  (select md5(string_agg(a::text, '|' order by a.id))
     from public.audit_log a where a.actor_id in (:'pat', :'sam')),
  :'audit_before',
  'every audit row naming an erased person is byte-identical after erasure');
select is((select count(*) from public.audit_log where actor_id = :'pat'), 1::bigint,
  'the erased person''s audit row is still there, still attributed');

-- 3-4. FR-045: two erased people remain two actors
select isnt(
  (select actor_id from public.audit_log where actor_id = :'pat'),
  (select actor_id from public.audit_log where actor_id = :'sam'),
  'two erased people are still two distinct actor references');
select is((select count(distinct full_name) from public.profiles where user_id in (:'pat', :'sam')),
  1::bigint, 'both profiles now carry the same placeholder name, so only the reference tells them apart');

-- 5-6. FR-043: the profile no longer identifies them
select is((select full_name from public.profiles where user_id = :'pat'), 'Erased person',
  'the profile name is replaced');
select ok((select erased_at is not null from public.profiles where user_id = :'pat'),
  'the profile is stamped erased');

-- 7-11. FR-045a: the account is retained, DISABLED, and can receive no mail
select is((select count(*) from auth.users where id = :'pat'), 1::bigint,
  'the account is retained, never deleted');
select ok((select banned_until is not null and banned_until > now() + interval '100 years'
             from auth.users where id = :'pat'),
  'the account is disabled: it can never sign in again');
select isnt((select email from auth.users where id = :'pat'), 'pat@er.example',
  'the original email address is gone from the account');
select ok((select email like '%.invalid' from auth.users where id = :'pat'),
  'the replacement address is under .invalid (RFC 6761), so it can receive no mail');
select isnt((select email from auth.users where id = :'pat'),
            (select email from auth.users where id = :'sam'),
  'each erased account gets its own unique placeholder address');

-- 12. FR-045a: the account cannot be deleted while audit rows refer to it
-- Sam (an admin) rather than Pat: deleting Pat would cascade into the last
-- owner membership and be refused by that guard first, for another reason.
select throws_ok(
  format('delete from auth.users where id = %L', :'sam'),
  '23503'::char(5), NULL::text,
  'deleting an account that audit rows refer to fails (ON DELETE RESTRICT, D50)'::text);

-- 13. erasure is idempotent: a second call changes nothing
select app.erase_person(:'pat');
select is((select count(*) from public.platform_audit_log
            where action = 'person.erased' and entity_id = :'pat'),
  1::bigint, 'a second erasure writes no second person.erased entry');

select * from finish();
rollback;
