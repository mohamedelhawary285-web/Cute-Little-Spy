-- pgTAP: who may open a stored picture -- spec 015 T105, US13, FR-070, V29
-- (migration 0065, sql-interface.md §4).
--
-- The file bytes are not here: storage.objects holds one row per file, and
-- the storage service answers from it under these same policies.

begin;
select plan(20);

select tests.create_tenant('ps2-acme', 'active') as t \gset
select tests.create_tenant('ps2-other', 'active') as other \gset
select tests.create_user('an@ps2.example') as an \gset
select tests.create_user('vi@ps2.example') as vi \gset
select tests.create_user('ot@ps2.example') as ot \gset
select tests.join(:'t', :'an', 'analyst');
select tests.join(:'t', :'vi', 'viewer');
select tests.join(:'other', :'ot', 'owner');

insert into public.companies (tenant_id, kind, name, country, method, review_state)
  values (:'t', 'competitor', 'C', 'SA', 'manual', 'approved') returning id as c \gset
insert into public.products (tenant_id, company_id, name, sku, method, review_state)
  values (:'t', :'c', 'P', 'P', 'manual', 'approved') returning id as p \gset
select tests.authenticate_as('an@ps2.example');
select id as draft_id, storage_path as draft
  from app.add_stored_picture(:'t', null, :'p', 'jpg', 'Draft', null) \gset
select id as ok_id, storage_path as approved
  from app.add_stored_picture(:'t', null, :'p', 'png', 'Approved', null) \gset
select tests.act_as_operator();
update public.store_images set review_state = 'approved' where id = :'ok_id';
insert into storage.objects (bucket_id, name) values
  ('market-images', :'draft'), ('market-images', :'approved'),
  -- A file whose row is gone, and one in another bucket under the same name.
  ('market-images', :'t' || '/' || gen_random_uuid() || '.jpg');
insert into storage.buckets (id, name) values ('ps2-elsewhere', 'ps2-elsewhere');
insert into storage.objects (bucket_id, name) values ('ps2-elsewhere', :'approved');

-- ---------------------------------------------------------------------------
-- 1-6. the bucket
-- ---------------------------------------------------------------------------
select is((select public from storage.buckets where id = 'market-images'), false,
  'the bucket is private');
select is((select file_size_limit from storage.buckets where id = 'market-images'), 10485760::bigint,
  '10 MB for one file');
select set_eq($$select unnest(allowed_mime_types) from storage.buckets where id = 'market-images'$$,
  array['image/jpeg', 'image/png', 'image/webp'], 'JPEG, PNG and WebP only');
select ok((select relrowsecurity from pg_class where oid = 'storage.objects'::regclass),
  'row level security is on');
select is(
  (select string_agg(format('%s %s %s', policyname, cmd, roles), ', ') from pg_policies
    where schemaname = 'storage' and tablename = 'objects'),
  'market_images_select SELECT {authenticated}',
  'one policy, for reading, and none that writes');
select ok(not has_table_privilege('anon', 'public.store_images', 'SELECT'),
  'nobody without an account reads a picture''s row');

-- ---------------------------------------------------------------------------
-- 7-14. reading
-- ---------------------------------------------------------------------------
select tests.authenticate_as('an@ps2.example');
select set_eq('select name from storage.objects', array[:'draft', :'approved'],
  'an Analyst reads the files whose rows they can read, and no others');
select tests.authenticate_as('vi@ps2.example');
select set_eq('select name from storage.objects', array[:'approved'],
  'a Viewer reads the approved one only');
select tests.authenticate_as('ot@ps2.example');
select is((select count(*) from storage.objects), 0::bigint, 'another tenant reads none');
select tests.assume_authenticated_without_identity();
select is((select count(*) from storage.objects), 0::bigint, 'nor does a session with no user');
select tests.act_as_operator();
set local role anon;
select is((select count(*) from storage.objects), 0::bigint, 'nor a visitor');
reset role;
select tests.act_as_operator();
update public.tenants set status = 'suspended' where id = :'t';
select tests.authenticate_as('an@ps2.example');
select is((select count(*) from storage.objects), 0::bigint, 'nor a member of a suspended tenant');
select tests.act_as_operator();
update public.tenants set status = 'active' where id = :'t';
delete from public.store_images where id = :'draft_id';
select tests.authenticate_as('an@ps2.example');
select set_eq('select name from storage.objects', array[:'approved'],
  'a file is unreadable as soon as its row is gone');
select ok(:'approved' like :'t' || '/%', 'every path starts with the tenant');

-- ---------------------------------------------------------------------------
-- 15-20. writing
-- ---------------------------------------------------------------------------
select throws_ok(
  format($$insert into storage.objects (bucket_id, name) values ('market-images', %L)$$,
         :'t' || '/' || gen_random_uuid() || '.jpg'),
  '42501', null, 'an Analyst stores nothing directly');
select throws_ok(
  format($$insert into storage.objects (bucket_id, name) values ('market-images', %L)$$,
         :'other' || '/' || gen_random_uuid() || '.jpg'),
  '42501', null, 'under another tenant either');
with u as (update storage.objects set name = 'x' returning 1)
select is((select count(*) from u), 0::bigint, 'and renames nothing');
select throws_ok('delete from storage.objects', '42501', null, 'and deletes nothing');
-- The service's own guard aside, no policy allows it.
set local storage.allow_delete_query = 'true';
with d as (delete from storage.objects returning 1)
select is((select count(*) from d), 0::bigint, 'even without the storage guard');
select tests.act_as_operator();
select is((select count(*) from storage.objects where bucket_id = 'market-images'), 3::bigint,
  'every file is still there');

select * from finish();
rollback;
