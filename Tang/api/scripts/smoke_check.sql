-- Read-only checks for the batch created by scripts/smoke.ps1 (storage = supabase).
-- Run in the Supabase SQL editor. Replace every BATCH_ID_HERE with the printed batch_id (keep the quotes).

-- 1. Batch row. Expect: 1 row, operator_id = smoke, status = confirmed, do_number SMOKE-..., actual_amount = model_total, flagged = false.
select id, created_at, operator_id, do_number, status, model_total, actual_amount, flagged, notes, confirmed_at
from public.batches
where id = 'BATCH_ID_HERE';

-- 2. Images. Expect: -Count + 1 rows; the last one (the non-image file) has error set and model_count 0; excluded = false on all.
--    Good photos: storage_path = batches/<batch_id>/<id>.<jpg|png|webp>, stored_bytes = original_bytes.
--    Non-image file: storage_path and stored_bytes null.
select id, position, filename, original_bytes, model_count, mean_confidence, brightness, error, excluded,
       storage_path, stored_bytes
from public.images
where batch_id = 'BATCH_ID_HERE'
order by position;

-- 3. Pipes per image by source/removed. Expect: source = model, removed = false, n = model_count (no corrections sent).
select i.position, p.source, p.removed, count(*) as n
from public.pipes p
join public.images i on i.id = p.image_id
where i.batch_id = 'BATCH_ID_HERE'
group by i.position, p.source, p.removed
order by i.position, p.source, p.removed;

-- 4. Stored photos in the private bucket. Expect: -Count rows (not the non-image file); name = images.storage_path,
--    size = stored_bytes, mimetype image/jpeg | image/png | image/webp.
select name, metadata->>'size' as size, metadata->>'mimetype' as mimetype, created_at
from storage.objects
where bucket_id = 'pipe-images' and name like 'batches/BATCH_ID_HERE/%'
order by name;

-- CLEANUP (writes!). Uncomment and run only when done; images and pipes go with it (on delete cascade).
-- delete from public.batches where id = 'BATCH_ID_HERE';
-- Storage objects are NOT cascaded: delete the folder pipe-images/batches/BATCH_ID_HERE/ in the dashboard (Storage).
