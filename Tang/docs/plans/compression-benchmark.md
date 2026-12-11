# Plan: compression-benchmark (last open part of M5)

Goal: measure how much image quality the stored photo loses (SSIM, PSNR) and how many bytes it saves, for the current setting and WebP, with one command. | Requirement: P5 "Compress stored images, visible quality must match the original (prove with SSIM/PSNR)" (`requirements.md`; "SSIM/PSNR proof still missing"); backlog "SSIM/PSNR benchmark report"; `milestones.md` M5.

Branch: `tang/compression-benchmark`, cut from `main` **after** `tang/image-storage` is committed and merged. Nothing here touches its files; the doc updates in task 6 do, so they wait for that merge.

**TL;DR: the code can be built now, but P5 cannot be ticked with the photos we have. `samples/1.jpg` and `3.jpg` are drawings of circles, not photos (see Facts). Update 2026-12-03: a first real run is done, but all 5 photos were saved from a Discord chat (Tang), so 0 originals; need 5 camera originals (taken by Tang himself or sent untouched: USB, Google Drive, or as a file) and one re-run with the locked limits (OPEN 1).**

## Status: DONE 2026-12-11 with a waiver (tasks 1-6 closed; P5 ticked with the limit "re-saved phone photos, not camera originals", Tang 2026-12-11)
| Part | Status |
|---|---|
| Close 2026-12-11 | Tang: "Close C6 as is". The "5 camera originals" criterion (task 5, OPEN 1) is WAIVED by Tang on 2026-12-11. Final run (plan `m5-close` Task 2) on the existing 5 photos (3 at 3060x4080, 2 at 1108x1477; re-saved copies, camera Exif empty), neutral names photo_01..05: 35 rows, `docs/benchmarks/compression.csv` sha256 dfc4c9fd50b0b94e..., floor check met, md note says "NOT camera originals"; numbers identical to the 2026-12-10 run; reviewer re-run byte-identical (CSV + md), PASS, no private data. jpeg-80 PASS on every photo (worst 0.9612 / 38.17). Server format = `jpeg` 80 confirmed (`jpeg-80>jpeg-80` 0.9611 / 38.10 PASS; `jpeg-80>webp-80` 0.9455 FAIL). `docs/benchmarks/` committed now (supersedes `m5-close` D2). 5 new photos brought 2026-12-11 were not used (not camera originals, dataset-like 512x512 exports) |
| Approval | Tang approved tasks 1-4 on 2026-12-02 ("Yes, tasks 1-4") after being shown the OPEN defaults. Limits LOCKED by Tang 2026-12-02 ("Lock and run"), after being shown the photo facts but no results (OPEN 2, 5, 8, 9) |
| Tasks 1-4 | DONE: tester PASS, reviewer PASS, re-review PASS. Test-first (tests by the tester, implementation by the coder). 121 benchmark tests and 348 in the full API suite passed (full suite re-run by the main session) |
| Ruff | `ruff check .` is not clean because of an old I001 in `app/main.py` (not from this work); scripts and tests are clean |
| Dry run (task 4) | 5 drawings: 30 rows, exit 0, two identical CSV hashes (24b2107d...), 62-70 s per run; `1.jpg` jpeg-80 = 36.700 dB / 0.98051. The report prints "NOT P5 evidence" (0 of 5 photos over 2048 px) |
| Task 5 (real run) | FIRST RUN DONE 2026-12-02 (see "First real run"), not complete: all 5 photos were saved from a Discord chat (Tang, 2026-12-03), so 0 originals; need 5 camera originals (taken by Tang himself or sent untouched: USB, Google Drive, or as a file) and one re-run with the locked limits. P5 stays open. Reviewer: numbers PASS; wording re-review PASS 2026-12-02. SECOND RUN 2026-12-10 (plan `m5-close` Task 2, 7 settings, 35 rows, CSV sha256 0c8660d0..., reviewer re-run identical): the 5 photos were re-saved copies of the same chat-app photos (no camera Exif), numbers identical to the first run to 4 decimals; still NOT P5 evidence. `docs/benchmarks/compression.{csv,md}` now hold this run |
| Task 6 (docs) | WAITS for task 5 and for image storage to be merged (separate commits) |
| Check 2026-12-10 (plan `m5-close` Task 6) | Tasks 5 and 6 stay OPEN: neither is about server compression or the live proof. Task 5 needs 5 camera originals (= `m5-close` Task 2 / C6); task 6 is the P5 tick + docs after task 5. Server compression (C5) and the phone run (C7) are done and logged in `plans/m5-close.md`; the `tech-stack.md` OpenCV row and `decisions.md` D3-D9 from task 6's list were already written there (Task 5) |
| Branch | Code was built in the `tang/image-storage` working tree (uncommitted: new files plus `api/README.md`); it still has to move to `tang/compression-benchmark` |

