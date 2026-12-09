-- pgTAP: regions, the hierarchy guard and scope expansion — T018, FR-031,
-- FR-032, FR-034, RD-08.

begin;
select plan(11);

select tests.create_user('ro@reg.example')  as ro   \gset
select tests.create_tenant('reg-acme', 'active') as acme \gset
select tests.create_tenant('reg-other', 'active') as other \gset
select tests.join(:'acme', :'ro', 'owner');
-- the DO block near the end of this file cannot see a psql variable
select set_config('tests.acme', :'acme', true);

-- ---------------------------------------------------------------------------
-- 1-2. FR-031: both names are required
-- ---------------------------------------------------------------------------
select tests.authenticate_as('ro@reg.example');

select throws_ok(
  format($$insert into public.regions (tenant_id, name_en, country)
           values (%L, 'English only', 'SA')$$, :'acme'),
  '23502'::char(5), NULL::text,
  'a region without an Arabic name is refused'::text);
select lives_ok(
  format($$insert into public.regions (tenant_id, name_en, name_ar, country)
           values (%L, 'Riyadh', 'الرياض', 'SA')$$, :'acme'),
  'a region with both names is accepted');

-- ---------------------------------------------------------------------------
-- 3. a parent in another tenant is refused (house rule 3)
-- ---------------------------------------------------------------------------
-- The composite foreign key carries the tenant, so a cross-tenant parent cannot
-- be referenced at all. This is the one hierarchy fault the FK can see.
reset role;
insert into public.regions (tenant_id, name_en, name_ar, country)
  values (:'other', 'Foreign', 'أجنبي', 'SA')
  returning id as foreign_region \gset
select tests.authenticate_as('ro@reg.example');

-- The identifier is passed as a literal on purpose. Selecting it through
-- `public.regions` would return no rows, because RLS hides the other tenant's
-- region from this caller and an `insert ... select` over no rows inserts
-- nothing and raises nothing. Knowing the uuid is the case worth testing: the
-- composite key still refuses it.
select throws_ok(
  format($$insert into public.regions (tenant_id, name_en, name_ar, country, parent_region_id)
           values (%L, 'Child', 'طفل', 'SA', %L)$$, :'acme', :'foreign_region'),
  '23503'::char(5), NULL::text,
  'a known parent id in another tenant is still refused by the composite key'::text);

-- ---------------------------------------------------------------------------
-- 4-5. RD-08: a cycle is refused with P0006
-- ---------------------------------------------------------------------------
-- Neither a cycle nor an over-deep chain is visible to the foreign key: both are
-- legal row by row. Without this guard a cycle would be accepted and
-- `app.region_descendants`, which caps its recursion at 8 by contract, would
-- quietly return a truncated scope instead of failing.
select throws_ok(
  format($$update public.regions set parent_region_id = id
            where tenant_id = %L and name_en = 'Riyadh'$$, :'acme'),
  'P0006'::char(5), NULL::text,
  'a region cannot be its own parent: P0006'::text);

reset role;
insert into public.regions (tenant_id, name_en, name_ar, country, parent_region_id)
  select :'acme', 'Level2', 'المستوى٢', 'SA', r.id from public.regions r
   where r.tenant_id = :'acme' and r.name_en = 'Riyadh';
select tests.authenticate_as('ro@reg.example');

select throws_ok(
  format($$update public.regions set parent_region_id =
             (select id from public.regions where tenant_id = %L and name_en = 'Level2')
            where tenant_id = %L and name_en = 'Riyadh'$$, :'acme', :'acme'),
  'P0006'::char(5), NULL::text,
  'a two-step cycle is refused: P0006'::text);

