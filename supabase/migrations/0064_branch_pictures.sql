-- Migration 64 -- spec 015 T107 (US13): pictures of a branch or a product, and
-- the distance from each competitor branch to our nearest one.
--
-- Contracts: data-model.md §4 and §7, sql-interface.md §1.

-- ---------------------------------------------------------------------------
-- 1. The picture (FR-069)
-- ---------------------------------------------------------------------------
-- Every row that exists has a product and an address, so each check holds for
-- it as it is.
alter table public.store_images
  alter column product_id drop not null,
  alter column url drop not null,
  add column location_id  uuid,
  add column storage_path text,
  add column taken_on     date,
  add constraint store_images_tenant_location_fkey
    foreign key (tenant_id, location_id)
    references public.locations (tenant_id, id) on delete cascade,
  add constraint store_images_subject_chk
    check (num_nonnulls(product_id, location_id) = 1),
  add constraint store_images_source_chk
    check (num_nonnulls(url, storage_path) = 1),
  -- The path names this tenant and this row, so a row can never open the file
  -- of another one.
  add constraint store_images_storage_path_chk
    check (storage_path ~ ('^' || tenant_id::text || '/' || id::text || '\.(jpg|png|webp)$')),
  add constraint store_images_alt_text_chk
    check (storage_path is null
           or (alt_text is not null
               and char_length(btrim(alt_text)) between 1 and 300)),
  -- Path first: the storage policy of 0065 looks a file up by its path.
  add constraint store_images_storage_path_key unique (storage_path, tenant_id);

create index store_images_tenant_location_idx
  on public.store_images (tenant_id, location_id) where location_id is not null;

comment on column public.store_images.location_id is
  'The branch the picture shows. Exactly one of product_id and location_id.';
comment on column public.store_images.storage_path is
  'The file in the private bucket market-images. Set by app.add_stored_picture only.';
comment on column public.store_images.taken_on is
  'The day the picture was taken; never after today in the tenant''s timezone.';

grant insert (location_id, taken_on), update (taken_on)
  on public.store_images to authenticated;

-- A check constraint cannot read the tenant's timezone, so the date is a
-- trigger. It names a constraint so the API maps it like the others.
create function app.tg_store_images_rules() returns trigger
language plpgsql security invoker set search_path = '' as $fn$
begin
  if tg_op = 'UPDATE'
     and (new.location_id, new.product_id, new.storage_path)
         is distinct from (old.location_id, old.product_id, old.storage_path) then
    raise exception 'a picture keeps its branch, product and file'
      using errcode = '42501';
  end if;
  if new.taken_on > app.tenant_today(new.tenant_id) then
    raise exception 'a picture cannot be taken in the future'
      using errcode = '23514', constraint = 'store_images_taken_on_chk';
  end if;
  return new;
end $fn$;
revoke all on function app.tg_store_images_rules() from public;

create trigger tg_store_images_rules
  before insert or update on public.store_images
  for each row execute function app.tg_store_images_rules();

-- ---------------------------------------------------------------------------
-- 2. Adding a stored picture
-- ---------------------------------------------------------------------------
-- Definer because no client role may write storage_path. It therefore checks
-- the role itself; app.has_role is false for a suspended tenant. The composite
-- foreign keys keep the branch and product inside the tenant.
create function app.add_stored_picture(
  p_tenant_id   uuid,
  p_location_id uuid,
  p_product_id  uuid,
  p_extension   text,
  p_alt_text    text,
  p_taken_on    date
) returns table (id uuid, storage_path text)
language plpgsql volatile security definer set search_path = '' as $fn$
declare
  v_id uuid := pg_catalog.gen_random_uuid();
begin
  if not app.has_role(p_tenant_id, array['owner','admin','analyst']::app.member_role[]) then
    raise exception 'add_stored_picture: requires Owner, Admin or Analyst'
      using errcode = '42501';
  end if;
  return query
  insert into public.store_images as s
         (id, tenant_id, location_id, product_id, storage_path, alt_text, taken_on, method)
  values (v_id, p_tenant_id, p_location_id, p_product_id,
          p_tenant_id::text || '/' || v_id::text || '.' || p_extension,
          pg_catalog.btrim(p_alt_text), p_taken_on, 'manual')
  returning s.id, s.storage_path;
end $fn$;
comment on function app.add_stored_picture(uuid, uuid, uuid, text, text, date) is
  'Creates the draft row of an uploaded picture and returns the path its file '
  'must be stored under. Owner, Admin and Analyst of an active tenant only.';
revoke all on function app.add_stored_picture(uuid, uuid, uuid, text, text, date) from public;
grant execute on function app.add_stored_picture(uuid, uuid, uuid, text, text, date)
  to authenticated;

