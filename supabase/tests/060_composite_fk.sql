-- pgTAP: no row may reference another tenant's row — spec 001 T040, FR-006.
--
-- Every reference between tenant-owned rows is a COMPOSITE foreign key that
-- carries `tenant_id`, so pointing across tenants is refused by the schema
-- itself. Run as the migration role, which bypasses RLS and holds every
-- grant: the only thing left to refuse these writes is the key. Each refusal
-- is paired with the same write inside the tenant, which succeeds, so a pass
-- is the cross-tenant reference and not a write that fails for another reason.

begin;
select plan(7);

select tests.create_user('fs@cfk.example') as fs \gset
select tests.create_tenant('cfk-a', 'active') as tenant_a \gset
select tests.create_tenant('cfk-b', 'active') as tenant_b \gset
select tests.join(:'tenant_a', :'fs', 'field_supervisor');

insert into public.regions (tenant_id, name_en, name_ar, country)
  values (:'tenant_a', 'A root', 'أ', 'SA') returning id as a_region \gset
insert into public.regions (tenant_id, name_en, name_ar, country)
  values (:'tenant_b', 'B root', 'ب', 'SA') returning id as b_region \gset
insert into public.invitations (tenant_id, email, role, token_hash, expires_at)
  values (:'tenant_a', 'one@cfk.example', 'viewer', sha256('a1'::bytea), now() + interval '1 day')
  returning id as a_inv \gset
insert into public.invitations (tenant_id, email, role, token_hash, expires_at)
  values (:'tenant_b', 'two@cfk.example', 'viewer', sha256('b1'::bytea), now() + interval '1 day')
  returning id as b_inv \gset

-- 1-2. a region parented into another tenant
select throws_ok(
  format($$insert into public.regions (tenant_id, name_en, name_ar, country, parent_region_id)
           values (%L, 'Child', 'فرع', 'SA', %L)$$, :'tenant_a', :'b_region'),
  '23503'::char(5), NULL::text,
  'a region cannot be parented under another tenant''s region'::text);
select lives_ok(
  format($$insert into public.regions (tenant_id, name_en, name_ar, country, parent_region_id)
           values (%L, 'Child', 'فرع', 'SA', %L)$$, :'tenant_a', :'a_region'),
  'control: the same region parented inside its own tenant is accepted');

-- 3-4. an assignment pointing at another tenant's region
select throws_ok(
  format($$insert into public.user_assignments (tenant_id, user_id, scope_type, region_id)
           values (%L, %L, 'region', %L)$$, :'tenant_a', :'fs', :'b_region'),
  '23503'::char(5), NULL::text,
  'an assignment cannot point at another tenant''s region'::text);
select lives_ok(
  format($$insert into public.user_assignments (tenant_id, user_id, scope_type, region_id)
           values (%L, %L, 'region', %L)$$, :'tenant_a', :'fs', :'a_region'),
  'control: the same assignment inside its own tenant is accepted');

-- 5-6. an invitation superseded by another tenant's invitation
select throws_ok(
  format($$update public.invitations set superseded_by = %L where id = %L$$, :'b_inv', :'a_inv'),
  '23503'::char(5), NULL::text,
  'an invitation cannot be superseded by another tenant''s invitation'::text);
insert into public.invitations (tenant_id, email, role, token_hash, expires_at, revoked_at)
  values (:'tenant_a', 'one@cfk.example', 'viewer', sha256('a0'::bytea), now() + interval '1 day', now())
  returning id as a_old \gset
select lives_ok(
  format($$update public.invitations set superseded_by = %L where id = %L$$, :'a_inv', :'a_old'),
  'control: an invitation superseded inside its own tenant is accepted');

-- 7. Structural: every foreign key between two tenant-owned tables carries
-- tenant_id, so the three cases above are the rule and not three exceptions.
select is(
  (select coalesce(array_agg(format('%s(%s)', c.conrelid::regclass, c.conname) order by 1), '{}')
     from pg_constraint c
     join pg_class rel on rel.oid = c.conrelid
     join pg_namespace n on n.oid = rel.relnamespace
    where c.contype = 'f' and n.nspname = 'public'
      and c.conrelid::regclass::text in (select * from tests.tenant_tables())
      and c.confrelid::regclass::text in (select * from tests.tenant_tables())
      and not exists (
        select 1 from unnest(c.conkey) k
          join pg_attribute a on a.attrelid = c.conrelid and a.attnum = k
         where a.attname = 'tenant_id')),
  '{}'::text[],
  'every foreign key between tenant-owned tables includes tenant_id');

select * from finish();
rollback;
