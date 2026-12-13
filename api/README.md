# api/
FastAPI backend. Run: see [../README.md](../README.md).

Docs: [overview](docs/overview.md), [security review](docs/security-review.md), [CI/CD](../docs/ci-cd.md), [work log](docs/worklog.md), [handoff](docs/handoff.md).

| Path | What |
|---|---|
| `app/main.py` | App, CORS, error handlers |
| `app/detector.py` | Detector adapter. Mock (OpenCV circles) now, real model later |
| `app/repo.py` | The only file that imports supabase-py. `InMemoryRepo` is used in tests |
| `app/routes/` | `counts.py` (upload, confirm, records), `stats.py` |
| `supabase/migrations/` | SQL files. All 4 are applied to Supabase "Capstone" (as of 2026-12-02). Never edit an applied file, add a new one |
| `tests/` | pytest |

Config in `api/.env` (gitignored, copy `.env.example`). Without Supabase keys the API still starts; storage endpoints return 503 "database not configured". Demo mode: `DEMO_MEMORY=true` with no keys = in-memory storage (single worker, lost on restart, no 503). `GET /health` shows `storage`: `supabase` / `memory` / `none`. Never commit `.env`; the secret key stays server-side only.

## Smoke test (live, manual)
Checks the real API end to end: health, upload (3 photos + 1 non-image file, which must come back with a per-image `error` while the request is still 200), confirm, second confirm = 409, history search, stats. Prints PASS/FAIL per step, exits 1 on any FAIL.

```powershell
cd api
.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000        # terminal 1
powershell -ExecutionPolicy Bypass -File scripts\smoke.ps1            # terminal 2
# options: -Base http://127.0.0.1:8000  -Dir ..\samples  -Count 3
```

With `storage: supabase` (see `/health`) it **writes real rows**: one confirmed batch, operator `smoke`, DO number `SMOKE-<timestamp>`. Then paste `scripts\smoke_check.sql` into the Supabase SQL editor, replace `BATCH_ID_HERE` with the printed `batch_id`, and check the rows. To clean up, uncomment and run the `delete` at the bottom of that file (images and pipes cascade). With `DEMO_MEMORY=true` and no keys, nothing is saved.

Troubleshooting: a 409 on a confirm retry after a timeout or lost response means the first confirm already saved; reload the record instead of retrying.

## Compression benchmark (manual)
Measures what the stored photo loses (SSIM, PSNR) and saves (bytes) per JPEG/WebP setting; writes `compression.csv` and `compression.md`. No server, no `.env`. `--note` is required (say what the photos are), `--no-count` skips the mock detector. Never commit the photos (`samples/` is gitignored).

```powershell
.venv\Scripts\python -m scripts.compression_benchmark --dir ..\samples --note "<what the photos are>" --out ..\docs\benchmarks
```
