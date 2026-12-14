-- pgTAP: platform status and tenant membership exclude each other, and
-- platform status reads no business data — spec 001 T061, FR-024, FR-027.
--
-- `120_memberships.sql` holds the two direct mirror cases (a membership for a
-- platform admin, platform status for a member). This file adds the path that
-- bypasses every policy — `app.accept_invitation`, which is security definer —
-- and the read half: what a platform admin with no membership can see.

begin;
select plan(8);

select tests.create_user('pa@pax.example') as pa \gset
select tests.create_user('mem@pax.example') as mem \gset
select tests.create_tenant('pax-acme', 'active') as t \gset
select tests.join(:'t', :'mem', 'viewer');
select tests.populate_tenant(:'t');
insert into public.platform_admins (user_id) values (:'pa');

-- 1-2. the invitation path: security definer, so no policy stands in the way.
-- The P0005 must come from the membership trigger itself.
insert into public.invitations (tenant_id, email, role, token_hash, expires_at)
  values (:'t', 'pa@pax.example', 'viewer', sha256('pa-token'::bytea), now() + interval '1 day');
select tests.authenticate_as('pa@pax.example');
select throws_ok(
  format('select app.accept_invitation(%L::bytea)', sha256('pa-token'::bytea)),
  'P0005'::char(5), NULL::text,
  'a platform admin cannot gain a membership by accepting an invitation'::text);
select tests.act_as_operator();
select is((select count(*) from public.memberships where tenant_id = :'t' and user_id = :'pa'),
  0::bigint, 'and no membership row was created');

-- 3-4. the mirror, both ways, on the direct paths
select throws_ok(
  format('insert into public.memberships (tenant_id, user_id, role) values (%L, %L, %L)',
         :'t', :'pa', 'owner'),
  'P0005'::char(5), NULL::text,
  'a platform admin cannot be given a membership directly'::text);
select throws_ok(
  format('insert into public.platform_admins (user_id) values (%L)', :'mem'),
  'P0005'::char(5), NULL::text,
  'a tenant member cannot be made a platform admin'::text);

-- 5-8. FR-027: platform status reads no business data.
--
-- Business data is the market-data, review and analysis tables. Five
-- foundation tables are readable by a platform admin BY DESIGN — data-model
-- §4.3 (memberships), §4.5 (invitations), §4.6 (regions), §4.7
-- (user_assignments) and §4.8 (audit_log) each name `or platform admin` in
-- their select policy. contracts/http-api.md §3 shows "—" for regions,
-- assignments and the audit log, so the two binding documents disagree; that
-- conflict is recorded in docs/open-items.md for a ruling, and this file pins
-- the data-model's behaviour exactly so a change in either direction is seen.
select tests.authenticate_as('pa@pax.example');
select is(app.is_platform_admin(), true, 'running as the platform admin');
select is(
  (select coalesce(array_agg(split_part(o, ' -> ', 1) order by o), '{}')
     from unnest(tests.cross_tenant_offenders(:'t', 'select')) o),
  array['audit_log', 'invitations', 'memberships', 'regions', 'user_assignments']::text[],
  'a platform admin reads exactly the five documented foundation tables, and no business table');
select is((select status::text from public.tenants where id = :'t'), 'active',
  'a platform admin can read the tenant row (lifecycle)');
select is(tests.cross_tenant_offenders(:'t', 'insert'), '{}'::text[],
  'a platform admin can file no row into any tenant-owned table');

select * from finish();
rollback;
