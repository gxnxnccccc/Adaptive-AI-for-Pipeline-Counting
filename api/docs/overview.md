# API overview

FastAPI backend for counting steel pipes in photos. For the full-stack team: [API guide](../../docs/api-guide.md). Details: [api-contract.md](../../docs/api-contract.md). Live docs: `http://localhost:8000/docs`.

## Flow
```
web / client ──> routes/counts.py, routes/stats.py ──> detector.py  (mock: OpenCV circles | yolo: models/best.pt)
                                                   └─> repo.py      (Supabase | in memory) ──> store_codec.py
```
1. `POST /api/counts` saves a **draft** batch with the model's count per photo. A bad photo gets its own `error`; the request still succeeds.
2. The operator reviews, then `POST /api/counts/{id}/confirm` adds the DO number, actual amount, notes and box corrections.
3. `flagged` = confirmed with an actual amount that differs from the model's total.

## Endpoints
| Method and path | What |
|---|---|
| `GET /health` | `status`, `storage` (`supabase` / `memory` / `none`), `detector`, and the models in use with `up` / `down` |
| `POST /api/counts` | Upload 1-10 photos, 15 MB each |
| `GET /api/counts` | History: `status`, `q`, `limit`, `offset` |
| `GET /api/counts/{id}/images` | Short-lived photo URLs |
| `POST /api/counts/{id}/confirm` | Confirm a draft (once) |
| `GET /api/stats`, `GET /api/stats/daily?days=` | Dashboard numbers (Bangkok calendar days) |

If `demo/site` (or `SPDS_SITE`) exists, the API also serves the web app.

## Settings
Environment variables, or `api/.env` (copy `.env.example`). Defaults are in `app/config.py`.

| Variable | Default | Meaning |
|---|---|---|
| `SUPABASE_URL`, `SUPABASE_SECRET_KEY` | empty | Real storage. The key is server-only |
| `SUPABASE_BUCKET` | `pipe-images` | Private photo bucket |
| `DEMO_MEMORY` | `false` | With no keys: keep data in RAM instead of answering 503 |
| `CORS_ORIGINS` | `["http://localhost:5173"]` | JSON list |
| `MAX_FILES_PER_REQUEST`, `MAX_FILE_BYTES` | `10`, 15 MB | Upload limits |
| `SIGNED_URL_SECONDS` | `600` | Photo URL lifetime |
| `STORE_FORMAT`, `STORE_QUALITY` | `jpeg`, `80` | Re-encoding of stored photos |
| `DETECTOR` | `mock` | `yolo` needs `MODEL_PATH` and `requirements-model.txt` |
| `MODEL_PATH` | `models/best.pt` | YOLO weights (not in git). Name, threshold and image size are read from the `.json` next to it |
| `DETECTOR_CONF`, `DETECTOR_IMGSZ`, `DETECTOR_MAX_DET` | from `best.json`, else `0.45`, `1280`; `3000` | YOLO tuning. Set here, they win over the model's file |
| `OPENCV_IO_MAX_IMAGE_PIXELS` | 100 MP in Docker | Read by OpenCV; must be set before the process starts |

`.env.example` also lists `SUPABASE_PUBLISHABLE_KEY` and `SUPABASE_JWKS_URL`; the API does not read them.

## Run and test
Commands: [CLAUDE.md](../CLAUDE.md). Live smoke test and compression benchmark: [README](../README.md).

Latency, memory against Supabase (two servers, from `api/`):
```powershell
$env:DEMO_MEMORY="true"; $env:SUPABASE_URL="none"    # terminal 1: "none" overrides api\.env (an empty value would not)
.venv\Scripts\python -m uvicorn app.main:app --port 8001
.venv\Scripts\python -m uvicorn app.main:app --port 8002                     # terminal 2, uses api\.env
.venv\Scripts\python -m scripts.latency --base http://127.0.0.1:8001 http://127.0.0.1:8002 --dir ..\samples
```
The Supabase side writes real draft batches (operator `latency`); the script header shows how to delete them. With the mock detector an upload is dominated by detection (about 5 s per photo), so compare the two `GET` rows, or wait for YOLO.

Real YOLO model, hosted on this PC for now: put `best.pt` and its `best.json` in `models/` at the repository root (gitignored; [how to install a model](../../ml/README.md#put-a-model-in-the-slot)), then
```powershell
docker build --build-arg YOLO=1 -t spds-yolo .
docker run -p 127.0.0.1:8000:8000 -e DETECTOR=yolo -e MODEL_PATH=/models/best.pt -v ${PWD}/models:/models:ro spds-yolo
```
`/health` then lists the model as `up`. Without the file the container exits with "model file is missing". Without Docker: `pip install -r requirements-model.txt` in `api/.venv`, then `DETECTOR=yolo`.

To hand the app over as one file with the model inside, see [Company package](../../docs/company-package.md).
