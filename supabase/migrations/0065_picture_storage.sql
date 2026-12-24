-- Migration 65 -- spec 015 T110 (US13, D70): the private bucket for product and
-- branch pictures, and who may open one (sql-interface.md §4).
--
-- `field-photos` is a separate bucket with its own rule and is not created or
-- changed here: those photos keep their GPS (D70).

insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('market-images', 'market-images', false, 10485760,
        array['image/jpeg', 'image/png', 'image/webp'])
on conflict (id) do update
  set public = excluded.public,
      file_size_limit = excluded.file_size_limit,
      allowed_mime_types = excluded.allowed_mime_types;

-- A file is readable exactly when its row is: the subquery runs under the
-- caller's own row level security on store_images, so tenant, membership and
-- the approved-only rule for Viewers are decided in one place. A file whose
-- row is gone, or never came to be, opens for nobody.
create policy market_images_select on storage.objects
  for select to authenticated
  using (bucket_id = 'market-images'
         and exists (select 1 from public.store_images s
                      where s.storage_path = objects.name));

-- No insert, update or delete policy: with row level security on, that refuses
-- all three. The API writes and removes files with the server key, after its
-- own checks.