## First real run, 2026-12-02 (NOT P5 evidence, NOT a decision)
Results: `docs/benchmarks/compression.{csv,md}` (uncommitted), CSV sha256 f762034d... First run and reviewer re-run matched (d8fdab1b...); only the note column changed after that. 2026-12-03: re-run with a note saying the photos came from a Discord chat; CSV sha256 now 4858c2f6...; all 30 rows identical except the note column, no number changed. 30 rows, 0 skipped. Limits as locked: SSIM >= 0.95, PSNR >= 35 dB.
| Setting | Quality | Worst encode SSIM | Worst encode PSNR | Bytes vs jpeg-80 |
|---|---|---|---|---|
| jpeg-80 (current) | PASS | 0.9612 | 38.17 | 1.000 |
| jpeg-90 | PASS | 0.9742 | 40.65 | 1.457 |
| webp-80 | PASS | 0.9534 | 38.36 | 0.610 |
| webp-90 | PASS | 0.9735 | 41.38 | 1.059 |
| jpeg-80>webp-80 | FAIL | 0.9455 | 36.41 | 0.615 |

- Tool recommendation by the locked rule: plan a switch to webp-80. **Not a decision:** margin 0.0034 SSIM, and SSIM below jpeg-80 on all 5 photos. (2026-12-11: this refers to the WEB canvas encode (webp-80 row), not the server; backlog idea only, `requirements.md`.)
- Total loss on the 3 big photos, jpeg-80 mean: 0.9178 / 34.30 dB (reported, not gated, OPEN 3).
- Mock counts (9-14 per photo) come from the mock detector: not evidence.
- Reviewer: numbers PASS, independent recompute matches; wording FAIL twice, note fixed and re-run; re-review PASS 2026-12-02.
- Reviewer, non-blocking: with the keep rule the 2 small photos would be sent as source at jpeg-80 (webp-80 ratio 0.633 with it); small photos flatter the averages.

## Question for the report
"Does the photo we store match the original visibly (P5), how much storage does it save, and would WebP do better than the current JPEG 0.8?"
The answer is a table per setting, the pass/fail against a threshold fixed before the real run, and a one-line recommendation: keep JPEG 0.8, or plan a switch.

## Facts checked 2026-12-02
| Fact | How |
|---|---|
| OpenCV 5.0.0 wheel 5.0.0.93, numpy 2.5.4. No Pillow, scikit-image or SciPy | ran in `api/.venv` |
| `cv2.PSNR` exists, but returns 361.2 (not infinity) for identical images. No SSIM: no `cv2.quality`, no name containing "ssim" | ran |
| JPEG + WebP encode and decode work in this build; AVIF is not built in | ran, build info |
| A ~10-line numpy/OpenCV SSIM gives 1.0 for identical images and 9.999e-05 for black vs white (= the closed form) | ran a throwaway copy |
| `samples/1..5.jpg`: all 1200x900, 184-186 KB, baseline JPEG 4:2:0, no EXIF. First quantisation values match libjpeg quality about 88 (inferred) | ran |
| `1.jpg` and `3.jpg` are computer-drawn circles (8 x 11 = 88), not photos. 2, 4, 5 not viewed; same size, tables and PSNR pattern | looked at 1 and 3 |
| Detector is still the mock (`api/app/detector.py`, Hough, works on a copy <= 1280 px). It returns 18 on `1.jpg` (88 drawn), about 1.7 s per call | read + ran |
| Chrome 158 (headless, Windows) canvas JPEG 0.8 vs `cv2.imencode` JPEG 80: same quantisation tables, same 4:2:0, **decoded pixels identical**, file size differs (36,906 vs 38,194 bytes; 36,432 with `IMWRITE_JPEG_OPTIMIZE`) | ran on ONE 320x240 generated image, no resize |
| Chrome canvas WebP 0.8 vs cv2 WebP 80: close, not identical (31,226 vs 30,778 bytes; PSNR to the source 19.278 vs 19.276 dB) | same one image |
| `scripts/` next to `app/` is not copied into the Docker image and not in the `build:demo` trigger list | read |

