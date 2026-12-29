# API guide for the full-stack team

How to build the app on top of the pipe counting API: what to send, what to show, and what is kept.
Every example was captured from the running API on 2026-12-13.

- **This guide** is the place to start. Edge cases and design history are in the [API contract](api-contract.md).
- **Live reference:** run the API and open `http://localhost:8000/docs`. You can try every call there.
- **TypeScript types:** with the API running, `npm run gen:types` in `web/` rebuilds them from `/openapi.json`.

> **There is no login yet.** Anyone who can reach the API can read and confirm everything. Keep it on a private network until authentication is added.

## How it fits together

```
Operator                  App                              API                        Model slot
takes photos  ─────────>  POST /api/counts  ───────────>   saves a draft  <───────>   counts pipes
checks the boxes  <─────  shows photos, boxes, count  <─
fixes mistakes  ───────>  POST /api/counts/{id}/confirm ─> saves the final count
                          GET /api/counts, /api/stats  ──> history and dashboard
```

The model is a black box. The ML team can replace it and **nothing in the app changes**: same calls, same fields.
So never hard-code a model name, a threshold or a list of pipe types. Read them from the responses.

## Run it on your machine

From `api/`, after the one-time setup in [api/CLAUDE.md](../api/CLAUDE.md):

```powershell
$env:DEMO_MEMORY="true"
.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

This uses the **mock detector**, so you don't need the model file. The response shape is the same, but the counts are not real and `label` is `null`.
With `DEMO_MEMORY` and no Supabase keys, data is lost when the API restarts.

A web app on another address must be listed in `CORS_ORIGINS` (default `["http://localhost:5173"]`).

## Calls at a glance

| Screen | Call | Use |
|---|---|---|
| Upload | `POST /api/counts` | Send photos, get boxes and counts. Saves a draft |
| Result | `POST /api/counts/{batch_id}/confirm` | Save the operator's final count. Works once per batch |
| History | `GET /api/counts` | List and search batches |
| History detail | `GET /api/counts/{batch_id}/images` | Temporary links to the photos |
| Dashboard | `GET /api/stats`, `GET /api/stats/daily` | Numbers and charts |
| Monitoring | `GET /health` | Is the API up, how many models are in use, which are down |

## 1. Upload photos

`POST /api/counts` as `multipart/form-data`.

| Field | Required | Rules |
|---|---|---|
| `images` | yes | 1 to 10 files; repeat the field for each file. Up to 15 MB each. JPEG, PNG or WebP |
| `operator_id` | no | Up to 64 characters. Default `unknown` |

```js
const form = new FormData()
for (const file of files) form.append('images', file)
form.append('operator_id', 'OP-7')
const res = await fetch(`${API}/api/counts`, { method: 'POST', body: form })
```

Do not set `Content-Type` yourself: the browser has to add the boundary.

Response `200` (pipe lists shortened):

```json
{
  "batch_id": "b230f317-3b1a-4b94-a33d-6f97a1835368",
  "images": [
    {
      "image_id": "img_1", "filename": "front.jpg", "count": 30,
      "crop_box": [181, 208, 939, 738],
      "pipes": [
        { "box": [569, 208, 139, 191], "confidence": 0.79, "label": "rectangular pipe" },
        { "box": [452, 261, 137, 191], "confidence": 0.77, "label": "rectangular pipe" }
      ],
      "quality": { "brightness": "ok" }, "original_bytes": 181004, "error": null
    },
    {
      "image_id": "img_3", "filename": "notes.txt", "count": null,
      "crop_box": null, "pipes": [], "quality": null, "original_bytes": 5,
      "error": "cannot decode image: not a valid image file"
    }
  ]
}
```

**Show**

| Field | What to do with it |
|---|---|
| `count` | The model's count for the photo. `null` when the photo failed |
| `pipes[].box` | Draw it. `[x, y, width, height]` in pixels of the uploaded photo, from the top-left corner. Scale it to the size on screen |
| `pipes[].confidence` | 0 to 1. Highlight low values so the operator checks them first. The web app uses below 0.5; that limit is not final |
| `pipes[].label` | Pipe type, or `null`. Every type counts towards the total |
| `crop_box` | The area holding all pipes; zoom to it. `null` when there are none |
| `quality.brightness` | `ok`, `dark` or `bright`. Suggest a new photo when it is not `ok` |
| `error` | Show it on that photo: unreadable file, file too large, or the model failed on it. **One bad photo does not fail the request**: the status is still `200`, even when every photo failed, so check every photo. To try a failed photo again, send it in a new upload |

**Keep in the app until the operator confirms:** `batch_id`, each `image_id`, and the order of `pipes`.
A pipe has no id of its own: its position in the list (from 0) is how you refer to it later, so never sort or filter that list.

Boxes match the photo exactly as you uploaded it. If the app shrinks the photo first, draw on the shrunken one.

## 2. Confirm the count

The operator removes wrong boxes, adds missed pipes, and enters the final number. Then:

`POST /api/counts/{batch_id}/confirm` as JSON.

```json
{
  "do_number": "DX26030043",
  "actual_amount": 66,
  "notes": "1 hidden at the back",
  "image_ids": ["img_1", "img_2"],
  "corrections": [
    { "image_id": "img_1", "added": [[120, 340, 48, 47], [200, 340, 48, 47]], "removed": [0] }
  ]
}
```

| Field | Required | Rules |
|---|---|---|
| `do_number` | yes | Delivery order number, 1 to 64 characters |
| `actual_amount` | yes | The operator's final number, 0 to 100000. `0` is refused (`422`) when every kept photo failed |
| `notes` | yes | 1 to 2000 characters |
| `image_ids` | no | Photos to keep. Left out = all. Photos you leave off the list stop counting |
| `corrections` | no | One entry per kept photo. **Always send it when the operator edits boxes: it is the training data for the next model** |
| `corrections[].removed` | no | Positions in `pipes`, from 0. Up to 3000 |
| `corrections[].added` | no | New boxes, same format as `box`. Up to 500 |

Response `200`, a **record**:

```json
{
  "batch_id": "b230f317-3b1a-4b94-a33d-6f97a1835368",
  "created_at": "2026-12-13T09:15:57.095950Z", "operator_id": "OP-7",
  "do_number": "DX26030043", "image_count": 3,
  "model_total": 65, "actual_amount": 66, "variance": 1,
  "status": "confirmed", "flagged": true,
  "notes": "1 hidden at the back", "confirmed_at": "2026-12-13T09:15:58.133910Z"
}
```

- The API does **not** work out `actual_amount` from the corrections. Show *model count − removed + added* as a guide, and send the number the operator enters.
- `variance` is `actual_amount − model_total`. `flagged` means the two differ.
- `image_count` includes failed and left-out photos.
- A batch can be confirmed once. Turn the button off while the request is running, so a double tap cannot send it twice.

## 3. History

`GET /api/counts?status=flagged&q=dx26&limit=20&offset=0`

| Parameter | Values |
|---|---|
| `status` | `draft`, `confirmed` or `flagged`. Left out = all |
| `q` | Part of a delivery order number or operator id. Up to 64 characters |
| `limit`, `offset` | Paging. `limit` is 1 to 100, default 20 |

Returns `{ "items": [record, ...], "total": 57 }`, newest first. `total` counts every match, so use it for the page numbers.
In a draft, `do_number`, `actual_amount`, `variance`, `notes` and `confirmed_at` are `null`.

`GET /api/counts/{batch_id}/images` returns the photos:

```json
{ "items": [
  { "image_id": "img_1", "filename": "front.jpg", "url": "https://...", "expires_in": 600 },
  { "image_id": "img_3", "filename": "notes.txt", "url": null, "expires_in": 600 }
] }
```

Links stop working after `expires_in` seconds (10 minutes). Don't save them; ask again each time.
`url` is `null` when the photo was not stored. The saved boxes cannot be read back through the API yet.

## 4. Dashboard

`GET /api/stats`

```json
{ "detections_today": 1, "confirmed_total": 1, "correction_rate": 1.0, "failed_images_today": 1 }
```

`GET /api/stats/daily?days=7` (1 to 31 days), oldest first, with empty days filled with 0:

```json
{ "days": [
  { "date": "2026-12-13", "detections": 1, "pipes_actual": 66, "confirmed": 1, "corrected": 1, "correction_rate": 1.0 }
] }
```

- Days follow Bangkok time. Other times in the API are UTC, so convert them for display.
- `correction_rate` is the share (0 to 1) of confirmed batches where the operator changed the total. It is `null` when nothing is confirmed: show "no data", not 0%.
- It is **not** the model's accuracy. Don't label it that way.

## 5. Monitoring

`GET /health`

```json
{
  "status": "ok", "storage": "supabase", "detector": "yolo",
  "models_total": 1, "models_up": 1,
  "models": [
    { "name": "yolo26s-1280", "status": "up", "error": null, "conf": 0.45, "imgsz": 1280 }
  ]
}
```

| What you get | What it means | What to show |
|---|---|---|
| No answer | The API is down or still starting. Loading the model takes a few seconds or more | API offline |
| `status: "degraded"` | The API runs, but at least one model is down. Photos may come back with an `error` | Warning, with the names of the models that are down |
| `models[].status: "down"` | That model's last detection failed. `error` gives the type; details are in the API log | Red next to the model |
| `detector: "mock"` | No real model is in use, and `models_total` is 0 | "Demo mode: counts are not real" |
| `storage: "none"` | No database is set up. All other calls answer `503` | Warning |
| `storage: "memory"` | Data is lost on restart | Warning outside demos |

- **The HTTP status is always `200` while the API runs**, so alerts must read `status` in the body.
- A model's status comes from its last detection; `/health` does not run a test count. A model that is down shows `up` again after the next photo that works.
- `models` is a list so that more can be added later. Today it holds one. Loop over it, and don't assume its length.
- If the model file is missing or broken at startup, the API does not start at all.

## What the backend receives and keeps

| Data | Comes from | Kept? | Where |
|---|---|---|---|
| Photo | App | Yes, re-encoded as JPEG when that is smaller or when it carries camera metadata. Photos that fail or are over 15 MB are not stored | Private bucket `pipe-images` |
| Filename, size in bytes, upload order | App | Yes | `images` |
| Operator id | App | Yes, as sent. It is not checked | `batches` |
| Count, average confidence, crop box, brightness, error | API | Yes, per photo | `images` |
| Box and confidence of each pipe | Model | Yes | `pipes`, `source = model` |
| Pipe type (`label`) | Model | **No**, only in the upload response | |
| Name of the model that counted | API | **No**, only in `/health` | |
| Delivery order number, final amount, notes, time confirmed | App | Yes | `batches` |
| Removed boxes | App | Yes: the pipe is marked `removed`, never deleted | `pipes` |
| Added boxes | App | Yes | `pipes`, `source = user_added` |
| Photos left out at confirm | App | Yes: marked `excluded`, never deleted | `images` |

- The app should not write to the database or the bucket directly. The secret key stays on the API server.
- Nothing is deleted automatically, drafts included. How long to keep photos is still to be decided.
- Stored photos carry no GPS or other camera metadata: the API removes it before storing.
- **Recommended next:** store the model name with each batch and the type with each pipe. Without them you cannot tell which model made a count, or compare models on real work. It needs a database migration, so it is not done yet ([planned SQL](api-contract.md#planned-migration-model-counts-and-pipe-type-not-applied)).

## Errors

Errors come as JSON with a `detail` field, except `500`.

| Status | When | What the app should do |
|---|---|---|
| `404` | Unknown `batch_id` | Say the batch was not found |
| `409` | Batch already confirmed | Reload it; don't send again |
| `413` | More than 10 files | Split the upload |
| `422` | A field is missing or wrong | Show the message by the field |
| `500` | A bug in the API. Plain text, and nothing was saved. A model failure is not a `500`: see `error` under Upload | Say the count failed and offer a retry |
| `503` | Database or storage problem | Say it is unavailable and offer a retry |

`detail` has two forms, so handle both:

```json
{ "detail": "batch already confirmed" }
```
```json
{ "detail": [ { "type": "missing", "loc": ["body", "notes"], "msg": "Field required" } ] }
```

If the app and API are on different addresses, the browser can report a `500` as a network error.

## Planned, not built yet

Don't build against these until they appear in this guide:

- A "needs review" mark per photo with the reason, so operators only check doubtful photos.
- Up to three models that vote: a pipe counts when at least two of them find it. You would still get one count and one list of boxes; the models would appear in `models`.
- Storing each model's count and the pipe type ([planned SQL](api-contract.md#planned-migration-model-counts-and-pipe-type-not-applied)).
- Login. `operator_id` would then come from the account instead of the app.

Questions about fields or behaviour go to the API owner. If you need a new field, ask before working around it.
