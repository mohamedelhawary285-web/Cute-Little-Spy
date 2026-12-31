-- pgTAP: the invitation workflow of spec 002 (T036; data-model.md "Invitation",
-- contracts/sql-interface.md; migration 0069).
--
-- Three things here fail quietly if they are wrong:
--   * the trigger runs BEFORE the row-level policy, so it must refuse a caller
--     who may not invite. Otherwise "already a member" tells an outsider who
--     belongs to another tenant;
--   * an expired invitation must stop blocking its address (R7);
--   * the hourly email limit is counted per tenant, resends included.

begin;
select plan(89);

select tests.create_user('owner@w.example')    as owner_id   \gset
select tests.create_user('admin@w.example')    as admin_id   \gset
select tests.create_user('analyst@w.example')  as analyst_id \gset
select tests.create_user('viewer@w.example')   as viewer_id  \gset
select tests.create_user('field@w.example')    as field_id   \gset
select tests.create_user('Mixed@W.example')    as mixed_id   \gset
select tests.create_user('left@w.example')     as left_id    \gset
select tests.create_user('other@w.example')    as other_id   \gset
select tests.create_user('operator@w.example') as op_id      \gset
select tests.create_tenant('w-one', 'active')  as one        \gset
select tests.create_tenant('w-two', 'active')  as two        \gset
select tests.join(:'one', :'owner_id', 'owner');
select tests.join(:'one', :'admin_id', 'admin');
select tests.join(:'one', :'analyst_id', 'analyst');
select tests.join(:'one', :'viewer_id', 'viewer');
select tests.join(:'one', :'field_id', 'field_supervisor');
select tests.join(:'one', :'mixed_id', 'viewer');
select tests.join(:'two', :'other_id', 'owner');
insert into public.platform_admins (user_id) values (:'op_id');
insert into public.regions (tenant_id, name_en, name_ar, country)
  values (:'one', 'One', 'واحد', 'SA') returning id as reg_one \gset
insert into public.regions (tenant_id, name_en, name_ar, country)
  values (:'two', 'Two', 'اثنان', 'SA') returning id as reg_two \gset

-- Inserts as whoever is signed in, and says how it ended.
create function pg_temp.invite(p_tenant uuid, p_email text, p_role text default 'viewer',
                               p_regions jsonb default '[]') returns text
language plpgsql as $f$
begin
  insert into public.invitations (tenant_id, email, role, token_hash, pending_assignments, expires_at)
    values (p_tenant, p_email, p_role::app.member_role,
            sha256(gen_random_uuid()::text::bytea), p_regions, now() + interval '7 days');
  return 'ok';
exception when others then
  return sqlstate;
end $f$;
create function pg_temp.attempt(p_sql text) returns text
language plpgsql as $f$
declare v_n bigint;
begin
  execute p_sql;
  get diagnostics v_n = row_count;
  return v_n::text;
exception when others then
  return sqlstate;
end $f$;
create function pg_temp.send_wait_as(p_email text, p_tenant uuid) returns text
language plpgsql as $f$
begin
  perform tests.authenticate_as(p_email);
  return pg_temp.attempt(format('select app.invitation_send_wait(%L)', p_tenant));
end $f$;
create function pg_temp.plan_for(variadic p_ids uuid[]) returns jsonb
language sql as $f$
  select jsonb_agg(jsonb_build_object('scope_type', 'region', 'region_id', i, 'can_submit', true))
    from unnest(p_ids) i
$f$;

-- ---------------------------------------------------------------------------
-- the new columns
-- ---------------------------------------------------------------------------
select col_type_is('public', 'invitations', 'locale', 'text', 'locale is text');
select col_not_null('public', 'invitations', 'locale', 'locale is required');
select col_default_is('public', 'invitations', 'locale', 'en', 'locale starts as en');
select col_type_is('public', 'invitations', 'email_status', 'text', 'email_status is text');
select col_not_null('public', 'invitations', 'email_status', 'email_status is required');
select col_default_is('public', 'invitations', 'email_status', 'sending', 'a new invitation is sending');
select col_type_is('public', 'invitations', 'email_status_at', 'timestamp with time zone',
  'email_status_at is a time');
