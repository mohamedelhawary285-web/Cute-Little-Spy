-- pgTAP: pictures of a branch or a product, and the distance from each
-- competitor branch to our nearest one -- spec 015 T104, US13, FR-067 to
-- FR-070 (migration 0064).
--
-- The hand-computed distances run along the equator, which is a circle on the
-- WGS 84 ellipsoid: 0.01 degree = 6378137 m * 0.01 * pi / 180 = 1113.19 m.

begin;
select plan(56);

select tests.create_tenant('bp-acme', 'active') as t \gset
select tests.create_tenant('bp-other', 'active') as other \gset
select tests.create_user('an@bp.example') as an \gset
select tests.create_user('ow@bp.example') as ow \gset
select tests.create_user('vi@bp.example') as vi \gset
select tests.create_user('fs@bp.example') as fs \gset
select tests.create_user('ot@bp.example') as ot \gset
select tests.join(:'t', :'ow', 'owner');
select tests.join(:'t', :'an', 'analyst');
select tests.join(:'t', :'vi', 'viewer');
select tests.join(:'t', :'fs', 'field_supervisor');
select tests.join(:'other', :'ot', 'owner');

create function pg_temp.company(p_tenant uuid, p_kind text, p_name text,
                                p_archived timestamptz default null) returns uuid
language sql as $$
  insert into public.companies (tenant_id, kind, name, country, method, review_state, archived_at)
  values (p_tenant, p_kind, p_name, 'SA', 'manual', 'approved', p_archived) returning id $$;
create function pg_temp.region(p_tenant uuid) returns uuid language sql as $$
  insert into public.regions (tenant_id, name_en, name_ar, country)
  values (p_tenant, 'R', 'R', 'SA') returning id $$;
-- p_lng null: a branch with no location yet. Every branch is on the equator.
create function pg_temp.branch(p_tenant uuid, p_region uuid, p_company uuid, p_name text,
                               p_lng float8, p_state text default 'approved') returns uuid
language sql as $$
  insert into public.locations (tenant_id, region_id, company_id, name, country, geom,
                                method, review_state)
  values (p_tenant, p_region, p_company, p_name, 'SA',
          case when p_lng is not null then
            extensions.st_setsrid(extensions.st_makepoint(p_lng, 0), 4326)::extensions.geography
          end, 'manual', p_state::app.review_state) returning id $$;
create function pg_temp.product(p_tenant uuid, p_company uuid) returns uuid
language sql as $$
  insert into public.products (tenant_id, company_id, name, sku, method, review_state)
  values (p_tenant, p_company, 'P', 'P', 'manual', 'approved') returning id $$;

select pg_temp.region(:'t') as r \gset
select pg_temp.region(:'other') as r_other \gset
select pg_temp.company(:'t', 'own', 'Ours') as own \gset
select pg_temp.company(:'t', 'competitor', 'Rival') as c \gset
select pg_temp.company(:'t', 'competitor', 'Draft holder') as c_drafts \gset
select pg_temp.company(:'t', 'competitor', 'Gone', now()) as c_arch \gset
select pg_temp.company(:'other', 'own', 'Theirs') as own_other \gset
select pg_temp.product(:'t', :'c') as p \gset
select pg_temp.product(:'other', :'own_other') as p_other \gset

select pg_temp.branch(:'t', :'r', :'own', 'Ours west', 40.00) as ours_west \gset
select pg_temp.branch(:'t', :'r', :'own', 'Ours east', 40.10) as ours_east \gset
-- Nearer than any approved branch of ours, and not to be used.
select pg_temp.branch(:'t', :'r', :'own', 'Ours draft', 40.011, 'draft');
select pg_temp.branch(:'other', :'r_other', :'own_other', 'Theirs', 40.0101) as l_other \gset
select pg_temp.branch(:'t', :'r', :'c', 'A near west', 40.01) as near_west \gset
select pg_temp.branch(:'t', :'r', :'c', 'B near east', 40.08) as near_east \gset
select pg_temp.branch(:'t', :'r', :'c', 'C unplaced', null) as unplaced \gset
select pg_temp.branch(:'t', :'r', :'c', 'D draft', 40.02, 'draft') as l_draft \gset
select pg_temp.branch(:'t', :'r', :'c_arch', 'Gone', 40.02) as l_arch \gset
select pg_temp.branch(:'t', :'r', :'c_drafts', 'Under a draft', 40.02, 'draft') as l_under \gset