What the samples mean: 1200 px is below the 2048 cap, so **the resize step never runs on them**; they are already lossy JPEG, so a score against them understates the loss against a camera original; flat drawings do not behave like rust, shadow and texture. They are good for a dry run only, not evidence for P5.

## Method
**Reference and equal dimensions.** Decode the original with `cv2.imdecode(IMREAD_COLOR)`: call it O. Resize O to the `compress.ts` target size (long side <= 2048, never upscale, JS rounding `floor(x + 0.5)`) with `INTER_AREA`, kept lossless in memory: call it R. Encode R, decode it: call it E.

| Score | Compared | Same size because | Answers |
|---|---|---|---|
| **Encode loss** (main) | E vs R | both at target size | what the JPEG/WebP setting costs |
| **Total loss** | E upscaled to O's size (`INTER_CUBIC`) vs O | E is scaled back | what resize + encode cost against the original |

If O is already <= 2048, R = O and both scores are equal. The `resize-only` row (R, no lossy encode) separates the resize share.

**Settings (6 rows per photo; 7 since 2026-12-09: plan `m5-close` task 1 added `jpeg-80>jpeg-80`, server JPEG re-encode of a web upload, never recommended).**
| Name | What | Why |
|---|---|---|
| `resize-only` | R, lossless | floor: loss from the resize alone (bytes not reported) |
| `jpeg-80` | JPEG 80, 4:2:0 | **current setting** |
| `jpeg-90` | JPEG 90 | is 80 too low? |
| `webp-80` | WebP 80 from R | client-side WebP |
| `webp-90` | WebP 90 from R | higher-quality WebP |
| `jpeg-80>webp-80` | WebP 80 made from the decoded `jpeg-80` | what **server-side** WebP would really do today (second lossy pass, because the API receives JPEG) |

JPEG 80 and WebP 80 are different scales: compare bytes at equal or better SSIM, not by the number.

**Metrics per row:** source and target width x height, PSNR (BGR, dB, `inf` when identical), SSIM (below), source bytes, encoded bytes, ratio to source, ratio to `jpeg-80`, `kept_original` (the `compress.ts` rule: encoded >= source, so the source would be sent), mock count on R (PNG) and on the encoded bytes, `count_changed`.
**SSIM:** grayscale, 11x11 Gaussian sigma 1.5, K1 0.01, K2 0.03, L 255, 5 px border dropped, mean. Standard definition (Wang et al. 2004, cited from memory: verify before it goes in the report). Grayscale SSIM does not see colour loss; PSNR on BGR does.
**Count column:** the detector is a mock. `count_changed` shows only whether the mock is sensitive to the encoding. It is **not evidence about the real model**; re-run at M6. Both output files must say this.

**Output:** `docs/benchmarks/compression.csv` (one row per photo x setting) and `docs/benchmarks/compression.md` (table per setting: mean and worst PSNR/SSIM for both scores, mean bytes, ratios, counts changed, pass/fail; plus note, date, cv2/numpy versions, limits). Photos appear as `photo_01` + first 8 of the SHA-256: no file names, no paths, no pixels. No per-run timestamp in the CSV, so a re-run on the same photos is byte-identical.