select col_not_null('public', 'invitations', 'email_status_at', 'email_status_at is required');
select col_default_is('public', 'invitations', 'email_status_at', 'now()', 'email_status_at starts now');
select col_type_is('public', 'invitations', 'expired_at', 'timestamp with time zone', 'expired_at is a time');
select col_is_null('public', 'invitations', 'expired_at', 'expired_at may be empty');
select col_type_is('public', 'invitations', 'skipped_regions', 'smallint', 'skipped_regions is a small number');
select col_not_null('public', 'invitations', 'skipped_regions', 'skipped_regions is required');
select col_default_is('public', 'invitations', 'skipped_regions', '0', 'no region is skipped at first');
select col_type_is('public', 'invitations', 'email_erased_at', 'timestamp with time zone',
  'email_erased_at is a time');
select col_is_null('public', 'invitations', 'email_erased_at', 'email_erased_at may be empty');
-- Rows that were there before the migration read this value: no email was ever
-- sent for them. The catalogue is the only trace a fresh database keeps of it.
select is((select attmissingval::text from pg_attribute
            where attrelid = 'public.invitations'::regclass and attname = 'email_status'),
  '{failed}', 'an invitation older than the migration reads as failed');

-- ---------------------------------------------------------------------------
-- the rules of each value
-- ---------------------------------------------------------------------------
insert into public.invitations (tenant_id, email, role, token_hash, expires_at)
  values (:'one', 'rules@w.example', 'viewer', sha256('570-rules'::bytea), now() + interval '7 days')
  returning id as rules \gset
select is(pg_temp.attempt(format('update public.invitations set %s where id = %L', v.change, :'rules')),
          v.outcome, v.about)
  from (values
    ($$locale = 'ar'$$, '1', 'Arabic is a language of the email'),
    ($$locale = 'fr'$$, '23514', 'another language is refused'),
    ($$email_status = 'sent'$$, '1', 'sent is a status'),
    ($$email_status = 'bounced'$$, '23514', 'another email status is refused'),
    ($$expired_at = expires_at - interval '1 second'$$, '23514', 'expired_at is never before expires_at'),
    ($$expired_at = expires_at$$, '1', 'expired_at may be the moment it expires'),
    ($$skipped_regions = 1$$, '23514', 'no region is skipped before acceptance'),
    ($$skipped_regions = 100, accepted_at = now()$$, '1', '100 regions may be skipped on acceptance'),
    ($$skipped_regions = 101$$, '23514', 'more than 100 is refused'),
    ($$skipped_regions = -1$$, '23514', 'fewer than none is refused'),
    ($$email_erased_at = now()$$, '23514', 'an accepted invitation is never marked as erased'),
    ($$email = repeat('a', 311) || '@w.example'$$, '23514', 'an address over 320 characters is refused')
  ) v(change, outcome, about);
delete from public.invitations where id = :'rules';

-- ---------------------------------------------------------------------------
-- what a client may read and write
-- ---------------------------------------------------------------------------
select is((select count(*)::int from unnest(array['locale', 'email_status', 'email_status_at',
             'expired_at', 'skipped_regions', 'email_erased_at']) c
            where has_column_privilege('authenticated', 'public.invitations', c, 'select')),
  6, 'a client may read all six new columns');
select is((select array_agg(c order by c) from unnest(array['locale', 'email_status', 'email_status_at',
             'expired_at', 'skipped_regions', 'email_erased_at', 'created_at', 'accepted_at']) c
            where has_column_privilege('authenticated', 'public.invitations', c, 'insert')),
  array['locale'], 'of these, a client may set only the language');
select is((select array_agg(a.attname::text order by a.attname::text) from pg_attribute a
            where a.attrelid = 'public.invitations'::regclass and a.attnum > 0 and not a.attisdropped
              and has_column_privilege('authenticated', 'public.invitations', a.attname::text, 'update')),
  array['email_status', 'email_status_at', 'revoked_at', 'superseded_by', 'updated_at'],
  'a client may change the email status, revoke and replace, and nothing else');
select is((select count(*)::int from pg_attribute a
            where a.attrelid = 'public.invitations'::regclass and a.attnum > 0 and not a.attisdropped
              and (has_column_privilege('anon', 'public.invitations', a.attname::text, 'select')
                   or has_column_privilege('anon', 'public.invitations', a.attname::text, 'insert')
                   or has_column_privilege('anon', 'public.invitations', a.attname::text, 'update'))),
  0, 'a visitor has no rights on invitations');