-- ---------------------------------------------------------------------------
-- 1-8. shape and grants
-- ---------------------------------------------------------------------------
select col_is_null('public', 'store_images', 'product_id', 'a picture may have no product');
select col_type_is('public', 'store_images', 'location_id', 'uuid', 'it may name a branch');
select col_type_is('public', 'store_images', 'storage_path', 'text', 'and a stored file');
select col_is_null('public', 'store_images', 'url', 'so the address may be empty');
select col_type_is('public', 'store_images', 'taken_on', 'date', 'and it says when it was taken');
select ok(has_column_privilege('authenticated', 'public.store_images', 'location_id', 'INSERT')
      and not has_column_privilege('authenticated', 'public.store_images', 'location_id', 'UPDATE'),
  'an editor sets the branch once and never moves the picture');
select ok(has_column_privilege('authenticated', 'public.store_images', 'taken_on', 'INSERT')
      and has_column_privilege('authenticated', 'public.store_images', 'taken_on', 'UPDATE'),
  'an editor may correct the date');
select ok(not has_column_privilege('authenticated', 'public.store_images', 'storage_path', 'INSERT')
      and not has_column_privilege('authenticated', 'public.store_images', 'storage_path', 'UPDATE'),
  'no client session writes the stored file''s path');

-- ---------------------------------------------------------------------------
-- 9-13. exactly one of branch and product
-- ---------------------------------------------------------------------------
select tests.authenticate_as('an@bp.example');
select throws_ok(
  format($$insert into public.store_images (tenant_id, url, method)
           values (%L, 'https://x.example/1.jpg', 'manual')$$, :'t'),
  '23514', 'new row for relation "store_images" violates check constraint "store_images_subject_chk"',
  'neither a branch nor a product is refused');
select throws_ok(
  format($$insert into public.store_images (tenant_id, location_id, product_id, url, method)
           values (%L, %L, %L, 'https://x.example/1.jpg', 'manual')$$, :'t', :'near_west', :'p'),
  '23514', 'new row for relation "store_images" violates check constraint "store_images_subject_chk"',
  'both are refused');
select lives_ok(
  format($$insert into public.store_images (tenant_id, location_id, url, method)
           values (%L, %L, 'https://x.example/branch.jpg', 'manual')$$, :'t', :'near_west'),
  'a picture of a branch');
select lives_ok(
  format($$insert into public.store_images (tenant_id, product_id, url, method)
           values (%L, %L, 'https://x.example/product.jpg', 'manual')$$, :'t', :'p'),
  'a picture of a product with no description, as the rows that exist');
select throws_ok(
  format($$insert into public.store_images (tenant_id, location_id, url, method)
           values (%L, %L, 'https://x.example/1.jpg', 'manual')$$, :'t', :'l_other'),
  '23503', null, 'another tenant''s branch is refused');

-- ---------------------------------------------------------------------------
-- 14-18. exactly one of address and stored file; the date
-- ---------------------------------------------------------------------------
select throws_ok(
  format($$insert into public.store_images (tenant_id, product_id, method)
           values (%L, %L, 'manual')$$, :'t', :'p'),
  '23514', 'new row for relation "store_images" violates check constraint "store_images_source_chk"',
  'neither an address nor a file is refused');
select throws_ok(
  format($$insert into public.store_images (tenant_id, product_id, storage_path, method)
           values (%L, %L, 'x', 'manual')$$, :'t', :'p'),
  '42501', null, 'a client session cannot name a stored file');
select lives_ok(
  format($$insert into public.store_images (tenant_id, product_id, url, taken_on, method)
           values (%L, %L, 'https://x.example/2.jpg', app.tenant_today(%L), 'manual')$$, :'t', :'p', :'t'),
  'taken today');
select throws_ok(
  format($$insert into public.store_images (tenant_id, product_id, url, taken_on, method)
           values (%L, %L, 'https://x.example/2.jpg', app.tenant_today(%L) + 1, 'manual')$$, :'t', :'p', :'t'),
  '23514', null, 'a date in the future is refused');
select throws_ok(
  format($$update public.store_images set taken_on = app.tenant_today(%L) + 1
            where tenant_id = %L and url = 'https://x.example/2.jpg'$$, :'t', :'t'),
  '23514', null, 'on an edit too');

