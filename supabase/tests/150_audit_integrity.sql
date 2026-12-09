-- pgTAP: the audit trail cannot be written by somebody it does not belong to —
-- FR-039, FR-040, FR-041, FR-042.
--
-- `audit.write` is SECURITY DEFINER, granted to `authenticated` (the contract
-- fixes both), and takes the tenant and the actor as arguments. That
-- combination is what these assertions exist for: with no guard inside the
-- function, any authenticated caller could insert a row into any tenant's
-- audit trail attributed to any person, and because the table is append-only
-- the forged row could never afterwards be removed.
--
-- The grants cannot express this. Only the function body can, so only a
-- behavioural test can check it.

begin;
select plan(7);

select tests.create_user('member@aud.example')  as member  \gset
select tests.create_user('bystander@aud.example') as bystander \gset
select tests.create_tenant('aud-mine',  'active') as mine  \gset
select tests.create_tenant('aud-theirs','active') as theirs \gset
select tests.join(:'mine',   :'member',    'owner');
select tests.join(:'theirs', :'bystander', 'owner');

select tests.authenticate_as('member@aud.example');

-- ---------------------------------------------------------------------------
-- 1-2. the legitimate path still works, and attributes the row to the caller
-- ---------------------------------------------------------------------------
select lives_ok(
  format('select audit.write(%L, ''tenant.updated'', ''tenant'')', :'mine'),
  'a member can record an action in their own tenant');

select is((select actor_id from public.audit_log
            where tenant_id = :'mine' order by id desc limit 1),
          :'member'::uuid,
          'the row is attributed to the caller');

-- ---------------------------------------------------------------------------
-- 3. not another tenant's trail
-- ---------------------------------------------------------------------------
select throws_ok(
  format('select audit.write(%L, ''tenant.updated'', ''tenant'')', :'theirs'),
  '42501'::char(5), NULL::text,
  'a non-member cannot write into another tenant''s audit trail'::text);

-- ---------------------------------------------------------------------------
-- 4. and not in somebody else's name
-- ---------------------------------------------------------------------------
-- The actor argument is accepted and ignored for an end user, rather than
-- refused, because the same argument is how a background job legitimately
-- records an action taken on behalf of a person who is not the caller.
select audit.write(:'mine', 'tenant.updated', 'tenant', null, '{}'::jsonb,
                   'user', :'bystander') as forged_id \gset
-- The exact id this call returned, not "the newest row for the tenant": if the
-- write had somehow inserted nothing, the newest-row query would match the FIRST
-- write and this assertion would pass for the wrong reason.
select is((select actor_id from public.audit_log where id = :'forged_id'),
          :'member'::uuid,
          'an actor named by an end user is ignored, not honoured');

-- ---------------------------------------------------------------------------
-- 4b. and not the writer type either
-- ---------------------------------------------------------------------------
-- `actor_type` 'service'/'system' name machine writers. A member forging a
-- 'system' row would plant machine-attributed provenance in an append-only
-- trail, so for an end user the type is forced to 'user' — the same
-- "the arguments stop being theirs to choose" rule as the tenant and actor.
select audit.write(:'mine', 'tenant.updated', 'tenant', null, '{}'::jsonb,
                   'system') as typed_id \gset
select is((select actor_type::text from public.audit_log where id = :'typed_id'),
          'user',
          'a member cannot record a row typed as a machine writer');

-- ---------------------------------------------------------------------------
-- 5-6. the two operator-only writers are out of an end user's reach
-- ---------------------------------------------------------------------------
-- `platform_audit_log` and `security_events` record operator actions and
-- refusals. Both are readable only by a platform admin, and the person named in
-- a security event cannot see or contest it — so a caller able to forge one
-- could plant evidence against somebody with no way for them to know.
select throws_ok(
  $$select audit.write_platform('platform_admin.bootstrapped', 'platform_admin')$$,
  '42501'::char(5), NULL::text,
  'audit.write_platform is not callable by an end user'::text);

select throws_ok(
  $$select audit.write_security_event(null::uuid, null::uuid, 'out_of_scope', '/x', 'GET')$$,
  '42501'::char(5), NULL::text,
  'audit.write_security_event is not callable by an end user'::text);

select * from finish();
rollback;