select ok(not has_column_privilege('authenticated', 'public.invitations', 'token_hash', 'select'),
  'the hash of the link secret stays unreadable');

-- ---------------------------------------------------------------------------
-- who the trigger answers. It runs before the policy, so an outsider
-- must get the same 42501 whatever the address or the region is.
-- ---------------------------------------------------------------------------
select tests.authenticate_as('other@w.example');
select is(pg_temp.invite(:'one', 'viewer@w.example'), '42501',
  'another tenant''s Owner cannot learn that an address is a member');
select is(pg_temp.invite(:'one', 'nobody@w.example'), '42501',
  'and gets the same answer for an address that is not');
select is(pg_temp.invite(:'one', 'nobody@w.example', 'field_supervisor', pg_temp.plan_for(:'reg_two')),
  '42501', 'nor can they learn which regions are the tenant''s');
select tests.authenticate_as('analyst@w.example');
select is(pg_temp.invite(:'one', 'viewer@w.example'), '42501', 'an Analyst cannot invite');
select tests.authenticate_as('viewer@w.example');
select is(pg_temp.invite(:'one', 'viewer@w.example'), '42501', 'a Viewer cannot invite');
select tests.authenticate_as('field@w.example');
select is(pg_temp.invite(:'one', 'viewer@w.example'), '42501', 'a Field Supervisor cannot invite');
select tests.assume_authenticated_without_identity();
select is(pg_temp.invite(:'one', 'viewer@w.example'), '42501', 'a caller without an identity cannot invite');
select tests.authenticate_as('operator@w.example');
select is(pg_temp.invite(:'two', 'first-owner@w.example', 'owner'), 'ok',
  'a platform operator still invites a tenant''s Owner');
-- 0052: an erased caller is nobody, although the operator's row is kept.
select tests.act_as_operator();
select tests.create_user('gone@w.example') as gone_id \gset
insert into public.platform_admins (user_id) values (:'gone_id');
select app.erase_person(:'gone_id');
select set_config('request.jwt.claims', json_build_object('sub', :'gone_id', 'role', 'authenticated')::text, true);
select set_config('role', 'authenticated', true);
select is(pg_temp.invite(:'two', 'viewer@w.example', 'owner'), '42501', 'an erased operator cannot invite');
select tests.authenticate_as('admin@w.example');
select is(pg_temp.invite(:'one', 'boss@w.example', 'owner'), '42501', 'an Admin cannot invite an Owner');
select is(pg_temp.invite(:'one', 'peer@w.example', 'admin'), 'ok', 'an Admin invites an Admin');
select tests.authenticate_as('owner@w.example');
select is(pg_temp.invite(:'one', 'boss@w.example', 'owner'), 'ok', 'an Owner invites an Owner');

-- ---------------------------------------------------------------------------
-- a current member is not invited (P0026)
-- ---------------------------------------------------------------------------
select tests.authenticate_as('admin@w.example');
select is(pg_temp.invite(:'one', 'viewer@w.example'), 'P0026', 'a member is not invited again');
select is(pg_temp.invite(:'one', 'mixed@w.example'), 'P0026',
  'not even when the account was written with capitals');
select is(pg_temp.invite(:'one', 'other@w.example'), 'ok', 'a member of another tenant may be invited');
select is(pg_temp.invite(:'one', 'left@w.example'), 'ok', 'an account without a membership may be invited');
select is(pg_temp.invite(:'one', 'left@w.example'), '23505', 'a second live invitation is refused');

-- ---------------------------------------------------------------------------
-- planned regions (P0027)
-- ---------------------------------------------------------------------------
select is(pg_temp.invite(:'one', 'r1@w.example', 'field_supervisor', pg_temp.plan_for(:'reg_one')), 'ok',
  'a Field Supervisor may have planned regions');
select is(pg_temp.invite(:'one', 'r2@w.example', 'field_supervisor'), 'ok', 'or none yet');
select is(pg_temp.invite(:'one', 'r3@w.example', 'analyst', pg_temp.plan_for(:'reg_one')), 'P0027',
  'another role may not');
select is(pg_temp.invite(:'one', 'r3@w.example', 'field_supervisor', pg_temp.plan_for(:'reg_two')), 'P0027',
  'another tenant''s region is refused');