-- ---------------------------------------------------------------------------
-- 6-7. RD-08: a chain deeper than eight is refused with P0007
-- ---------------------------------------------------------------------------
-- Eight levels are supported and the ninth is refused, which is what keeps the
-- contract's recursion cap of 8 from silently losing a supervisor's scope.
reset role;
do $$
declare v_tenant uuid; v_parent uuid; v_i int;
begin
  select id into v_tenant from public.tenants where slug = 'reg-acme';
  select id into v_parent from public.regions
   where tenant_id = v_tenant and name_en = 'Level2';
  -- Riyadh(1) -> Level2(2), so add levels 3..8
  for v_i in 3..8 loop
    insert into public.regions (tenant_id, name_en, name_ar, country, parent_region_id)
    values (v_tenant, 'Depth' || v_i, 'عمق' || v_i, 'SA', v_parent)
    returning id into v_parent;
  end loop;
end $$;

select is((select count(*) from public.regions where tenant_id = :'acme'
            and name_en like 'Depth%'),
          6::bigint,
          'a chain eight levels deep is accepted');

select tests.authenticate_as('ro@reg.example');
select throws_ok(
  format($$insert into public.regions (tenant_id, name_en, name_ar, country, parent_region_id)
           select %L, 'Depth9', 'عمق٩', 'SA', r.id from public.regions r
            where r.tenant_id = %L and r.name_en = 'Depth8'$$, :'acme', :'acme'),
  'P0007'::char(5), NULL::text,
  'a ninth level is refused: P0007'::text);

-- ---------------------------------------------------------------------------
-- 8-10. FR-034, FR-035: scope expansion through the tree
-- ---------------------------------------------------------------------------
select is((select count(*) from app.region_descendants(:'acme',
             (select id from public.regions where tenant_id = :'acme' and name_en = 'Riyadh'))),
          8::bigint,
          'region_descendants expands the full eight-level chain');

-- An empty scope returns the empty set. FR-035 is the rule that no policy may
-- read absence as permission, and this is the half of it the database owns.
select is((select count(*) from app.assigned_region_ids(:'acme')),
          0::bigint,
          'an owner with no assignment has an empty region scope');

select is((select count(*) from public.regions where tenant_id = :'other'),
          0::bigint,
          'the other tenant''s regions remain invisible');

-- ---------------------------------------------------------------------------
-- 11. the depth cap counts the moved subtree, not only its new ancestors
-- ---------------------------------------------------------------------------
-- Counting upward alone, an existing subtree could be reparented under a deep
-- node and carry its own levels past the cap. The moved root here lands at level
-- eight — within the limit on its own, so an ancestors-only check would admit it
-- — while the child it drags along reaches level nine. That is the shape
-- `app.region_descendants` truncates at 8, so a supervisor assigned near the top
-- would have resolved a scope that stopped short of the stores at the bottom,
-- with no error anywhere to say so.
select tests.authenticate_as('ro@reg.example');
do $$
declare p uuid; i int;
begin
  -- A chain SEVEN levels deep, so the moved subtree's root lands at level eight
  -- (legal on its own) and its child reaches level nine. Only validation that
  -- counts the moved subtree's own height — not just its new ancestors — refuses
  -- that, which is exactly what this case exists to prove.
  insert into public.regions (tenant_id, name_en, name_ar, country)
    values (current_setting('tests.acme')::uuid, 'd8-1', 'd8-1', 'SA')
    returning id into p;
  for i in 2..7 loop
    insert into public.regions (tenant_id, name_en, name_ar, country, parent_region_id)
      values (current_setting('tests.acme')::uuid, 'd8-' || i, 'd8-' || i, 'SA', p)
      returning id into p;
  end loop;
  perform set_config('tests.deep_tip', p::text, true);

  insert into public.regions (tenant_id, name_en, name_ar, country)
    values (current_setting('tests.acme')::uuid, 'sub-root', 'sub-root', 'SA')
    returning id into p;
  perform set_config('tests.sub_root', p::text, true);
  insert into public.regions (tenant_id, name_en, name_ar, country, parent_region_id)
    values (current_setting('tests.acme')::uuid, 'sub-child', 'sub-child', 'SA', p);
end $$;

select throws_ok(
  $$update public.regions
       set parent_region_id = current_setting('tests.deep_tip')::uuid
     where id = current_setting('tests.sub_root')::uuid$$,
  'P0007'::char(5), NULL::text,
  'moving a 2-level subtree under a 7-deep node is refused: P0007'::text);

select * from finish();
rollback;
