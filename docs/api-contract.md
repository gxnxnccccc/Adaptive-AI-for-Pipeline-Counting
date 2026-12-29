# API contract: count result (owners: ML = Game/Opor, backend = Hymn, web = Tang)

Status: **DRAFT, proposed by Tang. Not confirmed by the ML team.**
Building against the API? Start with the [API guide](api-guide.md).
The web app only reads model output through `web/src/lib/detection.ts` (adapter). If the real format differs, change the adapter only.

## POST /api/counts (multipart: images[])
Response (proposed):
```json
{
  "batch_id": "b_123",
  "images": [
    {
      "image_id": "img_1",
      "count": 42,
      "crop_box": [x, y, w, h],
      "pipes": [{ "box": [x, y, w, h], "confidence": 0.93, "label": "circular pipe" }],
      "quality": { "brightness": "ok|dark|bright", "blur": "ok|blurry" },
      "original_bytes": 3120000
    }
  ]
}
```

## Implemented (mock detector), 2026-11-04
**Demo storage (2026-11-10):** with `DEMO_MEMORY=true` and no Supabase keys, the API keeps everything in one in-memory repo (single worker, lost on restart) instead of returning 503. `GET /health` reports `storage` as `supabase`, `memory` or `none`.

Storage = Supabase through `api/app/repo.py`. If `SUPABASE_URL` / `SUPABASE_SECRET_KEY` are missing or a placeholder, every endpoint below returns **503** `{"detail": "database not configured: ..."}` (`/health` still works). DB errors also return 503 `{"detail": "database error: <reason>"}`.

### GET /health (2026-12-13)
```json
{ "status": "ok", "storage": "memory", "detector": "yolo", "models_total": 1, "models_up": 1,
  "models": [ { "name": "yolo26s-1280", "status": "up", "error": null, "conf": 0.45, "imgsz": 1280 } ] }
```
- Always HTTP 200 while the API runs. `status` is `degraded` when any model is down. The earlier fields (`status`, `storage`, `detector`) keep their names.
- `models`: one entry per model in use, empty with the mock. `down` = its last detection raised an error (`error` = the error type only, no message); the next detection that works sets it back to `up`.
- `name`, `conf`, `imgsz` come from the model's settings file `best.json`. Without the file: `name` is `unknown` and the API's defaults apply.

### POST /api/counts (multipart)
Form fields: `images[]` (1-10 files, 15 MB each), `operator_id` (optional, max 64 chars, default `"unknown"`).
Response shape as above, except: `batch_id` is the DB uuid of the saved **draft** batch; `image_id` stays `img_<n>` (upload order, stored as `images.position`). Failed images are saved too (`error` set, `model_count` 0). `stored_bytes` is **not** in the upload response: it is kept on the `images` row (see Image storage below); photo URLs come from `GET /api/counts/{batch_id}/images`.
**A model error costs one photo (2026-12-14):** if detection fails on a photo, the upload still returns `200` and the other photos are counted. That photo has `error` = `detection failed: the model could not process this photo`, `count` null and no pipes; details are only in the API log. This also holds when it fails on every photo. There is no retry call: send the photo again in a new upload.
**Pipe index** = the 0-based position of a pipe in `images[i].pipes[]` (no extra field). It is stable: stored as `pipes.position` (migration `20261109_pipes_position.sql`, applied to Supabase "Capstone" 2026-12-01) and used by `corrections[].removed` in confirm.

### Image storage (2026-12-02, plan `image-storage`)
- Every photo the detector could read (`error` null) and whose bytes are JPEG, PNG or WebP (checked by magic bytes) is uploaded to the **private** Supabase Storage bucket `pipe-images` at `batches/<batch_id>/<images.id>.<ext>` (`ext` = `jpg` | `png` | `webp`, the type of the **stored** bytes; content-type follows it).
- New `images` columns (migration `20261202_image_storage.sql`): `storage_path text` (null = not stored) and `stored_bytes integer` (size of the stored object).

