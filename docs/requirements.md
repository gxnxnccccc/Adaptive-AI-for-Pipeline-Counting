# Requirements

Sources: Pipe_Detector_App_Documentation_Capstone.pdf, "Update งานเพิ่มเติม" doc (05/11/2026), Plan sheet.

## Core (from project doc)
- [x] Capture or upload photos of steel pipe stacks (= demo item 1 PASS 2026-11-09; ticked 2026-12-01; C4 phone run (`plans/phone-run.md`, real phone camera photos, phone on Wi-Fi -> "SPDS phone" on the PC, storage = supabase "Capstone"): 2026-12-07 home Wi-Fi, batch `2199af71-6af1-4700-a9f0-01ccd2801cbd` DO5646473 confirmed, 4 phone photos, 4 stored, 0 errors, 38/38; 2026-12-08 campus Wi-Fi, batch `c9f595e1-b0d8-4836-b64d-baf2df7f5439` DO5746464 confirmed, 2 phone photos, 2 stored, 1 excluded at review, 7 submitted; SQL verified. Native camera via the file picker; in-app live camera needs HTTPS)
- [x] Show detection + count result (mock detector; = demo items 2 + 3 PASS 2026-11-09; ticked 2026-12-01; real YOLO model live 2026-12-15, see Backlog "Real model integration")
- [x] User confirms and submits (`POST /api/counts/{batch_id}/confirm` + Result page; = demo item 5 PASS 2026-11-09 in memory mode; also works against real Supabase (live smoke 2026-12-01); ticked 2026-12-01; web flow live check 2026-12-03 (C3, browser, launcher API :8001, storage = supabase "Capstone"): upload 2 generated photos -> 1 removed + 1 added -> Submit DO WEB-SMOKE-0312 -> confirm 200, second confirm 409, history and Dashboard show confirmed 37/37 variance 0, SQL rows match; test batch deleted after. Not covered: real camera photos, real model, phone app. C4 2026-12-07/08: confirm + submit from a real phone browser on real Supabase, batches `2199af71` + `c9f595e1` confirmed (see line 1). Not covered now: real model, RN app, adding a box from the phone (proven on the PC in C3 and by the 2026-12-10 live smoke), HTTPS live camera. Phone run 2026-12-10 (C7, DO66862658357): 1 box removed on the phone, confirm saved 19 of model 20, flagged; SQL verified)
- [ ] Send data to backend / company DB over REST (JSON, HTTPS) (REST to own API works, live Supabase passed 2026-12-01; C4 2026-12-07/08: a real phone sent photos + confirm over plain http on the LAN (Vite dev proxy -> API on the PC's localhost) to Supabase "Capstone", batches `2199af71` + `c9f595e1`; company DB and HTTPS not done)

## Professor requests
- [ ] P1 Pre-capture guidance: move closer, more/less light, nothing blocking the camera (v1 done 2026-11-09: brightness + blur check only)
- [ ] P2 Panorama capture: **OPEN**, meaning unclear. Ask the professor before building
- [x] P3 Multiple photos per capture/upload (PASS 2026-11-09)
- [x] P4 After capture, show the cropped pipe-only area (so car exhaust pipes etc. are not counted) (PASS 2026-11-09)
- [x] P5 Compress stored images, visible quality must match the original (prove with SSIM/PSNR) (v1 done 2026-11-09: compression + sizes shown; server compression (C5, `STORE_FORMAT=jpeg` 80) stores files smaller than the originals (2026-12-10, live smoke, ratio ~0.44, `plans/m5-close.md` Task 5); phone run 2026-12-10 (DO66862658357): phone uploads through the web app stored smaller too (ratio 0.551 / 0.513); SSIM/PSNR (C6, 2026-12-11, `docs/benchmarks/compression.md`, reviewer PASS): worst encode loss jpeg-80 0.9612 / 38.17 dB and server re-encode jpeg-80>jpeg-80 0.9611 / 38.10 dB, both PASS the locked limits (SSIM >= 0.95, PSNR >= 35)) (limit: re-saved phone photos, not camera originals; Tang 2026-12-11)
- [ ] P6 Study case: try one new method that could become the project's innovation
- [ ] P7 Log every problem for the report -> `docs/problem-log.md`

## Demo scope (30 Nov, mock detector)
All 7 demo items working with the mock detector (2026-11-09); 2026-12-01: main's 3 migrations applied to Supabase "Capstone"; live smoke test against it passed 2026-12-01 (`plans/merge-api.md`).
1. [x] Multi-image capture/upload with per-image status (P3) (PASS 2026-11-09)
2. [x] Mock API returns count + boxes + crop box per image (PASS 2026-11-09)
3. [x] Result screen: cropped image, boxes, count (P4) (PASS 2026-11-09)
4. [x] Tap to add/remove a pipe, count updates (PASS 2026-11-09)
5. [x] Confirm + submit, stored by the backend, history list = Dashboard Recent 10 (PASS 2026-11-09)
6. [x] Guidance v1: brightness + blur check before upload (P1) (PASS 2026-11-09)
7. [x] Compression v1 on upload, original vs compressed size shown (P5) (PASS 2026-11-09)

UI: 4-page dark UI (Login, Processing, Result, Dashboard) complete and verified against mocked API on 2026-11-09; remaining: ~~apply Supabase migrations~~ (done 2026-12-01), keys, manual end-to-end on real DB, demo-room checks (projector contrast, offline fonts).

## Backlog (after 30 Nov)
- [x] Real model integration (done 2026-12-15, plan `yolo-detector`, all 6 tasks; tasks 1-5 tester + reviewer PASS, task 6 = Tang's live check: YOLO11s `best.pt` v8 behind the detector adapter, `DETECTOR=yolo` via the launcher, conf 0.25, imgsz 1280, mock kept for tests/Docker. Live check 2026-12-15 on `main` against Supabase "Capstone": 2 batches confirmed with the real model (3 photos 36 / 419 / 745 = 1200, conf 0.28-0.94; 1 photo with 1 box removed + 1 added, actual 36), SQL verified by the orchestrator. Limits: counts checked by hand on 2 photos only (Task 4); which of the 4 classes count = OPEN with Game; web 0.5 highlight not checked by eye)
- Push to company DB, auth, panorama, ~~SSIM/PSNR benchmark report~~ (done 2026-12-11, C6, see P5), usability test
- Image storage, known limits (plan `image-storage`, 2026-12-02):
  - No auth on `GET /api/counts/{batch_id}/images`: anyone who can reach the API can get the photo URLs
  - Non-web clients can send full-size originals, possibly with EXIF (with the default `STORE_FORMAT=jpeg` the server re-encode drops EXIF; it is kept only when the keep rule stores the received bytes or with `STORE_FORMAT=original`): tell Guy to compress in the RN app
  - Photos are uploaded to Storage one by one (sequential)
- Phone run follow-ups (plan `phone-run`, 2026-12-08):
  - ~~Upload page: the ✕ (remove photo) is disabled after detection by design (remove on the Review step, stored as excluded) but still looks clickable: hide it or show a hint~~ (done 2026-12-08: ✕ hidden after detection, branch `tang/locked-x`)
  - ~~`demo/site` (`build:demo`) not rebuilt after the `web/src` change (`lib/id.ts`); whoever rebuilds `demo/site` next picks it up~~ (done 2026-12-08: `npm run build:demo` on Windows, exit 0; bundle has `newId()` + the ✕ fix, 0 hits for `localhost:8000`, branch `tang/demo-site`)
  - ~~Delete the phone test batches (rows + storage photos) after the report screenshots (Tang, 2026-12-07)~~ (done 2026-12-09: 8 phone + PC test batches deleted with their images and pipes, storage photos deleted by hand by Tang; SQL check: 0 photos left in `pipe-images`, bucket still private, 2 batches kept)
- C7 phone run follow-ups (plan `m5-close` Task 6, 2026-12-10; not demo scope, not in M5 freeze):
  - Web: the per-photo "Remove" button is easy to mistake for "remove this box": label it "Remove photo" and/or ask for confirmation, and make the tap hint ("Tap a box to remove it, tap empty space to add a pipe") more prominent
  - Launcher: the phone URL is only printed in the launcher window and the operator did not know where to find it: show it more clearly (e.g. a README step or a bigger line)
- Compression idea (C6 benchmark 2026-12-11; idea only, out of M5 scope, no plan yet):
  - Web: encode the upload as WebP 80 in the browser canvas instead of JPEG 0.8 (benchmark webp-80 row: worst 0.9534 / 38.36 dB PASS, 0.610x bytes of jpeg-80). Limits: measured with cv2 WebP, which only approximates Chrome; some browsers cannot encode WebP from canvas (not checked). The server stays `jpeg` 80 (`jpeg-80>webp-80` FAILS, 0.9455)
- YOLO follow-ups (plan `yolo-detector` Task 5, 2026-12-11; ideas only, no plan yet):
  - Show the `max_det` cap warning in the app (today only a server WARNING log when raw YOLO boxes >= `DETECTOR_MAX_DET`); needs an API contract change (new response field)
  - Launcher: reject an invalid `DETECTOR` value (e.g. "foo") at once instead of after the ~90 s wait
- YOLO follow-ups (plan `yolo-detector` Task 6 live check, 2026-12-15; ideas / checks only, no plan yet):
  - Web: check by eye that the `LOW_CONFIDENCE` 0.5 "review this pipe" highlight shows on real-model pipes at 0.25-0.5 (they exist, min 0.28); agree the number (api-contract OPEN)
  - API: optional retry on 5xx from Supabase (a Supabase restart gave 526/544 once, problem log 2026-12-15)
- [x] Language switch TH/EN, top right, every page (Tang's request 2026-12-22; done 2026-12-25: web tests 264/264, all 4 pages checked in the browser in both languages)
- Pipe numbers follow-ups (found 2027-01-02; no plan yet):
  - Web: phone pages scroll sideways by 6 px at 375 px width, from the nav decoration `.glass-blobs` (`web/src/index.css:264`, inset -6px); existed before the pipe numbers change
  - Web: the zoom control covers a few pipe numbers at the bottom right at 100% zoom
- In-app live camera follow-ups (found 2027-01-02; no plan yet):
  - Web: with the phone held sideways (812x375) the preview is only about 154x115 px and the hint covers most of it; "1 taken" is hidden behind the shutter
  - Web: with the phone upright the preview crops the sides, so the photo contains more than the user sees
  - Web: a failed camera shot gives no message
  - Web: no warning when the camera stays at a low resolution (the phone refuses the large size or needs over 2 s; or the camera was lost and reopened, e.g. unplugged or taken by another app, and stays at its default size for the rest of that camera session), so a big load could still be undercounted
  - Web: when handed-over shots already fill the 10-photo limit, "Choose photos instead" still opens the picker, and anything picked is ignored without a message
  - Web: when the camera is lost, keyboard focus moves to Close, so a keyboard user pressing Space on the shutter could close the camera and lose the shots
  - Test: no automated test runs the real `CameraModal` inside `DropZone`; the "shots, then picker" order passed in a browser run on 2027-01-02
  - Web: the "no camera" screen does not say how many shots are kept (show "2 taken" there too)
  - Real-phone check over https, one Android + one iPhone: normal rear lens, photo about 3000 px or more on the long side, smooth preview, correct rotation, live picture not black, camera blocked or lost mid-session