-- ---------------------------------------------------------------------------
-- 19-31. a stored picture
-- ---------------------------------------------------------------------------
select id as pic, storage_path as pic_path
  from app.add_stored_picture(:'t', :'near_west', null, 'jpg', 'Front of the shop', '2026-11-22') \gset
select is(:'pic_path', :'t' || '/' || :'pic' || '.jpg',
  'the server derives the path from the tenant and the picture');
select results_eq(
  format('select location_id, product_id, url, alt_text, taken_on, review_state::text, method
            from public.store_images where id = %L', :'pic'),
  format('values (%L::uuid, null::uuid, null::text, ''Front of the shop'', ''2026-11-22''::date, ''draft'', ''manual'')',
         :'near_west'),
  'the row is a draft and says what it shows');
select is((select actor_id from public.audit_log
            where entity_id = :'pic' and action = 'market_data.created'), null::uuid,
  'an Analyst does not read the audit log');
select throws_ok(
  format('select * from app.add_stored_picture(%L, %L, null, ''jpg'', null, null)', :'t', :'near_west'),
  '23514', null, 'a stored file needs a description');
select throws_ok(
  format('select * from app.add_stored_picture(%L, %L, null, ''jpg'', ''   '', null)', :'t', :'near_west'),
  '23514', null, 'a blank one does not count');
select throws_ok(
  format('select * from app.add_stored_picture(%L, %L, null, ''jpg'', repeat(''x'', 301), null)', :'t', :'near_west'),
  '23514', null, '301 characters are too many');
select throws_ok(
  format('select * from app.add_stored_picture(%L, %L, null, ''svg'', ''x'', null)', :'t', :'near_west'),
  '23514', null, 'another file type is refused');
select throws_ok(
  format('select * from app.add_stored_picture(%L, null, null, ''jpg'', ''x'', null)', :'t'),
  '23514', null, 'it needs a branch or a product too');
select throws_ok(
  format('select * from app.add_stored_picture(%L, %L, null, ''jpg'', ''x'', null)', :'t', :'l_other'),
  '23503', null, 'another tenant''s branch is refused');
select throws_ok(
  format('select * from app.add_stored_picture(%L, null, %L, ''jpg'', ''x'', null)', :'t', :'p_other'),
  '23503', null, 'and another tenant''s product');
select throws_ok(
  format('select * from app.add_stored_picture(%L, %L, null, ''jpg'', ''x'', null)', :'other', :'l_other'),
  '42501', null, 'a user of one tenant adds nothing to another');
select throws_ok(
  format($$update public.store_images set url = 'https://x.example/3.jpg' where id = %L$$, :'pic'),
  '23514', null, 'a stored picture takes no address');
select throws_ok(
  format('update public.store_images set alt_text = null where id = %L', :'pic'),
  '23514', null, 'and keeps its description');

-- ---------------------------------------------------------------------------
-- 32-36. who may add one; what never changes
-- ---------------------------------------------------------------------------
select tests.authenticate_as('vi@bp.example');
select throws_ok(
  format('select * from app.add_stored_picture(%L, %L, null, ''jpg'', ''x'', null)', :'t', :'near_west'),
  '42501', null, 'a Viewer adds none');
select tests.authenticate_as('fs@bp.example');
select throws_ok(
  format('select * from app.add_stored_picture(%L, %L, null, ''jpg'', ''x'', null)', :'t', :'near_west'),
  'P0028', null, 'nor a Field Supervisor outside their regions (0074)');
select tests.act_as_operator();
select ok(not has_function_privilege('anon',
    'app.add_stored_picture(uuid,uuid,uuid,text,text,date)', 'EXECUTE'),
  'nobody without an account can call it');
select throws_ok(
  format('update public.store_images set location_id = %L where id = %L', :'near_east', :'pic'),
  '42501', null, 'even a privileged session does not move a picture');
select throws_ok(
  format('update public.store_images set storage_path = %L where id = %L',
         :'t' || '/' || :'pic' || '.png', :'pic'),
  '42501', null, 'or point it at another file');

-- ---------------------------------------------------------------------------
-- 37-41. the approved view
-- ---------------------------------------------------------------------------
insert into public.store_images (tenant_id, location_id, product_id, url, alt_text, method, review_state)
values (:'t', :'near_west', null, 'https://x.example/v1.jpg', 'branch', 'manual', 'approved'),
       (:'t', null, :'p', 'https://x.example/v2.jpg', 'product', 'manual', 'approved'),
       (:'t', :'l_arch', null, 'https://x.example/v3.jpg', 'archived company', 'manual', 'approved'),
       (:'t', :'l_under', null, 'https://x.example/v4.jpg', 'draft branch', 'manual', 'approved');
select set_eq(
  format('select alt_text from public.v_approved_store_images where tenant_id = %L', :'t'),
  array['branch', 'product', 'draft branch'],
  'approved pictures of branches and products, without archived companies');
select ok(
  (select bool_and(a.attname is not null) from unnest(array['location_id','storage_path','taken_on']) n
    left join pg_attribute a on a.attrelid = 'public.v_approved_store_images'::regclass and a.attname = n),
  'the view carries the new columns');
select tests.authenticate_as('vi@bp.example');
select is((select count(*) from public.store_images where id = :'pic'), 0::bigint,
  'a Viewer does not see a picture that is not approved');
select is((select count(*) from public.store_images where tenant_id = :'t'), 4::bigint,
  'and sees the approved ones');
select tests.authenticate_as('ot@bp.example');
select is((select count(*) from public.store_images where tenant_id = :'t'), 0::bigint,
  'another tenant sees none');

-- ---------------------------------------------------------------------------
-- 42-45. an approved picture is not destroyed through its parent
-- ---------------------------------------------------------------------------
select tests.authenticate_as('ow@bp.example');
select throws_ok(format('delete from public.locations where id = %L', :'l_under'),
  '42501', null, 'not by deleting its branch');
select throws_ok(format('delete from public.companies where id = %L', :'c_drafts'),
  '42501', null, 'nor by deleting the company of that branch');
select throws_ok(format('delete from public.regions where id = %L', :'r'),
  '42501', null, 'nor the region');
select lives_ok(format($$delete from public.locations where id = %L$$, :'l_draft'),
  'a draft branch without such pictures can be deleted');

-- ---------------------------------------------------------------------------
-- 46-56. distances
-- ---------------------------------------------------------------------------
select results_eq(
  format('select name, nearest_name, round(metres::numeric, 1) from app.branch_distances(%L, %L) order by name',
         :'t', :'c'),
  $$values ('A near west', 'Ours west', 1113.2), ('B near east', 'Ours east', 2226.4),
           ('C unplaced', null, null)$$,
  'each approved branch with our nearest approved one; one without a location has no distance');
select results_eq(
  format('select lat, lng from app.branch_distances(%L, %L) where location_id = %L', :'t', :'c', :'near_west'),
  'values (0::float8, 40.01::float8)', 'and its coordinates');
select is_empty(format('select * from app.branch_distances(%L, %L)', :'t', :'c_arch'),
  'an archived company has none');
select is((select count(nearest_id) from app.branch_distances(:'t', :'own')), 0::bigint,
  'our own branches are not measured against themselves');
select tests.authenticate_as('vi@bp.example');
select is((select count(*) from app.branch_distances(:'t', :'c')), 3::bigint,
  'a Viewer reads the same');
select ok((select prosecdef = false and provolatile = 's' from pg_proc
            where oid = 'app.branch_distances(uuid,uuid)'::regprocedure),
  'it runs as the caller and changes nothing');
select ok(not has_function_privilege('anon', 'app.branch_distances(uuid,uuid)', 'EXECUTE'),
  'and not for someone without an account');
select tests.authenticate_as('ot@bp.example');
select throws_ok(format('select * from app.branch_distances(%L, %L)', :'t', :'c'),
  'P0021', null, 'another tenant is refused');
select tests.act_as_operator();
update public.locations set review_state = 'draft' where company_id = :'own';
select tests.authenticate_as('an@bp.example');
select is((select count(*) from app.branch_distances(:'t', :'c') where nearest_id is null and metres is null),
  3::bigint, 'with no approved branch of ours there is no distance');
select tests.act_as_operator();
update public.tenants set status = 'suspended' where id = :'t';
select tests.authenticate_as('an@bp.example');
select throws_ok(format('select * from app.branch_distances(%L, %L)', :'t', :'c'),
  'P0021', null, 'a suspended tenant is refused');
select throws_ok(
  format('select * from app.add_stored_picture(%L, %L, null, ''jpg'', ''x'', null)', :'t', :'near_west'),
  '42501', null, 'and adds no picture');

select * from finish();
rollback;
