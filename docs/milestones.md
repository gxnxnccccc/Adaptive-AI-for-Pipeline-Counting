# Milestones (source: Tang's Google Calendar + Plan sheet, 2 Nov 2026)

Copied 2026-12-01 from the retired `repo/` clone; M5 updated to `plans/merge-api.md`. Rule 2 (Figma frame first) is superseded by `decisions.md` 2026-11-04.

Today's work = the NEXT unfinished milestone, nothing later. Demo item numbers refer to `requirements.md`.

| ID | Date | What | Done when | Demo items |
|---|---|---|---|---|
| **M1** | Sun 8 Nov | **Figma wireframes + API contract draft. No app code.** | 6 wireframe frames in Figma (`01 Wireframes`: Capture/Upload, Upload status, Result, Correct, Confirm, History). `docs/api-contract.md` sent to Game/Opor/Hymn with the OPEN questions. Panorama question sent to the professor | none (design + contract) |
| M2 | Sun 15 Nov | Scaffold `web/` + `api/`. Multi-image capture/upload with per-image status. Mock endpoint | Pick 5 photos on a phone, see per-image status, mock API answers | 1, 2 |
| M3 | Sun 22 Nov | Mock result: cropped image + boxes + count, tap add/remove, confirm/submit | Full flow works on a real phone | 3, 4, 5 |
| M4 | Sun 29 Nov | Guidance v1 (brightness/blur), compression v1, history list, demo rehearsal | Rehearsed run, problem log current | 5, 6, 7 |
| DEMO | Mon 30 Nov | Self checkpoint, prototype with mock detector | | all |
| M5 | Sun 20 Dec (DONE 2026-12-11) | One API codebase (`docs/plans/merge-api.md`, Option A: keep main, port uuid normalisation + retry-safe confirm + smoke script), Supabase DB live, image storage, compression benchmark (SSIM/PSNR) | One codebase, all tests green, committed; live Supabase test passed. Status: DONE 2026-12-11 (`plans/m5-close.md`). Done: one codebase + Supabase DB live (2026-12-01), storage bucket `pipe-images` (2026-12-02), server compression C5 (live smoke 2026-12-10, stored/original ~0.44), C7 phone run + code freeze (2026-12-10, DO66862658357 confirmed, stored <= original), C6 SSIM/PSNR benchmark (2026-12-11, `docs/benchmarks/compression.md`, jpeg-80 PASS; limit: re-saved phone photos, not camera originals, waived by Tang) | backlog |
| M6 | Sun 31 Jan (DONE 2026-12-15) | Real model output integrated | Status: DONE 2026-12-15 (`plans/yolo-detector.md`, all 6 tasks): YOLO11s v8 behind the detector adapter (`DETECTOR=yolo` via the launcher, conf 0.25, imgsz 1280, mock for tests/Docker); live check on `main` against Supabase "Capstone": 2 batches confirmed with the real model, corrections saved, SQL verified. Open: which classes count (ask Game), speed target, web 0.5 highlight check | backlog |
| M7 | Sun 28 Feb | Real-pipe tests with company photos | | backlog |
| M8 | Sat 28 Mar | Finalize system + report | | backlog |

## Capacity before M1
Blocks (08:30-11:30): Tue 3 Nov, Wed 4 Nov. Hong Kong trip 5-7 Nov = no blocks. Sun 8 Nov 10:30-11:30 = review. So about 7 h + 1 h.
Realistic M1 = Figma wireframes + a tightened api-contract. Don't start coding before M2.

## Rules
- Don't build a later milestone's items before the current one is done.
- A new screen needs its Figma frame (+ `docs/design/<screen>.md`) before the coder starts.
- Web vs React Native for the demo is decided: **web** (Guy does React Native).