**One command** (from `api/`, no server, no `.env`, no network):
```
.venv\Scripts\python -m scripts.compression_benchmark --dir ..\samples --note "<what the photos are>" --out ..\docs\benchmarks
```
`--note` is required and printed at the top of both files' summary (md) / in a `note` column (csv). `--no-count` skips the detector.

## "Good enough" (assumption, not from a source)
- **Quality:** encode-loss SSIM >= 0.95 **and** PSNR >= 35 dB on **every** photo (worst, not mean). These are project assumptions with no citation. They were proposed after seeing the synthetic dry-run numbers (jpeg-80: 0.980 / 36.7 dB; webp-80: 0.986 / 40.6 dB), so Tang had to fix them **before** the real run: LOCKED 2026-12-02 ("Lock and run"), before any real result; not to be moved after the run.
- **Switch rule:** WebP is recommended only if it passes on every photo **and** is >= 20% smaller than `jpeg-80`, measured on total bytes over all photos; if several WebP settings qualify, the report lists them all, no preference. LOCKED 2026-12-02 (20% = the same bar the web uses to show a saving).
- Total loss is reported, not gated (OPEN 3).

## Limits to state in the report
- JPEG: cv2 matched Chrome pixel for pixel on one small generated image. Not checked: photos, other Chrome versions, Safari, Firefox, Android. File sizes differ by a few percent.
- Resize is **not** matched: the browser uses canvas `drawImage`, the benchmark uses `INTER_AREA`. Not measured.
- WebP: cv2 is close to Chrome, not identical. Some browsers may not encode WebP from canvas at all (not checked).
- SSIM/PSNR are numbers, not a human test. cv2 ignores colour profiles (assumed).

## Tasks
Skill: `test-driven-development` on 1-3 (tester writes the failing test, coder makes it pass), `karpathy-guidelines` always.

1. [x] **Metrics + resize, test first.** DONE 2026-12-02. `target_size`, `psnr`, `ssim` in plain numpy/OpenCV. Tests: SSIM identical = 1.0 (1e-9); black vs white = `C1/(255^2+C1)` (1e-9); two constant images = `(2ab+C1)/(a^2+b^2+C1)`; one 11x11 image against a hand-written loop over the same window weights (1e-9); symmetric; drops as JPEG quality goes 95 > 80 > 40; different sizes raise `ValueError`. PSNR: constant offset 10 = 28.131 dB (1e-3), identical = `inf`. `target_size` gives the same results as `web/src/lib/compress.test.ts` (4000x3000, 3000x4000, 800x600, 2048x100, 3001x1999 @1000, 10000x1 @100). | files: `api/scripts/compression_benchmark.py` (new), `api/tests/test_compression_benchmark.py` (new) | done when: tests shown failing first, then `cd api && .venv\Scripts\python -m pytest -q tests/test_compression_benchmark.py` passes; `ruff check .` clean except the old I001 in `app/main.py`; `api/requirements.txt` unchanged.

2. [x] **Matrix for one photo, test first.** DONE 2026-12-02. `run_photo(bytes) -> list of 6 rows` with both scores, bytes, ratios, `kept_original`, counts through `app.detector.detect` (injectable, so tests use a stub). Tests on generated images only: a 3000x2000 image gives E at 2048x1365 and both scores computed; a 400x300 image has encode loss == total loss; `resize-only` encode loss is `inf` / 1.0; `jpeg-80>webp-80` is encoded from the decoded JPEG, not from R; `kept_original` is true when the encoded file is not smaller; undecodable bytes raise `ValueError`. | files: same two | done when: pytest passes; full API suite still passes; the script imports nothing from `app` except `app.detector` (grep).

3. [x] **CLI + CSV + Markdown, test first.** DONE 2026-12-02. The command above. Skips and lists unreadable files; exit 1 with a clear message on a missing or empty folder. Tests with `tmp_path`: both files written; CSV has photos x 6 rows; two runs give an identical CSV; no source file name or path in either file; the md holds the note, the mock-detector warning, the thresholds marked "assumption", and the pass/fail per setting. Add 4 lines to `api/README.md` (command, photos never committed). | files: same two + `api/README.md` | done when: pytest passes and `ruff check .` is clean except the old I001 in `app/main.py`; the command on a temp folder of generated images writes both files.

