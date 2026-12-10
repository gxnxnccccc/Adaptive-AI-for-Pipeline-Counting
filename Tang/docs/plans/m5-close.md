# Plan: m5-close (calendar C5 + C6 + C7)

Status: APPROVED 2026-12-09 (Tang: "Yes, defaults + commit", D1-D9 defaults). IN PROGRESS: Task 1 done 2026-12-09, Task 3 done 2026-12-10 (committed 1cdd3ac + be22549), Task 4 done 2026-12-10 (not committed). Task 5 DONE 2026-12-10 (C5 live proof: live smoke + read-only SQL + `npm run build:demo`). NEXT: Task 6 (C7 phone run + freeze, Wed 2026-12-16). Task 2: run done 2026-12-10 on re-saved copies, NOT camera originals -> stays OPEN until 5 camera originals are in `Tang/samples/` (gitignored). D4 = `jpeg` 80, PROVISIONAL (Tang, "Yes, jpeg 80", 2026-12-10). YOLO Task 1 merged (PR #17).

Goal: close milestone M5 = server-side compression of stored photos (C5), SSIM/PSNR result on 5 camera originals (C6), one full phone run on real DB + storage and a freeze (C7). | Requirement: P5 (`requirements.md`, "SSIM/PSNR proof still missing"), `milestones.md` M5, backlog "SSIM/PSNR benchmark report"

Branch: `tang/m5-close` (see D1). Weekdays 08:30-11:30 only. Target: all done Wed 2026-12-16. YOLO tasks 2-6 follow (`plans/yolo-detector.md` Schedule).
Not in scope: new features, web compression changes (`web/src/lib/compress.ts` stays 2048 px / JPEG 0.8), server resize, AVIF, Pillow, showing stored photos in History, Guy's RN app, real model.

## Facts (planner, code read 2026-12-09)
| Item | Value |
|---|---|
| Storage today | `api/app/repo.py` `_files_to_store()` picks the ext by magic bytes (`_ext`), stores `img["data"]` as received; `_upload()` (Supabase) and `InMemoryRepo.create_batch()` both set `stored_bytes = len(data)` |
| original_bytes | `api/app/routes/counts.py:61` = `len(data)` = bytes the API received (the web's pre-compression size is never sent) |
| Detector input | route calls `detector.detect(data)` on the received bytes, then passes the same bytes on as `data`. Detector decodes with `cv2.IMREAD_COLOR` |
| Shared path | `_files_to_store()` is used by BOTH Supabase and memory repo -> one change point, memory/Docker behave the same |
| Bucket | `pipe-images`, private, 15 MB, allows jpeg/png/webp (`CONTENT_TYPES`) |
| Benchmark | `api/scripts/compression_benchmark.py` on main (a606756): 6 settings per photo; `jpeg-80>webp-80` = what server WebP does to a web upload (2nd lossy pass). First run (chat-app photos, NOT evidence): `jpeg-80>webp-80` FAIL (worst SSIM 0.9455), 0.615x bytes of jpeg-80. No row for a server JPEG re-encode |
| Old results | `docs/benchmarks/compression.{csv,md}` = the chat-app run, untracked; numbers already copied into `plans/compression-benchmark.md` |
| Libraries | OpenCV + numpy only; Pillow NOT installed (`tech-stack.md` still says Pillow -> fix) |
| Web History | does not display stored photos (Result page uses local copies), so stored pixel size has no UI effect today |
| Live tools | `api/scripts/smoke.ps1` uploads files from `Tang/samples/` straight to the API (no web compression) + `smoke_check.sql` (read-only); it says "stored_bytes = original_bytes" -> must change |

## Design (C5)
| Topic | Choice |
|---|---|
| Settings | `STORE_FORMAT=original\|jpeg\|webp`, `STORE_QUALITY=80` in `config.py`. Default decided by Task 2 numbers (D4); `original` = today's behaviour byte for byte |
| Where | new pure module `api/app/store_codec.py`: `encode_for_storage(data) -> (bytes, ext)`; `_files_to_store()` calls it. `repo.py` stays the only supabase importer |
| Encode | decode with the SAME flag as the detector (`IMREAD_COLOR`), `cv2.imencode('.webp'/'.jpg', quality)`, no resize (boxes stay in stored pixels) |
| Keep rule | re-encoded `>=` received bytes -> store the received bytes with their real ext. Not decodable / not jpg-png-webp -> not stored (unchanged) |
| Detector | untouched; still runs on the received bytes -> counts identical |
| Bytes | `original_bytes` = bytes received by the API; `stored_bytes` = size of the stored object (`<=` original_bytes) |
| Type | path ext + content-type follow the STORED bytes (`.webp` / `image/webp`); old and new objects coexist (`image-storage` OPEN 1) |
| EXIF | re-encode drops it (privacy plus); keep-rule path keeps whatever was received |

## Tasks
1. [x] **Benchmark row for a server JPEG re-encode, test first.** DONE 2026-12-09: tester PASS + reviewer PASS; pytest 359 passed (was 353), ruff clean, requirements.txt unchanged, 2 CLI runs on synthetic images = identical CSV hash, `jpeg-80>jpeg-80` never recommended. Add setting `jpeg-80>jpeg-80` (JPEG 80 made from the decoded `jpeg-80`, = server JPEG re-encode of a web upload). It is NOT a WebP switch candidate. Update the test contract (SETTINGS list, "six rows" -> seven). | files: `api/scripts/compression_benchmark.py`, `api/tests/test_compression_benchmark.py` | done when: new tests fail first, then `cd api && .venv\Scripts\python -m pytest -q` all green; `ruff check .` clean (or only the known old I001); `_recommendation` never names `jpeg-80>jpeg-80`; `requirements.txt` unchanged
2. [ ] **C6 real run on 5 camera originals.** Tang copies 5 camera originals (own phone camera, sent untouched) into `Tang/samples/`. Orchestrator checks each file has an Exif APP1 segment and prints only counts (no names). Run `.venv\Scripts\python -m scripts.compression_benchmark --dir ..\samples --note "5 camera originals, Tang, 2026-12" --out ..\docs\benchmarks` (overwrites the chat-app files, D2). Reviewer re-runs. Tang reads the table and says the server default (D4). | files: `docs/benchmarks/compression.csv`, `docs/benchmarks/compression.md` | done when: 5 photos x 7 rows, >= 3 with long side > 2048 px, md has no "NOT P5 evidence" line; reviewer's re-run CSV is identical (hash); `git diff --cached --name-only` lists no image; Tang names the default in chat
   - Result 2026-12-10 (NOT ticked): Exif check before the run: 2 of 5 are 1108x1477 with no Exif, 3 are 3060x4080 with an Exif block but no camera make/model/date -> NOT camera originals; numbers identical (4 decimals) to the 2026-12-02/03 chat-app run = re-saved copies of the same photos. Tang: "Run on these anyway". Run on copies named photo1-5: 35 rows (5 x 7), CSV sha256 0c8660d0...; reviewer re-run identical (CSV hash + md byte-identical), recomputed worst values match. Worst encode SSIM / PSNR: jpeg-80 0.9612 / 38.17 PASS; webp-80 0.9534 / 38.36 PASS (0.610x); jpeg-80>webp-80 0.9455 / 36.41 FAIL; jpeg-80>jpeg-80 0.9611 / 38.10 PASS (1.000x bytes). md note says NOT camera originals, not P5 evidence. `docs/benchmarks/compression.{csv,md}` now hold this run. Still needs 5 camera originals; P5 not ticked
3. [x] **`store_codec.py`, test first (pure, no repo).** DONE 2026-12-10: tester PASS + reviewer PASS; pytest 387 passed (was 359), ruff clean, requirements.txt unchanged; `encode_for_storage` + `sniff_ext` (`repo._ext` moved here), 28 tests; EXIF orientation applied on decode = same pixel space as the detector (checked with Orientation=6). `encode_for_storage(data, fmt, quality) -> (bytes, ext)`. Tests on generated images: noisy 3000x2000 JPEG q95 -> webp and jpeg both smaller, ext right, decodes to the same width/height; already-small/flat image where re-encode is not smaller -> received bytes + original ext returned; `original` -> input returned unchanged; PNG input -> configured format; output has no `Exif` APP1 segment; undecodable or not jpg/png/webp -> ext `None` (= do not store, same as `_ext`). | files: `api/app/store_codec.py`, `api/tests/test_store_codec.py` | done when: tests fail first, then pass; full pytest + ruff green; no new import besides cv2/numpy
4. [x] **Wire into storage + config default.** DONE 2026-12-10: tester PASS + reviewer PASS; pytest 409 passed (was 387) also with `STORE_FORMAT` webp/original set in the shell; ruff clean; `test_image_storage.py` untouched (conftest pins it to `original`); memory-mode end-to-end: 4.1 MB upload stored as 1.8 MB JPEG, same 3000x2000, same count. `config.py` `store_format`/`store_quality` (default = Tang's D4 answer); `_files_to_store()` uses the codec. Tests with FakeStorage + memory repo: stored object smaller than the upload for a big JPEG; `stored_bytes == len(stored object) < original_bytes`; path ext + content-type = stored format; keep rule -> bytes identical to upload; detector spy receives the RECEIVED bytes and `model_count` is unchanged; Supabase mode and memory mode store identical bytes; `STORE_FORMAT=original` -> every existing `test_image_storage.py` test passes unchanged. | files: `api/app/config.py`, `api/app/repo.py`, `api/tests/test_store_compression.py` | done when: full pytest + ruff green; `test_image_storage.py` untouched and green; tester PASS + reviewer PASS
5. [x] **C5 live proof + contract.** Tang starts the API with Supabase keys; `api/scripts/smoke.ps1 -Count 3` (uploads camera originals from `Tang/samples/` directly). Orchestrator runs read-only SQL on "Capstone": new rows have `stored_bytes < original_bytes` and `storage_path` ending in the stored ext; `storage.objects` in `pipe-images` lists those paths with matching size. Update `smoke_check.sql` expectation, `api-contract.md` (original_bytes = received bytes, stored_bytes, ext/content-type follow the stored format, keep rule, EXIF), `tech-stack.md` (Server compression = OpenCV, Quality proof = numpy/OpenCV, no Pillow/scikit-image), `decisions.md` (D3-D9). `cd web && npm run build:demo` (api/app changed; commit `demo/site` only if it changed). | files: `api/scripts/smoke_check.sql`, `docs/api-contract.md`, `docs/tech-stack.md`, `docs/decisions.md` | done when: SQL output pasted in chat shows stored < original for every good image of the smoke batch and the objects exist; docs reviewed PASS
   - Prep 2026-12-10 (reviewer PASS, NOT ticked): `smoke_check.sql` query 2 comment fixed (no more `stored_bytes = original_bytes`); new read-only queries 5 (stored/original ratio + ext per image) and 6 (object count in `pipe-images`). `smoke.ps1` no longer prints file names or paths, prints image N + bytes, checks `original_bytes` = bytes sent (D8 proof); `-Dir` already existed. `api/.env.example` has `STORE_FORMAT` / `STORE_QUALITY`. `api-contract.md` section "Server compression and byte fields" (CONFIRMED), incl. the EXIF/GPS limit (note b). `tech-stack.md` OpenCV row. D3-D9 already in `decisions.md` (2026-12-09); D8/D9 now also written in api-contract / this plan
   - ~~Still open for Task 5: Tang's live smoke on Supabase with full-size photos + orchestrator's read-only SQL check, then `cd web && npm run build:demo`~~ (done 2026-12-10, see Result)
   - Result 2026-12-10 (DONE): live smoke on "Capstone", `smoke.ps1 -Count 3` with 3 full-size photos (3,151,172 / 3,585,117 / 3,560,262 bytes) + 1 non-image file, server default `STORE_FORMAT=jpeg`, `STORE_QUALITY=80`: ALL CHECKS PASSED (upload 200, `original_bytes` = bytes sent x3, signed URL download 200, confirm 200, second confirm 409, history, stats). Batch DO `SMOKE-20261210141029`, confirmed, model_total = actual_amount = 34. Read-only SQL: `stored_bytes` 1,373,294 / 1,596,146 / 1,568,471 -> ratio 0.436 / 0.445 / 0.441 (stored < original on all 3); `storage_path` ext `.jpg` on all 3; exactly 1 object in `pipe-images` per image, object size = `stored_bytes`; the non-image row has `error` set, `stored_bytes` null, no object. `npm run build:demo` in web/ OK (1.99 s). Per D9 the test batch rows stay in Supabase; Tang deletes the 3 photos in the bucket by hand
   - Scope note: C5 "stored smaller" is proven on full-size uploads (non-web client path). Phone/web uploads (already JPEG 0.8 / 2048 px) may hit the keep rule (stored == original), as the Risks section says, so Task 6 only needs `stored_bytes <= original_bytes`
   - Reviewer risk 2026-12-10: only 3 of the 5 photos in the samples folder are full-size; the 2 small ones hit the keep rule (ratio 1.000) and would fail "stored < original". So the live run uses a subfolder holding only the 3 full-size photos (`-Dir <subfolder> -Count 3`). Local check: `encode_for_storage(jpeg, 80)` gave ratio 0.436 on one full-size photo
6. [ ] **C7 phone run + M5 freeze.** Tang opens the "SPDS phone" shortcut (clone on `tang/m5-close`, Chrome/Safari on the phone): upload >= 3 photos -> result -> remove/add one box -> confirm a DO -> see it in History. Orchestrator SQL: batch confirmed, pipe rows corrected, images stored with `stored_bytes <= original_bytes`. Bugs found = fix only (coder -> tester -> reviewer), no features. Scribe: `milestones.md` M5 row (remove "DONE 2026-12-01", new done date + what closed it), `requirements.md` P5 tick only if `jpeg-80` and the chosen server setting PASS on every photo, `plans/compression-benchmark.md` tasks 5-6 done, `plans/image-storage.md` OPEN 1 closed, `problem-log.md` (chat-app photos; any phone bug). | files: `docs/milestones.md`, `docs/requirements.md`, `docs/plans/compression-benchmark.md`, `docs/plans/image-storage.md`, `docs/problem-log.md` | done when: Tang says the phone run is OK; SQL confirms; docs PASS; Tang pushes + opens the PR himself

## Schedule (blocks 08:30-11:30)
| Date | Work |
|---|---|
| Thu 12-10 | Tang: commit YOLO Task 1 (without `docs/benchmarks/`, D2), push, open PR; copy 5 camera originals; answer D1-D3, D5-D7; branch `tang/m5-close`. Task 1, then Task 2 run |
| Fri 12-11 | Task 2 reviewer re-run + Tang picks D4. Task 3 |
| Mon 12-14 | Task 4 (tester + reviewer) |
| Tue 12-15 | Task 5 live proof + docs |
| Wed 12-16 | Task 6 phone run, fixes, freeze. M5 DONE |
Slip rule: one extra M5 block takes Thu 12-17 and pushes YOLO by one day (YOLO plan has buffer to 12-30). If no camera originals by Fri 12-11: build Tasks 3-4 with default `jpeg`, run Task 2 the day photos arrive; Task 6 cannot tick P5 until then.

## Decisions needing Tang's yes
| # | Decision | Default (proposed) | Needed before |
|---|---|---|---|
| D1 | Branch base | `tang/m5-close` from main after the YOLO Task 1 PR is merged; if not merged by Fri 12-11 08:30, from main as is (expect a small `config.py` conflict at merge) | Task 1 |
| D2 | Chat-app results in `docs/benchmarks/` | not committed; overwritten by Task 2 (numbers stay in `plans/compression-benchmark.md`) | Thu commit |
| D3 | Add benchmark row `jpeg-80>jpeg-80` so a server JPEG default also has SSIM/PSNR proof | yes | Task 1 |
| D4 | Server default by the LOCKED limits (SSIM >= 0.95, PSNR >= 35 on every photo; WebP needs <= 0.8x jpeg-80 bytes) | `webp` 80 if `jpeg-80>webp-80` passes; else `jpeg` 80 if `jpeg-80>jpeg-80` passes; else `original` and C5 is not closable -> Tang decides | Task 4 |
| D5 | Settings `STORE_FORMAT` / `STORE_QUALITY`, OpenCV, no new dependency, no Pillow | yes | Task 3 |
| D6 | No server resize; decode like the detector | yes | Task 3 |
| D7 | Keep rule: not smaller -> store received bytes + real ext | yes | Task 3 |
| D8 | `original_bytes` = bytes received by the API (not the phone's file size) | yes, written in api-contract | Task 5 |
| D9 | Test batches/objects from Tasks 5-6 stay in Supabase; Tang deletes them by hand if wanted (orchestrator: read-only SQL only) | yes | Task 5 |

## Notes for later tasks (reviewer 2026-12-10)
- (a) Task 4: enforce quality 1-100 in config (pydantic `Field(ge=1, le=100)`); OpenCV silently clamps bad values.
- (b) Task 5: write the privacy limit in `api-contract.md`: EXIF/GPS dropped only on re-encode; keep-rule and `original` paths store the received bytes with EXIF.
- (c) Task 4 tests should pin: undecodable bytes with jpg/png magic are NOT stored under `jpeg`/`webp` (stored under `original`, as before).
- (d) PNG alpha / 16-bit / grayscale become 3-channel 8-bit (matches the detector). Note only.
- (e) Task 5 (tester + reviewer 2026-12-10, Task 4): fix `api/scripts/smoke_check.sql:10` (says `stored_bytes = original_bytes`; now stored is usually smaller); add `STORE_FORMAT` / `STORE_QUALITY` to `api/.env.example`; write `original_bytes` = bytes received (D8) + the EXIF limit (b) in `api-contract.md`. Optional test: images insert fails with jpeg on -> the `.jpg` path is removed.
- (f) PowerShell trap: `$env:SUPABASE_URL=""` deletes the variable, so the API falls back to the keys in `api/.env` and talks to Supabase. For a memory-only run set the values empty inside the process (or use `DEMO_MEMORY` with no keys). Found by the tester; it stopped before any upload, and SQL confirmed nothing reached "Capstone" (2 batches, 0 photos).

## OPEN
- None for the ML team. Thresholds have no source (Hymn/professor never gave one) -> stated as project assumption in the report.

## Risks
- **Phone path saves little with `jpeg`:** the web already sends JPEG 0.8 / 2048 px, so a server JPEG 80 re-encode may be only a few % smaller or hit the keep rule (stored == original). C5 "smaller" is then proven by Task 5 (camera originals, like a non-web client) and Task 6 only shows `<=`. Say this in the report; WebP would fix it only if `jpeg-80>webp-80` passes (it failed on the chat-app photos).
- **No camera originals in time** -> Task 2 and the P5 tick slip; code tasks continue (see slip rule).
- **Two lossy passes on web uploads + benchmark measures at 2048 px only:** non-web full-size uploads (RN app) get a single pass at full size, not measured. Listed as a limit, not fixed.