-- ---------------------------------------------------------------------------
-- 3. An approved picture is not destroyed through its parent
-- ---------------------------------------------------------------------------
-- 0046 installed this guard on every parent that existed. A branch is a new
-- parent. Its own parents, company and region, delete branches by cascade, and
-- a cascade runs as the table owner, which the guard on the branch lets pass;
-- so those two look through the branch themselves.
create trigger tg_locations_reviewed_child_lock
  before delete on public.locations
  for each row execute function app.tg_reviewed_child_lock('store_images:location_id');

create function app.tg_branch_pictures_lock() returns trigger
language plpgsql security invoker set search_path = '' as $fn$
declare
  v_found boolean;
begin
  -- A system cascade (the tenant wipe): privileged, no intent. As in 0047.
  if app.review_privilege_context('public.store_images'::regclass)
     and not app.review_write_intent() then
    return old;
  end if;
  execute pg_catalog.format(
    'select exists (select 1 from public.locations l
                      join public.store_images s
                        on s.tenant_id = l.tenant_id and s.location_id = l.id
                     where l.tenant_id = $1 and l.%I = $2
                       and s.review_state in (''submitted'', ''under_review'',
                                              ''resubmitted'', ''approved''))',
    tg_argv[0])
    into v_found using old.tenant_id, old.id;
  if v_found then
    raise exception
      'deleting %.% would delete branch pictures that are under review or approved',
      tg_table_schema, tg_table_name
      using errcode = '42501';
  end if;
  return old;
end $fn$;
revoke all on function app.tg_branch_pictures_lock() from public;

create trigger tg_companies_branch_pictures_lock
  before delete on public.companies
  for each row execute function app.tg_branch_pictures_lock('company_id');
create trigger tg_regions_branch_pictures_lock
  before delete on public.regions
  for each row execute function app.tg_branch_pictures_lock('region_id');

-- ---------------------------------------------------------------------------
-- 4. Approved pictures, of branches too
-- ---------------------------------------------------------------------------
-- The new columns are the last of the table, so the replacement only appends.
create or replace view public.v_approved_store_images with (security_invoker = true) as
  select s.* from public.store_images s
    left join public.products p on p.tenant_id = s.tenant_id and p.id = s.product_id
    left join public.locations l on l.tenant_id = s.tenant_id and l.id = s.location_id
    left join public.companies c
      on c.tenant_id = s.tenant_id and c.id = coalesce(p.company_id, l.company_id)
   where s.review_state = 'approved' and c.archived_at is null
     -- A product picture still needs a product the caller can read, as before.
     and (s.product_id is null or c.id is not null);

-- ---------------------------------------------------------------------------
-- 5. Distances (research R12)
-- ---------------------------------------------------------------------------
create function app.branch_distances(p_tenant_id uuid, p_company_id uuid)
returns table (location_id uuid, name text, address text,
               lat double precision, lng double precision,
               nearest_id uuid, nearest_name text, metres double precision)
language plpgsql stable security invoker set search_path = '' as $fn$
begin
  if not exists (select 1 from public.tenants t
                  where t.id = p_tenant_id and t.status = 'active') then
    raise exception 'branch_distances: tenant % is not active', p_tenant_id
      using errcode = 'P0021';
  end if;
  return query
  -- Ours are read once: the access check of a row is most of the cost, and a
  -- lookup for each of their branches repeated it (2 s for 150 branches).
  with ours as materialized (
    select o.id, o.name, o.geom
      from public.v_approved_locations o
      join public.v_approved_companies k
        on k.tenant_id = o.tenant_id and k.id = o.company_id and k.kind = 'own'
     where o.tenant_id = p_tenant_id and o.geom is not null
  )
  select l.id, l.name, l.address,
         extensions.st_y(l.geom::extensions.geometry),
         extensions.st_x(l.geom::extensions.geometry),
         n.id, n.name, n.metres
    from public.v_approved_locations l
    join public.v_approved_companies c
      on c.tenant_id = l.tenant_id and c.id = l.company_id
    left join lateral (
      select o.id, o.name, extensions.st_distance(o.geom, l.geom) as metres
        from ours o
       where l.geom is not null and c.kind <> 'own'
       order by o.geom operator(extensions.<->) l.geom, o.id
       limit 1) n on true
   where l.tenant_id = p_tenant_id and l.company_id = p_company_id
   order by l.name, l.id;
end $fn$;
comment on function app.branch_distances(uuid, uuid) is
  'Each approved branch of one company with our nearest approved branch and the '
  'metres to it. Null for a branch without a location, for our own company and '
  'when we have no approved branch with one. Refuses an inactive tenant (P0021).';
revoke all on function app.branch_distances(uuid, uuid) from public;
grant execute on function app.branch_distances(uuid, uuid) to authenticated, service_role;
