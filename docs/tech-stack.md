# Tech stack (Tang: web + API)

Status: **agreed by Tang 3 Nov**: Figma (design), Vite + React + TS (web), FastAPI (API), Supabase (DB + image storage).
Rule of thumb: boring, free, well-documented tools. The innovation goes in the counting flow, not the stack.

## 1. Architecture
```
[Figma] --design--> [Web app (Tang)]   [RN app (Guy)]
                           \               /
                REST + JSON (HTTPS), types generated from OpenAPI
                                  |
                          [FastAPI (Tang)] --> detector adapter --> YOLO (launcher) / mock (tests, Docker)
                                  |  (service key, server only)
                    ┌─────────────┴──────────────┐
           [Supabase Postgres]           [Supabase Storage]
     batches, images, pipes, corrections   compressed images (private bucket)
```
Apps never talk to Supabase directly for writes. Everything goes through FastAPI, so the API is the single source of truth for both web and RN.

## 2. Picks per layer
| Layer | Pick | Why | Alternative |
|---|---|---|---|
| UI design | **Figma** | wireframes -> hi-fi -> clickable prototype; team + professor can comment; specs for the coder | pen + paper |
| Web | Vite + React + TypeScript + Tailwind | fast setup, phone-browser friendly, same React mindset as Guy's RN | Next.js |
| Charts | `recharts@3.10.1` (lazy chunk) + `react-is@19.3.1` pin | Dashboard charts; recharts alone resolves react-is 17, broken on React 19 | hand-rolled SVG |
| Fonts | `@fontsource` IBM Plex Sans Thai + JetBrains Mono | self-hosted, demo room may be offline | Google Fonts CDN |
| Dialog / toast | hand-rolled ConfirmDialog + Toast | no shadcn AlertDialog / sonner deps for 2 small components | shadcn AlertDialog, sonner |
| Web state/data | TanStack Query | upload status, retries, caching | fetch + useState |
| Camera/upload | `<input type="file" accept="image/*" capture multiple>` | every phone browser, multi-image (P3) | `getUserMedia` (later, live guidance P1) |
| Client compression | canvas -> JPEG (quality 0.8, long side 2048 px) resize before upload; the phone file is sent unchanged if the JPEG is not smaller | smaller uploads on factory Wi-Fi (P5) | browser-image-compression |
| Pre-capture guidance v1 | brightness (mean pixel) + blur (edge variance) on a small canvas copy | no ML needed | OpenCV.js |
| API | FastAPI + Pydantic | same language as the model team, auto docs at `/docs` | Node |
| DB + storage | **Supabase** (Postgres + Storage), `supabase-py` from FastAPI | one service, real SQL for the report, dashboard to show the professor, MCP connector for Claude Code | Firebase |
| Shared types | `openapi-typescript` from FastAPI's `/openapi.json` | web + RN can't drift from the API | hand-written |
| Mock detector | OpenCV `HoughCircles` in `api/app/detector.py` | real-ish circles from real photos = a working baseline; ML model replaces it later | random fake data |
| Real detector (YOLO) | Model: YOLO11s `models/best.pt` (Game's Drive "v8", gitignored, sha256 in `decisions.md` 2026-12-10). `ultralytics-opencv-headless` 8.4.x + torch 2.15 CPU (AGPL-3.0) in a separate `api/requirements-model.txt`; launcher/local only, installed by `demo/spds_live.py` when `models/best.pt` exists (`DETECTOR=yolo`); NOT in `requirements.txt` / Docker / tests (mock there). Settings: `DETECTOR_CONF` 0.25, `DETECTOR_IMGSZ` 1280, `DETECTOR_MAX_DET` 1000, `agnostic_nms`. Launcher sets `YOLO_OFFLINE=1` (no Ultralytics usage events / Sentry). Live with Supabase since 2026-12-15 (YOLO plan Task 6) | team's YOLO11s model; headless variant so it does not replace the API's `opencv-python-headless` cv2; AGPL OK for the capstone, company rollout needs compliance or a licence | plain `ultralytics` (pulls `opencv-python`) |
| Server compression | OpenCV (already a dependency, no Pillow) re-encode in `api/app/store_codec.py`: `STORE_FORMAT` jpeg (default) / webp / original, `STORE_QUALITY` 80; keep rule if not smaller | P5, measurable, no new dependency | Pillow -> WebP |
| Quality proof (P5) | SSIM + PSNR with numpy + OpenCV (`api/scripts/compression_benchmark.py`), original vs compressed | numbers for the report, no scikit-image | visual check |
| Docker Compose | `docker-compose.yml`: `api` + `web` services | a friend runs the whole demo with one command, no keys (API uses `DEMO_MEMORY`) | run uvicorn + npm by hand |
| API image | `python:3.12-slim` + uvicorn :8000 | small, same Python as dev | full python image |
| Web image | `node:20-alpine` build -> `nginx:1.27-alpine` | static bundle served by nginx, tiny final image | `vite preview` |
| nginx proxy | serves the web on 8080, proxies `/api/` and `/health` to `api`, `client_max_body_size 160m` | same origin = no CORS; 10 x 15 MB uploads fit | CORS config |
| Phone on LAN | Vite dev server `--host` + dev proxy (`/api`, `/health` -> API on `127.0.0.1`, on when `SPDS_API_PROXY` is set); launcher `spds_live.py --phone` / "SPDS phone" shortcut prints the PHONE URL (PC's Wi-Fi IP). Plain http, so the phone uses the native camera via the file picker | API + secret key stay on localhost, same origin = no CORS; used for the C4 phone run 2026-12-07/08 | API on 0.0.0.0 + CORS; tunnel (HTTPS) |
| Tests | Vitest + RTL (web), pytest + TestClient (API) | standard | Jest |

## 3. Supabase setup (draft, apply via migration in week 2-3)
Tables:
| Table | Key columns |
|---|---|
| `batches` | id, created_at, created_by, status (`draft`/`confirmed`), total_count |
| `images` | id, batch_id, storage_path (null = not stored), original_bytes, stored_bytes (null = not stored), width, height, crop_box, quality_flags, model_count |
| `pipes` | id, image_id, box, confidence, source (`model`/`user_added`), removed (bool) |

`final_count` per image = pipes where removed = false. User corrections are kept (source/removed), never overwritten, so they double as training data (P6 idea).

Storage: private bucket `pipe-images`, path `batches/<batch_id>/<images.id>.<ext>`, where `ext` is the type of the stored bytes: `jpg` after the default server re-encode (`STORE_FORMAT=jpeg`), or the received file's own type (`jpg` / `png` / `webp`) under the keep rule or `STORE_FORMAT=original`. Clients get short-lived signed URLs from the API (the web Result page still uses its local copies).

The bucket and the columns `images.storage_path` + `images.stored_bytes` come from `20261202_image_storage.sql`: **APPLIED** to "Capstone" 2026-12-02; live smoke passed 2026-12-02.

Rules:
- `SUPABASE_URL` + `SUPABASE_SERVICE_ROLE_KEY` live only in `api/.env` (gitignored). The service-role key never goes into `web/`, Figma, docs or chat.
- Turn on Row Level Security on every table even though only the API writes (defence if a key leaks later).
- Schema changes = SQL migration files in `api/supabase/migrations/`, never click-edits in the dashboard without a migration.
- Free projects can pause after inactivity and have size limits. Check the current limits on Supabase's pricing page, and open the dashboard before any demo.
- Who owns the Supabase project (Tang or Hymn as backend head)? **OPEN**, confirm with Hymn.

## 4. Figma setup
- One team file "SPDS", pages: `01 Wireframes`, `02 UI`, `03 Prototype`, `04 Handoff`.
- Demo screens (M1, 8 Nov): Capture/Upload (multi) -> Upload status -> Result (crop + boxes + count) -> Correct (tap +/-) -> Confirm -> History.
- Use Auto Layout + a tiny style set (colors, text sizes, 44-48px touch targets) so it maps 1:1 to Tailwind.
- Share the frame link with Guy so the RN app looks the same.
- Handoff to Claude Code: the `designer` agent turns a frame (Figma link via the Figma MCP server if you've connected it, otherwise an exported PNG in `docs/design/img/`) into `docs/design/<screen>.md`.

## 5. Hosting (demo / team testing, decide in week 4)
| Part | Option |
|---|---|
| Web | Netlify or Vercel (free, deploy from GitHub) |
| API | Render / Railway / Fly.io, or laptop + tunnel for the 30 Nov self demo |
| DB/storage | Supabase (cloud already) |

## 6. Idea bank for the professor's "study case" (P6), pick max 1
- **Human-in-the-loop learning** (recommended): every correction stored in `pipes` = labelled data for the ML team. Fits "Adaptive AI".
- **Two-stage counting**: crop the stack first (P4), count only inside the crop.
- **Panorama/stitching** (OpenCV Stitcher), only if the professor confirms P2 means this.

## 7. Open
- Supabase project owner + who gets dashboard access (Tang / Hymn)
- Guy's RN app calls the same FastAPI? (assumed yes)
- ~~Where the real model runs (inside FastAPI, or a separate ML service)~~ For now inside FastAPI, in-process behind the detector adapter (YOLO plan, live 2026-12-15); a separate ML service or GPU = backlog