### Server compression and byte fields (2026-12-10, plan `m5-close`) - CONFIRMED (our decision, D7/D8; D4 default `jpeg` 80 is provisional)
- `original_bytes` = the number of bytes the **API received** for that file (D8). It is not the size of the file on the phone: the web client already resizes/re-encodes before upload (2048 px, JPEG 0.8), so for web uploads it is the size after client compression, or the phone file size when the client's keep rule uploads the file unchanged (re-encode not smaller, `web/src/lib/compress.ts`). A file over the 15 MB cap (`MAX_FILE_BYTES`, 15 x 1024 x 1024) is rejected (`error` set, not stored) and its `original_bytes` is the cap + 1 (15728641), not its real size: the API stops reading at cap + 1 bytes.
- `stored_bytes` = the number of bytes written to the bucket **after the server re-encode** (`api/app/store_codec.py`, OpenCV, no resize). Settings: `STORE_FORMAT` = `jpeg` (default) | `webp` | `original`, `STORE_QUALITY` = 1-100 (default 80). With `jpeg` the stored object is `.jpg` / `image/jpeg`; with `webp` it is `.webp` / `image/webp`.
- **Keep rule (D7):** if the re-encode is not smaller than the received bytes, the received bytes are stored unchanged with their own ext (`stored_bytes = original_bytes`). So `stored_bytes <= original_bytes`, except for a photo with metadata (next line). A full-size camera photo is normally re-encoded (`stored_bytes < original_bytes`); an already-compressed web upload may hit the keep rule. `STORE_FORMAT=original` stores the received bytes of a photo without metadata.
- **No location data (2026-12-14):** a photo with EXIF or XMP data is never stored as received. It is always re-encoded, also under the keep rule and with `STORE_FORMAT=original` (same file type, quality 95), so `stored_bytes` can then be bigger than `original_bytes`. The EXIF rotation is applied first, so the stored photo is upright and the boxes match. A photo stored before 2026-12-14 may still carry GPS.
- Not stored (`storage_path` null): oversize files, files the detector could not read, photos the model failed on, other file types. Photos later excluded at confirm stay in storage (training data).
- **Upload failure:** if storing one photo fails, the upload still returns **200**, the row is kept with `storage_path = null` / `stored_bytes = null`, a warning is logged, and `error` stays null (`error` means detection failed and drives `failed_images_today`; the count is still valid).
- If saving the rows fails after uploads (503), the uploaded objects are removed (best effort) and the batch is rolled back.
- No storage policies: anon/publishable keys can read nothing. Only the API (secret key) reads and writes; clients get short-lived signed URLs. Deleting a batch row does **not** delete its storage objects (no delete endpoint; smoke files are removed by hand in the dashboard).
- Demo memory mode (`DEMO_MEMORY=true`): the bytes are kept in RAM (lost on restart) and URLs are `data:` URLs.

### GET /api/counts/{batch_id}/images
Short-lived URLs for a batch's photos (for the RN app and later thumbnails; the web Result page still uses its local copies).
```json
{ "items": [ { "image_id": "img_1", "filename": "a.jpg", "url": "https://<project>.supabase.co/storage/v1/object/sign/pipe-images/batches/...?token=...", "expires_in": 600 } ] }
```
- `items` in upload order (`image_id` = the same `img_<n>` as the upload response), one per uploaded photo, failed ones included.
- `url`: signed URL valid for `expires_in` seconds (`SIGNED_URL_SECONDS`, default **600 = 10 min**), generated on every request and never stored. Ask again for a fresh one after it expires. `null` when the photo is not stored (see above) or the object is missing from the bucket. Memory mode: a `data:<type>;base64,...` URL.
- 404 `batch not found`: unknown batch or a non-uuid id (any uuid form is accepted, as in confirm). 503 `storage error: <reason>` when Storage fails, 503 `database error: ...` as other endpoints.