select is(pg_temp.invite(:'one', 'r3@w.example', 'field_supervisor', pg_temp.plan_for(gen_random_uuid())),
  'P0027', 'a region that does not exist gets the same answer');
select is(pg_temp.invite(:'one', 'r3@w.example', 'field_supervisor',
                         pg_temp.plan_for(:'reg_one', :'reg_two')), 'P0027',
  'one wrong region refuses them all');
select is(pg_temp.invite(:'one', 'r3@w.example', 'field_supervisor',
                         pg_temp.plan_for(:'reg_one', :'reg_one')), 'P0027', 'a region is planned once');
select is(pg_temp.invite(:'one', 'r3@w.example', 'field_supervisor', '[{"scope_type":"region"}]'), 'P0027',
  'an entry without a region is refused');
select is(pg_temp.invite(:'one', 'r3@w.example', 'field_supervisor',
                         '[{"scope_type":"region","region_id":"x"}]'), 'P0027',
  'an entry that is not an id is refused, not a fault');
select is(pg_temp.invite(:'one', 'r3@w.example', 'field_supervisor',
            jsonb_build_array(jsonb_build_object('scope_type', 'location', 'region_id', :'reg_one'))),
  'P0027', 'a single store cannot be planned yet');
-- Accepting turns each entry into an assignment, so nothing else may be saved.
select is(pg_temp.invite(:'one', v.address, 'field_supervisor',
            jsonb_build_array((pg_temp.plan_for(:'reg_one') -> 0) || v.extra)), v.outcome, v.about)
  from (values
    ('r3@w.example', '{"can_submit": "banana"}'::jsonb, 'P0027', 'can_submit is true or false'),
    ('r3@w.example', '{"can_submit": null}', 'P0027', 'and not empty'),
    ('r3@w.example', '{"junk": 1}', 'P0027', 'an unknown key is refused'),
    ('r3@w.example', '{"location_id": "x"}', 'P0027', 'a store beside the region is refused'),
    ('r4@w.example', '{"location_id": null}', 'ok', 'an empty store is not')
  ) v(address, extra, outcome, about);
select tests.act_as_operator();
insert into public.regions (tenant_id, name_en, name_ar, country)
  select :'one', 'Many ' || g, 'كثير ' || g, 'SA' from generate_series(1, 101) g;
select is(pg_temp.invite(:'one', 'r3@w.example', 'field_supervisor',
            (select pg_temp.plan_for(variadic array_agg(id)) from public.regions
              where tenant_id = :'one' and name_en like 'Many %')), '23514',
  'more than 100 planned regions are refused');

-- ---------------------------------------------------------------------------
-- an expired invitation stops blocking its address (R7)
-- ---------------------------------------------------------------------------
insert into public.invitations (tenant_id, email, role, token_hash, created_at, expires_at)
  values (:'one', 'late@w.example', 'viewer', sha256('570-a'::bytea), now() - interval '8 days', now() - interval '1 day'),
         (:'two', 'late@w.example', 'viewer', sha256('570-b'::bytea), now() - interval '8 days', now() - interval '1 day'),
         (:'one', 'late2@w.example', 'viewer', sha256('570-c'::bytea), now() - interval '8 days', now() - interval '1 day');
select tests.authenticate_as('admin@w.example');
select is(pg_temp.invite(:'one', 'late@w.example'), 'ok', 'an address with an expired invitation is invited again');
select is(pg_temp.invite(:'one', 'late@w.example'), '23505', 'and the new one blocks as usual');
select tests.act_as_operator();
select ok((select expired_at >= expires_at from public.invitations where token_hash = sha256('570-a'::bytea)),
  'the expired one is stamped');
select is((select expired_at from public.invitations where token_hash = sha256('570-b'::bytea)), null,
  'the same address in another tenant is left alone');
select is((select expired_at from public.invitations where token_hash = sha256('570-c'::bytea)), null,
  'another address is left alone');
select ok((select indisunique and pg_get_expr(indpred, indrelid) like '%expired_at IS NULL%'
             from pg_index where indexrelid = 'public.invitations_one_live_per_email'::regclass),
  'the unique index leaves expired rows out');

-- ---------------------------------------------------------------------------
-- sending again: revoke, insert, then point the old row at the new one
-- ---------------------------------------------------------------------------
select tests.authenticate_as('admin@w.example');
select id as old_id from public.invitations where tenant_id = :'one' and email = 'left@w.example' \gset
select is(pg_temp.attempt(format('update public.invitations set revoked_at = now() where id = %L', :'old_id')),
  '1', 'first the old invitation is revoked');
