-- pgTAP: tenants — T013, FR-011, FR-050, and data-model section 6.

begin;
select plan(23);

select tests.create_user('owner@t1.example')    as owner_id  \gset
select tests.create_user('outsider@t2.example') as other_id  \gset
select tests.create_tenant('t-one', 'active')    as t_active  \gset
select tests.create_tenant('t-two', 'suspended') as t_susp    \gset

select tests.join(:'t_active', :'owner_id', 'owner');
select tests.join(:'t_susp',   :'owner_id', 'owner');
select tests.join(:'t_active', :'other_id', 'viewer');

select tests.authenticate_as('owner@t1.example');
select is(current_user::text, 'authenticated'::text, 'policies are engaged');

-- ---------------------------------------------------------------------------
-- 2-3. FR-011: a member of a SUSPENDED tenant can still read its status
-- ---------------------------------------------------------------------------
-- `tenants_select` uses `has_membership`, not `is_member`, precisely so the
-- suspended-tenant message can be shown at all. Using `is_member` here would
-- hide the row and leave the person facing a generic 403 with nothing to act on.
select is((select status::text from public.tenants where id = :'t_susp'),
          'suspended',
          'a member of a suspended tenant can still read its status (FR-011)');
select is((select count(*) from public.tenants where id = :'t_active'),
          1::bigint,
          'a member of an active tenant can read its row');

-- ---------------------------------------------------------------------------
-- 4-5. FR-050: tenants are created and destroyed only by the operator
-- ---------------------------------------------------------------------------
select throws_ok(
  $$insert into public.tenants (name, slug, country, base_currency)
    values ('Self Serve', 'self-serve', 'SA', 'SAR')$$,
  '42501'::char(5), NULL::text,
  'an owner cannot create a tenant'::text);

-- Refused at the privilege layer, before any policy is consulted: there is no
-- delete grant on `tenants` for `authenticated` at all. The deny policy behind
-- it is the second layer, not the first.
select throws_ok(
  format('delete from public.tenants where id = %L', :'t_active'),
  '42501'::char(5), NULL::text,
  'an owner cannot delete their own tenant'::text);
select is((select count(*) from public.tenants t where t.id = :'t_active'),
          1::bigint,
          'the tenant still exists after the attempted delete');

-- ---------------------------------------------------------------------------
-- 7-8. status is immutable through the tenant API (data-model 4.1 and 6)
-- ---------------------------------------------------------------------------
-- Suspension and reactivation move only through `/platform/*`. Two layers hold
-- here: `status` is absent from the column grant, and a column-immutability
-- trigger refuses the write even if a later migration widens that grant.
select throws_ok(
  format('update public.tenants set status = ''suspended'' where id = %L', :'t_active'),
  '42501'::char(5), NULL::text,
  'an owner cannot suspend their own tenant'::text);

-- A settings column on the same table is writable, so the refusal above is about
-- `status` and not about the update policy denying everything.
select lives_ok(
  format('update public.tenants set ai_external_allowed = false where id = %L', :'t_active'),
  'an owner can change a tenant setting that is theirs to change');

-- ---------------------------------------------------------------------------
-- 9. a viewer cannot change tenant settings
-- ---------------------------------------------------------------------------
select tests.authenticate_as('outsider@t2.example');
select lives_ok(
  format('update public.tenants set ai_external_allowed = true where id = %L', :'t_active'),
  'a viewer''s update matches no row rather than raising');
-- `lives_ok` only proves nothing was raised; the row having been filtered out by
-- the update policy is the actual claim. The owner set this to false just above,
-- and the viewer can still read the row (`has_membership`), so this confirms the
-- attempted `= true` touched nothing.
select is((select ai_external_allowed from public.tenants where id = :'t_active'),
          false,
          'and the setting is unchanged — the update matched no row');

-- ---------------------------------------------------------------------------
-- 10-13. the operator path, which the end-user guards must NOT block
-- ---------------------------------------------------------------------------
-- The three assertions above prove `status` is closed to an owner. These prove
-- it is still open to the operator, which is the half that was missing: the
-- column-immutability trigger refused every write unconditionally, so a tenant
-- could not be suspended or reactivated by anyone at all, and `tenants.status`
-- was in practice a constant.
select tests.act_as_operator();

select lives_ok(
  format('update public.tenants set status = ''suspended'' where id = %L', :'t_active'),
  'the operator path can suspend a tenant (FR-050)');
select is((select status::text from public.tenants where id = :'t_active'),
          'suspended',
          'and the tenant really is suspended — a skipped update could not pass this');
select lives_ok(
  format('update public.tenants set status = ''active'' where id = %L', :'t_active'),
  'and reactivate it, which FR-011 depends on being possible');
select is((select status::text from public.tenants where id = :'t_active'),
          'active',
          'and the tenant really is active again');

-- `created_by` has ON DELETE SET NULL, and an FK referential action is a row
-- update: it fired the same immutability trigger from inside the foreign key
-- and raised 42501, so an account that had ever created a tenant could not be
-- deleted at all.
select tests.create_user('creator@t1.example') as creator \gset
insert into public.tenants (name, slug, country, base_currency, created_by)
  values ('Created', 'created-t', 'SA', 'SAR', :'creator');
select lives_ok(
  format('delete from auth.users where id = %L', :'creator'),
  'an account that created a tenant can be deleted (created_by SET NULL runs)');
select is((select count(*) from auth.users where id = :'creator'),
          0::bigint,
          'the account is actually gone');
select is((select created_by from public.tenants where slug = 'created-t'),
          NULL::uuid,
          'and the tenant it created survives with created_by nulled');

-- FR-050 regression: audit rows must cascade with their tenant. The generic
-- append-only trigger refused the cascade's DELETE of every audit row, so once
-- a tenant had any audit history it could never be destroyed by anyone — the
-- rows cannot be removed first, because the table is append-only for every
-- caller.
select lives_ok(
  format('select audit.write(%L, ''tenant.updated'', ''tenant'')', :'t_susp'),
  'the operator records an audit row for the tenant');
select is((select count(*) from public.audit_log where tenant_id = :'t_susp'),
          1::bigint,
          'the audit row exists before the delete');

-- Deleting a tenant cascades into `memberships` and takes its last owner with
-- it, which the last-owner guard refused: the delete failed with P0001 however
-- it was attempted.
select lives_ok(
  format('delete from public.tenants where id = %L', :'t_susp'),
  'the operator path can delete a tenant despite the last-owner guard');
select is((select count(*) from public.tenants where id = :'t_susp'),
          0::bigint,
          'the tenant is actually gone, not merely un-raised');
select is((select count(*) from public.memberships where tenant_id = :'t_susp'),
          0::bigint,
          'and its memberships cascaded away with it');
select is((select count(*) from public.audit_log where tenant_id = :'t_susp'),
          0::bigint,
          'and its audit rows cascaded away with it (FR-050 destruction works)');

select * from finish();
rollback;
