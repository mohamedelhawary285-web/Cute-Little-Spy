-- pgTAP: what erasure must reach beyond the profile and the account —
-- spec 001 FR-044, FR-045a; the two gaps PR #3's review found in 0050.
--
-- 1. THE ADDRESS IN INVITATIONS. `public.invitations.email` is immutable to
--    clients and readable by a tenant's Owners and Admins, and every accepted
--    invitation's `invitation.accepted` audit row names the erased actor and
--    the invitation id. Left alone, an Admin joins the two and reads the
--    erased person's real address back (FR-044). Erasure rewrites it to the
--    account's placeholder and revokes any invitation still pending.
--
-- 2. THE TOKEN WINDOW. Banning the account and deleting its sessions stops
--    sign-in and refresh, but an access token issued before the erasure stays
--    valid until it expires (one hour here), and the memberships are kept for
--    the audit trail. Unless the membership helpers know about erasure, that
--    token keeps every role it had. FR-045a says the account is DISABLED, so
--    an erased caller must be nobody on the very next request.
--
-- `tests.authenticate_as` resolves its user by email, which erasure changes,
-- so the erased person's still-valid token is reproduced here by setting the
-- same claims directly.

begin;
select plan(16);

select tests.create_tenant('er-acme', 'active') as t \gset
select tests.create_tenant('er-globex', 'active') as t2 \gset
select tests.create_user('boss@er.example') as boss \gset
select tests.create_user('pat@er.example') as pat \gset
select tests.create_user('kim@er.example') as kim \gset
select tests.join(:'t', :'boss', 'owner');
select tests.join(:'t', :'kim', 'analyst');
select tests.join(:'t2', :'boss', 'owner');

-- pat joins acme by accepting an invitation, and has a second one pending in
-- globex.
insert into public.invitations (tenant_id, email, role, token_hash, expires_at)
  values (:'t', 'pat@er.example', 'admin', sha256('pat-acme'::bytea), now() + interval '1 day')
  returning id as inv_acme \gset
insert into public.invitations (tenant_id, email, role, token_hash, expires_at)
  values (:'t2', 'pat@er.example', 'viewer', sha256('pat-globex'::bytea), now() + interval '1 day')
  returning id as inv_globex \gset
select tests.authenticate_as('pat@er.example');
select app.accept_invitation(sha256('pat-acme'::bytea));

-- 1. control: before erasure pat is an Admin of acme
select ok(app.has_role(:'t', array['admin']::app.member_role[]), 'before erasure: pat is an Admin of acme');

select tests.act_as_operator();
select app.erase_person(:'pat');
select email::text as placeholder from auth.users where id = :'pat' \gset

-- 2-6. the address is gone from every invitation, linked or pending
select is((select count(*) from public.invitations where lower(email) = 'pat@er.example'), 0::bigint,
  'no invitation still holds the erased address');
select is((select email from public.invitations where id = :'inv_acme'),
  :'placeholder',
  'the accepted invitation holds the account''s placeholder');
select ok((select email like '%.invalid' from public.invitations where id = :'inv_globex'),
  'the pending invitation holds the placeholder too');
select isnt((select revoked_at from public.invitations where id = :'inv_globex'), null,
  'and the pending invitation is revoked');
select is((select accepted_at is not null from public.invitations where id = :'inv_acme'), true,
  'the accepted invitation keeps its history');

-- 7. the Admin join the review described now yields no address
select tests.authenticate_as('boss@er.example');
select is(
  (select array_agg(i.email::text) from public.audit_log a
     join public.invitations i on i.id = a.entity_id
    where a.tenant_id = :'t' and a.action = 'invitation.accepted' and a.actor_id = :'pat'),
  array[:'placeholder'],
  'an Owner joining audit_log to invitations reads only the placeholder');

-- 8-14. pat's pre-erasure token: same claims, no longer anybody
select tests.act_as_operator();
select set_config('request.jwt.claims',
  json_build_object('sub', :'pat', 'email', 'pat@er.example', 'role', 'authenticated', 'aal', 'aal1')::text,
  true);
select set_config('role', 'authenticated', true);
select is(app.current_uid(), null::uuid, 'an erased caller has no current uid');
select ok(not app.has_membership(:'t'), 'has_membership is false for the erased caller');
select ok(not app.is_member(:'t'), 'is_member is false for the erased caller');
select ok(not app.has_role(:'t', array['owner','admin','analyst','field_supervisor','viewer']::app.member_role[]),
  'has_role is false for every role');
select is((select count(*) from public.memberships where tenant_id = :'t'), 0::bigint,
  'the erased caller reads no membership, not even their own');
select is((select count(*) from public.invitations where tenant_id = :'t'), 0::bigint,
  'nor the invitations they could read as an Admin');
select throws_ok(
  format($$insert into public.regions (tenant_id, name_en, name_ar, country) values (%L, 'X', 'س', 'SA')$$, :'t'),
  '42501'::char(5), NULL::text, 'and cannot write as the Admin they were'::text);

-- 15-16. the memberships are kept for the audit trail, and others are unaffected
select tests.act_as_operator();
select is((select role::text from public.memberships where tenant_id = :'t' and user_id = :'pat'), 'admin',
  'the membership row itself is retained');
select tests.authenticate_as('kim@er.example');
select ok(app.has_role(:'t', array['analyst']::app.member_role[]), 'another member keeps their role');

select * from finish();
rollback;