4. [x] **Dry run on the synthetic samples (check only, not committed).** DONE 2026-12-02 (numbers in Status). Run with `--dir C:\Users\Admin\Desktop\Capstone\repo\Tang\samples --note "SYNTHETIC drawings, dry run" --out <temp folder>`. Do not copy the samples. | files: none | done when: 30 CSV rows; two runs identical (`fc.exe` or hash); `jpeg-80` PSNR is within 0.1 dB of 36.7 on `1.jpg` and SSIM within 0.005 of 0.9805 (from the planner's throwaway probe, with R = O because 1200 < 2048); run time noted; `git status` shows no new image and nothing under `docs/benchmarks`.

5. [x] **DONE 2026-12-11 with a WAIVER: "5 camera originals" waived by Tang 2026-12-11 ("Close C6 as is"); closed on the 5 re-saved photos, limit stated in the report (see Status "Close 2026-12-11"). Real run (FIRST RUN DONE 2026-12-02, limits locked before it; needs 5 camera originals (taken by Tang himself or sent untouched: USB, Google Drive, or as a file) and one re-run with the locked limits).** The first run used 5 real pipe photos from a folder outside the repo (no copy made, nothing to commit from it), so the `--dir` was that folder instead of `samples/`. The tool's floor check does NOT print "NOT P5 evidence" (5 photos, 3 over 2048 px), so the `--note` says it: all 5 were saved from a Discord chat (Tang, 2026-12-03), 0 originals. P5 stays open. Original plan: Tang puts >= 5 originals in `Tang/samples/` (gitignored), confirms the thresholds, then the command is run once and the two result files are committed. | files: `docs/benchmarks/compression.csv`, `docs/benchmarks/compression.md` | done when: >= 5 confirmed camera originals (changed 2026-12-02 from ">= 5 photos"), at least 3 with a long side > 2048 px (printed in the CSV); the reviewer re-runs the command and gets the same CSV; `git check-ignore samples/x.jpg` matches and `git diff --cached --name-only` lists no image.

6. [x] **DONE 2026-12-11 (scribe): P5 ticked with the limit (jpeg-80 PASS on every photo); `decisions.md` 2026-12-11 (close C6 with re-saved photos, commit `docs/benchmarks/`, server `jpeg` 80 confirmed); thresholds, no-new-dependency and the OpenCV `tech-stack.md` row were already logged (2026-12-02 / 2026-12-09-10); WebP: web-side canvas WebP is a backlog idea only; `milestones.md` M5 DONE; `problem-log.md` row. Docs (scribe, after task 5 and after image-storage is merged).** Tick P5 only if `jpeg-80` passes on every photo (else log the failing numbers and leave it open); `decisions.md` (thresholds, no new dependency, WebP recommendation); `tech-stack.md` "Quality proof" row (numpy/OpenCV, not scikit-image) and "Server compression" row (Pillow is not installed); `milestones.md` M5 (marked DONE although the benchmark was open); `problem-log.md` (sample files are drawings). | files: those docs | done when: each change links to `docs/benchmarks/compression.md`; reviewer PASS.

Order: 1 > 2 > 3 > 4 (no photos needed), then 5 > 6. Code is about 2 blocks.

## OPEN
1. **CLOSED 2026-12-11 by waiver (Tang, "Close C6 as is"): closed on the re-saved photos, limit stated in the report.** Answered 2026-12-03 for the first-run photos: none is an original;** Tang says all 5 were saved from a friend's message on a Discord chat. They passed through a chat app, so the scores may understate the loss on true originals (what Discord does to images was not checked). By inspection: 3 full-resolution (3060x4080, 3.15-3.59 MB, fine JPEG tables, EXIF holds only an orientation tag); 2 smaller and re-saved-looking (1108x1477, JFIF, no EXIF, 187-204 KB, coarser quantisation). **Originals = 0 of 5.** Need 5 camera originals (taken by Tang himself or sent untouched: USB, Google Drive, or as a file) and one re-run with the locked limits. (Corrected 2026-12-02: "3 camera originals with EXIF" was a wrong inspection by the main session, caught by the reviewer.) Original question: **Real photos** -> Tang (then Game/Opor/Hymn; the root `.gitignore` lists `/AI/test_pic`, so they may have some). Default: Tang takes 5-10 pipe-stack photos (or any stacked round objects) at full phone resolution, moved by USB or an original-quality upload, **not** LINE or Messenger (they may re-compress), as JPEG (HEIC support in this build was not checked). Without them, stop after task 4 and keep P5 open.
2. **LOCKED by Tang 2026-12-02 ("Lock and run"):** encode-loss SSIM >= 0.95 and PSNR >= 35 dB on every photo; still a project assumption without a source; not to be moved after the run. Original question: **Thresholds** -> Tang (ask Hymn/professor if a criterion exists). Default: SSIM >= 0.95 and PSNR >= 35 dB on every photo, labelled "project assumption", fixed before task 5.
3. **What "match the original" means** -> Tang/professor: the resized photo, or the full-resolution one? Default: gate on encode loss, report total loss next to it, and say plainly that the resize drops detail above 2048 px.
4. **SSIM implementation** -> Tang. Default: own numpy/OpenCV code + the known-value tests. Alternative: scikit-image (named in `tech-stack.md`), a new dependency that needs Tang's yes.
5. **ANSWERED 2026-12-02, default kept:** WebP must pass everywhere and be >= 20% smaller than `jpeg-80`, on total bytes over all photos (OPEN 9). Original question: **Switch rule for WebP** -> Tang. Default: passes everywhere and >= 20% smaller than `jpeg-80`; a switch is its own plan.
6. **Commit the result files?** -> Tang. Default: yes, CSV + MD only, real run only.
7. **Model input size** -> Game/Opor/Hymn: what resolution will the real model use? Default: leave 2048; the mock uses <= 1280.
8. **ANSWERED 2026-12-02, default kept:** the report lists all qualifying settings (no preference). Original question: **Several WebP winners** (reviewer item B): if more than one WebP setting passes, the rule gives no preference. -> Tang.
9. **ANSWERED 2026-12-02, default kept:** total bytes over all photos. Original question: **What the 20% WebP rule measures:** it uses total bytes over all photos (tester's choice). -> Tang to OK.
10. **Re-saved copies** of one photo count as distinct photos. -> Tang.
11. **The floors cannot tell drawings from photos**. -> Tang.

## Known, non-blocking
- "Mean bytes" ignores `kept_original`.
- `resize-only` mean PSNR shows `inf` in a mixed set.
- The md sentence "They were proposed after..." reads as if it also covered the 20% rule; only SSIM/PSNR were.

## Out of scope
Switching the stored format or the web setting; server-side compression; SSIM/PSNR on screen (`design-week.md`: Later); AVIF, other sizes or more qualities; matching the browser's resize; the report chart (`dataviz`, after task 5); real-model accuracy (M6); any Supabase, API, web or contract change.

## Risks
- **Main: 0 of 5 camera originals (2026-12-03: all 5 saved from a Discord chat).** Drawings and already-compressed files understate the loss; publishing them as P5 proof would be wrong. The first run of task 5 is done; completing task 5, and then task 6, still needs 5 camera originals (taken by Tang himself or sent untouched: USB, Google Drive, or as a file) and one re-run with the locked limits (OPEN 1). Task 6 also waits for the image-storage merge.
- Thresholds have no source, so a reviewer can challenge them. Report the raw numbers next to pass/fail.
- The mock counts poorly (18 of 88), so `count_changed` can flip for reasons unrelated to quality.
- Mock run time: about 1.7 s per call, 6 calls per photo (`resize-only` is the reference, + 5 settings), so roughly 2 min for 10 photos; a planner probe with ~40 calls on the samples did not finish in 120 s. `--no-count` is the fallback.
- WebP quality differs a little between libwebp versions; the md records the versions, so a re-run on another machine may not be byte-identical.
