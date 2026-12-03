-- SPDS migration v4: keep each readable photo in the private Storage bucket pipe-images. NOT APPLIED YET.
-- storage_path = batches/<batch_id>/<images.id>.<ext>; null when the photo was not stored
-- (detector error, unsupported type, or the upload failed). stored_bytes = size of the stored object.
-- Written for Supabase Postgres. Apply only after Tang approves. Never edit after applied.
alter table public.images add column storage_path text;
alter table public.images add column stored_bytes integer check (stored_bytes >= 0);

-- Private bucket, 15 MB per object, images only. Re-running is safe (on conflict do nothing).
-- No storage policies on purpose: the API uses the secret key, which bypasses RLS,
-- so anon/authenticated keys can read or write nothing. The web gets signed URLs from the API.
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('pipe-images', 'pipe-images', false, 15728640, array['image/jpeg', 'image/png', 'image/webp'])
on conflict (id) do nothing;