### POST /api/counts/{batch_id}/confirm
Body (JSON):
```json
{
  "do_number": "DX26030043", "actual_amount": 41, "notes": "2 hidden at the back", "image_ids": ["img_1", "img_3"],
  "corrections": [{ "image_id": "img_1", "added": [[120, 340, 48, 47]], "removed": [0, 5] }]
}
```
- `image_ids` (optional): the photos the operator kept, using the `img_<n>` ids from the upload response; omitted = keep all. Photos not listed are marked `images.excluded = true` (migration `20261104_images_excluded.sql`, applied to Supabase "Capstone" 2026-12-01) and `model_total` is recomputed from the kept photos only. 422 if the list is empty or has an unknown id. `image_count` in records still counts all uploaded photos.
- `do_number`: required, trimmed, 1-64 chars (format OPEN, any text). `notes`: required, trimmed, 1-2000 chars. `actual_amount`: integer 0 to 100000 (2026-12-14). 422 `every photo failed, ...` when it is 0 and every kept photo has an `error`: nothing was counted. A hand count above 0 is accepted and the batch is flagged.
- 200 -> one **record** (shape below), status `confirmed`. 404 unknown batch (also a non-uuid id), 409 already confirmed, 422 empty DO/notes or negative amount.
- `corrections` (optional, max 10 entries, one per photo): per-box edits from the Result page, saved as training data. Omitted or `[]` = nothing changes.
  - `image_id`: an `img_<n>` id of a **kept** photo. `added` and `removed` both default to `[]`.
  - `removed`: pipe indexes (0-based, see upload response) -> that pipe row gets `removed = true`. Max 3000 (the model's `DETECTOR_MAX_DET`), no duplicates, each < that photo's `count`.
  - `added`: boxes `[x, y, w, h]` (same format as model boxes, format OPEN; numbers may be decimals, must be finite, `w`/`h` > 0). Each -> new pipe row `source = "user_added"`, `confidence = null` (the operator is not a model score), `removed = false`, `position = null`. Max 500 per photo.
  - 422 if: unknown or not-kept `image_id`, duplicate `image_id` entries, index out of range or duplicated, box not 4 finite numbers or `w`/`h` <= 0, over the size limits. Everything is checked before anything is written.
  - Corrections do **not** change `actual_amount` (what the operator typed) or `model_total` (model count of kept photos).
  - Real-model adapter rule: `count` must equal `len(pipes)` (the removed-index range check uses `images.model_count`).

### GET /api/counts?status=&q=&limit=&offset=
- `status`: `draft` | `confirmed` | `flagged` (confirmed and actual != model), omit for all.
- `q`: matches DO number or operator id, case-insensitive substring; only letters, digits, space and `-` are used (other characters are dropped). Max 64.
- `limit` 1-100 (default 20), `offset` >= 0 (default 0). Newest first.
Response: `{ "items": [record], "total": 57 }` (`total` = all rows matching the filter, before paging).

Record:
```json
{
  "batch_id": "uuid", "created_at": "2026-11-04T03:12:00Z", "operator_id": "OP-7",
  "do_number": "DX26030043", "image_count": 3, "model_total": 42, "actual_amount": 41,
  "variance": -1, "status": "confirmed", "flagged": true,
  "notes": "2 hidden at the back", "confirmed_at": "2026-11-04T03:15:00Z"
}
```
`variance` = actual_amount - model_total, `null` while draft. Draft rows have `do_number`, `actual_amount`, `notes`, `confirmed_at` = `null`.

### GET /api/stats
```json
{ "detections_today": 12, "confirmed_total": 40, "correction_rate": 0.25, "failed_images_today": 1 }
```
- "today" = the calendar day in Asia/Bangkok (server side).
- `detections_today`: batches created today (any status). `confirmed_total`: all confirmed batches.
- `correction_rate`: share (0-1) of confirmed batches where actual != model; `null` when nothing is confirmed.
- `failed_images_today`: photos uploaded today with an `error`.
- No accuracy number until there is ground truth (OPEN, see plan app-flow).

### GET /api/stats/daily?days=7
Dashboard charts. `days` 1-31 (default 7), else 422. Same 503 as other endpoints when the DB is not configured / errors.
```json
{ "days": [ { "date": "2026-11-03", "detections": 5, "pipes_actual": 412, "confirmed": 4, "corrected": 1, "correction_rate": 0.25 } ] }
```
- Exactly `days` entries, oldest first, last one = today, zero-filled. `date` = Asia/Bangkok calendar day (same rule as `/api/stats`).
- `detections`: batches created that day (any status, drafts included).
- `pipes_actual`, `confirmed`, `corrected`: by `confirmed_at` day: sum of `actual_amount`, number confirmed, number confirmed with actual != model.
- `correction_rate`: corrected / confirmed (rounded to 4 places), `null` when confirmed = 0.
- Model vs actual chart: no extra endpoint, use `GET /api/counts?status=confirmed&limit=10`.

### Proposed earlier (replaced by the sections above)
- confirm body `{ "images": [{ "image_id", "final_count", "added", "removed" }] }` -> replaced by `corrections` above (no `final_count`: `actual_amount` is the operator's number).
- `GET /api/counts?limit=20` history list -> implemented above.

## Field status
| Field | Status | Question for ML team |
|---|---|---|
| box format | CONFIRMED 2026-12-15 (live check), implemented | `[x, y, w, h]` integers in pixels of the uploaded image, top-left origin (the adapter converts YOLO xyxy and clamps to the image) |
| confidence | CONFIRMED, implemented | 0-1, rounded to 2 decimals. The cut-off belongs to the model: its `best.json` (shown in `GET /health`), else `DETECTOR_CONF`. 0.45 for YOLO26s (lowest counting error on the valid split); 0.25 for YOLO11s v8 (Tang's hand-count sweep 2026-12-11, `docs/benchmarks/yolo-conf.md`) |
| crop_box | CONFIRMED 2026-12-15, implemented | computed by the API: the union of all pipe boxes (`null` with no pipes); the model gives none |
| circles vs boxes | CONFIRMED 2026-12-15 | boxes (YOLO detect) |
| label | implemented, optional | model class name: `c-shape pipe`, `circular pipe`, `no hole pipe`, `rectangular pipe` (YOLO11s v8 spells them `c`, `rectagular pipe`). Every class is counted. Returned but not stored in the database. The mock sends none |
| speed | measured, no agreed target | about 0.4 s per photo on a laptop CPU: a 3-photo upload of 1280x1280 photos is p50 1.24 s, p95 1.56 s locally and p50 1.26 s in the YOLO Docker image (`api/scripts/latency.py`, 10 runs). YOLO11s v8 at imgsz 1280: first request ~2-3 s (model load), then ~0.33-0.50 s per photo |
| method | implemented, sign-off by ML team | YOLO (Ultralytics), whatever `models/best.pt` + `best.json` hold (trained in `ml/`). Live-checked 2026-12-15 with YOLO11s v8; mock (OpenCV HoughCircles) kept for tests and Docker without weights |

Low-confidence threshold for "review this pipe" highlight: **OPEN** (record the agreed number here). Today `web/src/lib/detection.ts` `LOW_CONFIDENCE = 0.5`; with the real model at cut-off 0.25, live pipes between 0.25 and 0.5 exist (min 0.28 in the 2026-12-15 live check), so the highlight can fire, but it was not checked by eye.

Client-side quality thresholds (`web/src/lib/quality.ts`): **OPEN**, tune on real yard photos. Measured on a copy downscaled to 512px long side: `DARK_LUMA = 60` (mean Rec.601 luma below = dark), `BRIGHT_LUMA = 200` (above = bright), `BLUR_VARIANCE = 100` (3x3 Laplacian variance below = blurry). Upload compression (`web/src/lib/compress.ts`): long side 2048px, JPEG quality 0.8. If re-encoding is not smaller, the original file is uploaded as-is (may exceed 2048 px).

## Before using real Supabase
`api/supabase/migrations/20261104_init.sql`, `20261104_images_excluded.sql` and `20261109_pipes_position.sql` are **APPLIED** to Supabase "Capstone" (2026-12-01, via the Supabase connector). Without the last two, confirm with `image_ids` and every upload fail. Live smoke test against it passed 2026-12-01 (`plans/merge-api.md`).
`20261202_image_storage.sql` (columns `storage_path` / `stored_bytes` + private bucket `pipe-images`) is **APPLIED** to Supabase "Capstone" (2026-12-02, via the Supabase connector; verified: both columns nullable, bucket private, 15728640 bytes, jpeg/png/webp, 0 storage policies). Live smoke test of image storage against Supabase **passed** 2026-12-02 (`plans/image-storage.md`). Anonymous denial was not tested live.
Live smoke test with corrections (1 removed + 1 added) and history totals (model_total, actual_amount, variance, flagged, confirmed_at) **passed** 2026-12-03 against "Capstone" (`plans/confirm-and-history.md` T6).

## Planned migration: model counts and pipe type (NOT applied)
Nothing to do yet: no code uses these columns. The SQL file is added to `api/supabase/migrations/` together with that code.

| New column | Holds | Empty (`null`) when |
|---|---|---|
| `images.model_counts` | Each model's own count for the photo, e.g. `{"yolo26s-1280": 30}`. One key per model, so it also fits several models | Uploaded before the migration |
| `pipes.label` | Pipe type, e.g. `circular pipe` | Mock detector, boxes added by the operator, older rows |

```sql
alter table public.images add column model_counts jsonb check (jsonb_typeof(model_counts) = 'object');
alter table public.pipes add column label text check (length(label) between 1 and 64);
```

Tested after the four existing migrations on a temporary Postgres 16 (2026-12-13), not on Supabase.
**Order matters:** apply it to Supabase first, then merge the code. The other way round, every upload fails with `503`.