select is(pg_temp.invite(:'one', 'left@w.example'), 'ok', 'then the new one fits');
select id as new_id from public.invitations
  where tenant_id = :'one' and email = 'left@w.example' and revoked_at is null \gset
select is(pg_temp.attempt(format('update public.invitations set superseded_by = %L where id = %L',
                                 :'new_id', :'old_id')), '1', 'last, the old one names its replacement');
select is(pg_temp.attempt(format($$update public.invitations set email_status = 'sent',
                                     email_status_at = now() where id = %L$$, :'new_id')),
  '1', 'an Admin''s session records that the email was sent');

-- ---------------------------------------------------------------------------
-- another tenant's invitations
-- ---------------------------------------------------------------------------
select tests.authenticate_as('other@w.example');
select is((select count(*)::int from public.invitations where tenant_id = :'one'), 0,
  'another tenant''s Owner reads none of them');
select is(pg_temp.attempt(format($$update public.invitations set email_status = 'failed' where id = %L$$,
                                 :'new_id')), '0', 'and changes none of them');

-- ---------------------------------------------------------------------------
-- invitation_send_wait: 50 emails an hour for each tenant (FR-022)
-- ---------------------------------------------------------------------------
select ok(has_function_privilege('authenticated', 'app.invitation_send_wait(uuid,integer)', 'execute')
      and not has_function_privilege('anon', 'app.invitation_send_wait(uuid,integer)', 'execute'),
  'only a signed-in session may ask');
select tests.act_as_operator();
select tests.create_user('sender@w.example') as sender_id \gset
select tests.create_tenant('w-busy', 'active') as busy \gset
select tests.join(:'busy', :'sender_id', 'admin');
insert into public.invitations (tenant_id, email, role, token_hash, created_at, expires_at)
  select :'busy', 'busy' || g || '@w.example', 'viewer', sha256(('570-busy' || g)::bytea),
         now() - v.age, now() + interval '1 day'
    from generate_series(1, 50) g
   cross join lateral (select case g when 1 then interval '61 minutes'
                                     when 2 then interval '50 minutes'
                                     when 3 then interval '40 minutes'
                                     else interval '1 minute' end) v(age);
select tests.authenticate_as('sender@w.example');
select is(app.invitation_send_wait(:'busy'), 0, '49 in the last hour: the 50th may go');
select tests.act_as_operator();
insert into public.invitations (tenant_id, email, role, token_hash, expires_at)
  values (:'busy', 'busy51@w.example', 'viewer', sha256('570-busy51'::bytea), now() + interval '1 day');
select tests.authenticate_as('sender@w.example');
select ok(app.invitation_send_wait(:'busy') between 540 and 600,
  '50 in the last hour: wait until the oldest is an hour old');
select ok(app.invitation_send_wait(:'busy', 49) between 1140 and 1200,
  'a lower limit waits for the next one too');
select is(pg_temp.attempt(format('select app.invitation_send_wait(%L)', :'one')), '42501',
  'an Admin cannot ask about another tenant');
select tests.authenticate_as('owner@w.example');
select is(app.invitation_send_wait(:'one'), 0, 'another tenant''s emails do not count');
select is(pg_temp.attempt(format('select app.invitation_send_wait(%L)', :'two')), '42501',
  'an Owner cannot ask about another tenant');
select results_eq(
  format($$select pg_temp.send_wait_as(e, %L) from unnest(array['analyst@w.example',
           'viewer@w.example', 'field@w.example', 'operator@w.example']) e$$, :'one'),
  array['42501', '42501', '42501', '42501'],
  'an Analyst, a Viewer, a Field Supervisor and an operator cannot ask');
select tests.assume_authenticated_without_identity();
select is(pg_temp.attempt(format('select app.invitation_send_wait(%L)', :'one')), '42501',
  'nor can a caller without an identity');
select tests.act_as_operator();
select ok((select bool_and(p.prosecdef and p.proconfig @> array['search_path=""'])
             from pg_proc p where p.oid in ('app.invitation_send_wait(uuid,integer)'::regprocedure,
                                            'app.tg_invitations_before_insert()'::regprocedure)),
  'both functions fix their search path');

select * from finish();
rollback;
