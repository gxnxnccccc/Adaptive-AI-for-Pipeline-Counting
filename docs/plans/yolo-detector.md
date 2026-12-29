# Plan: yolo-detector

Status: **DONE 2026-12-15** (all 6 tasks; ahead of the 2026-12-30 deadline). Tasks 1-5 merged to `main` (task 2 PR #20; model comparison -> keep v8, `DETECTOR_IMGSZ` 1280; `DETECTOR_CONF` 0.25 FINAL); task 6 live check + docs done 2026-12-15 on `tang/yolo-live` (Tang pushes + opens the PR)

Goal: replace the mock detector (OpenCV HoughCircles) with the team's YOLO model **inside the adapter only**, mock still selectable. | Requirement: backlog "Real model integration" (`docs/requirements.md`)

Branch: task 1 on `tang/yolo-detector` (PR #17, merged); task 2 on `tang/yolo-adapter` (from `main`, PR #20, merged); task 3 on `tang/yolo-launcher`; imgsz 1280 on `tang/yolo-imgsz` (2026-12-11); task 5 on `tang/yolo-real-test` (2026-12-11); task 6 docs on `tang/yolo-live` (2026-12-15). Deadline: **all done by Wed 2026-12-30** (Thu 12-31 = holiday; plan `m5-close` runs first, Tang 2026-12-09) (tester + reviewer PASS + scribe + Tang's live check). Weekdays 08:30-11:30 only.
Not in scope (backlog): real model in Docker, GPU, web UI for class labels, changing the web `LOW_CONFIDENCE` highlight, retraining, company DB.

## Facts (orchestrator 2026-12-09, code re-checked by planner 2026-12-09)
| Item | Value |
|---|---|
| Model | `best.pt`, 19,185,818 bytes, Ultralytics YOLO11s detect, ultralytics 8.4.x, imgsz 640, 100 epochs, seed 0; val saved in the v8 file: P 0.874 / R 0.787 / mAP50 0.757 / mAP50-95 0.563 (the 0.90 / 0.86 / 0.84 / 0.62 quoted on 2026-12-09 belong to Hymn's older copy, dataset v6, other val set, so not comparable) |
| Classes (4) | `c`, `circular pipe`, `no hole pipe`, `rectagular pipe` (typo is in the model) |
| Source | Game's Google Drive folder "v8" (= latest, Tang 2026-12-09): trained on dataset `Final-project-8`, saved 2026-06-17, ultralytics 8.4.69, sha256 `6cca917f693ff9e9bab2edecc5a2f15634ba83d0acf7c8935e57b7e83d6ae4ae`. Hymn's repo copy is a DIFFERENT, older model (dataset `Final-project-6`, 2026-06-15, 8.4.67), same size only because same architecture. Tang downloaded v8 himself 2026-12-10 |
| Licence | ultralytics = AGPL-3.0 |
| Contract to keep | `detect(bytes) -> {count, crop_box, pipes[{box:[x,y,w,h] ORIGINAL px, confidence 0-1}], quality}`; `count == len(pipes)` (confirm checks removed indexes against `images.model_count`) |
| Only caller | `api/app/routes/counts.py` `create_counts`: plain `def` (threadpool), catches **only `ValueError`** per image -> that image gets `error`, request still 200. Anything else = 500 for the whole upload |
| What is stored | `repo._image_rows` copies only `box` + `confidence` per pipe (+ source/removed/position). An extra `label` key is dropped -> no migration |
| Config | `api/app/config.py` pydantic `Settings(env_file=".env")`, no detector settings yet. NOTE: pytest also reads `api/.env`, so detector selection must NOT live in `api/.env` (tests would pick it up) |
| Deps | `api/requirements.txt` has opencv + numpy, no torch/ultralytics; `api/.venv` has neither (checked) |
| Docker | `api/Dockerfile` installs `requirements.txt` only, `DEMO_MEMORY=true` -> stays mock |
| Launcher | `demo/spds_live.py`: pip installs `api/requirements.txt` when its hash changes; starts uvicorn `--reload` from `api/` with `DEMO_MEMORY=true`; waits 90 s for `/health` |
| Web | `web/src/lib/detection.ts` reads `box` + `confidence` only; `LOW_CONFIDENCE = 0.5` ("review this pipe" highlight) is a DIFFERENT threshold, not touched here |
| Real photos | `Tang/samples/` does **not exist yet**. Tang copies his real yard photos (at least 5) into it into `Tang/samples/` (gitignored) |
| Repo clone state | SPDS clone is on `tang/test-batch-cleanup` with uncommitted `docs/plans/phone-run.md`, `docs/requirements.md`, untracked `docs/benchmarks/`. Tang commits/parks that before Block 1, else `git checkout` + launcher `git pull` stop |
| Hymn's server (ideas only, not called) | long side <= 1024, `predict(conf=0.25, imgsz=640)`, reads `boxes.xyxy/.conf/.cls`, numbers boxes by center y then x |

## Design
| Topic | Choice | Why |
|---|---|---|
| Selection | `DETECTOR=mock\|yolo` (default `mock`), `MODEL_PATH` (default `../models/best.pt`, relative to `api/`), `DETECTOR_CONF` (default **0.25 FINAL**, Tang "Keep 0.25" 2026-12-11 after Task 4; provisional since 2026-12-10; validated 0-1 `Field(ge=0, le=1)`; was 0.95, see D5), `DETECTOR_IMGSZ` **1280** (Tang 2026-12-11, was 640; validated `Field(ge=320, le=2048)` + multiple of 32; see "Model comparison 2026-12-11"), `DETECTOR_MAX_DET` 1000. Set by the launcher env, never in `api/.env` | tests + Docker stay mock with zero setup |
| Where | `detect()` dispatches to `_detect_mock()` (today's body, unchanged) or `_detect_yolo()`. Shared: `_decode`, `_brightness`, crop_box union | one adapter, same return shape |
| Input size | feed the full decoded BGR array; Ultralytics letterboxes to `DETECTOR_IMGSZ` (1280 since 2026-12-11) and returns xyxy in the **input image's** pixels = original pixels, so no scale-back. (If a pre-resize is ever added, divide by the scale like the mock does) | fewest conversions |
| Box | xyxy floats -> clamp to image -> `[x0, y0, x1-x0, y1-y0]` ints; drop w/h <= 0 | contract `[x,y,w,h]` ints |
| Classes | count all 4; NMS `agnostic_nms=True` so one pipe tagged as 2 classes is counted once; additive `label` per pipe (`Pipe.label: str \| None = None`), not stored | Tang skipped Q1 -> default, NOT confirmed by ML team |
| Order | sort pipes by box center (y, x) like Hymn | stable, human order; index = `pipes.position` |
| Load | once, lazily on first YOLO call behind a `threading.Lock`; `predict` also behind the lock | FastAPI runs sync routes in a threadpool; one shared Ultralytics model is not documented as thread-safe |
| Fail fast | `DETECTOR=yolo` + missing file / ultralytics not importable -> `RuntimeError` with a clear message naming `MODEL_PATH`, raised by `check_detector()` in the FastAPI lifespan at app startup (NOT at module import, so pytest collection is never broken), API does not start | a silent fallback to mock would show fake counts as real |
| Errors | undecodable/empty bytes -> `ValueError` (same as mock, per-image error); inference exceptions are NOT caught -> 500 + log | a crash inside torch is a server bug, not a bad photo; record in decisions |
| `/health` | add `"detector": "mock"\|"yolo"` (additive) | Tang/launcher see which detector runs |

## Tasks
1. [x] **Config + switch + ignores + model deps file.** Settings above in `config.py`; `api/requirements-model.txt` = `ultralytics-opencv-headless>=8.4,<8.5` only (was `ultralytics>=8.4,<8.5`; switched in Task 3, see decisions 2026-12-10) (NOT in `requirements.txt`/Docker); `Tang/.gitignore` += `models/` and `*.pt`; `/health` gets `detector`; `conftest.py` autouse fixture pins `settings.detector = "mock"`. | files: `api/app/config.py`, `api/requirements-model.txt`, `.gitignore`, `api/app/main.py`, `api/tests/conftest.py` | done when: `cd api && .venv/Scripts/python -m pytest -q` all green; `ruff check .` clean; `git check-ignore -v models/best.pt` prints the rule; `requirements.txt` byte-identical; `GET /health` -> `"detector":"mock"`
   - Result: done 2026-12-09: tester PASS + reviewer PASS; pytest 353 passed (was 348), ruff clean, requirements.txt unchanged, no torch installed, /health shows detector
2. [x] **YOLO adapter, test-first with a fake model** (no ultralytics needed). Move today's body to `_detect_mock` untouched; add `_detect_yolo` + lazy locked `_get_model()`; `Pipe.label` optional. Tests inject a fake model (`.predict()` returning `boxes.xyxy/.conf/.cls` numpy + `.names`): xyxy->xywh, clamp at edges, w/h<=0 dropped, sort (y,x), `count == len(pipes)`, crop_box = union, empty -> count 0 / crop_box None, `conf`/`imgsz`/`max_det`/`agnostic_nms` passed to predict, label from `names`, bad bytes -> `ValueError`, 2 threads calling `detect` -> no error; missing model file with `DETECTOR=yolo` -> `RuntimeError` message names the path. | files: `api/app/detector.py`, `api/app/schemas.py`, `api/tests/test_detector_yolo.py` | done when: new tests written first and fail, then pass; all old `test_detector.py` tests pass unchanged; full pytest + ruff green; `pip list` in `.venv` still has no torch
   - Result: done 2026-12-10 (a week ahead of 12-17; started after m5-close PR #19 merged, Tang "Start Task 2"), tester PASS + reviewer PASS, not committed. `detect()` dispatches mock|yolo; mock body moved byte-identical to `_detect_mock`; `_detect_yolo` (BGR numpy in, xyxy -> clamped int `[x,y,w,h]`, w/h<=0 dropped, sort by centre (y,x), label = `names[cls]`, crop_box = union, conf rounded 2 dp), lazy `_get_model()` with one lock around load + predict, `_np()` handles tensors. `check_detector()` runs in the lifespan: yolo + missing file / no ultralytics -> API refuses to start, message names `MODEL_PATH` (reviewer saw exit code 3 on a real uvicorn). `Pipe.label: str | None = None` (additive, not stored, no migration); `config.py` protected_namespaces comment reworded. `api/tests/test_detector_yolo.py` 23 tests (20 coder test-first, 19 failed before impl; 3 tester). pytest 432 passed (also with `DETECTOR=yolo` in the shell), ruff clean, no torch/ultralytics in `.venv`, no `.pt` loaded. Response change: mock pipes now carry `"label": null`; web reads only box + confidence, unaffected; `web/src/lib/api-types.ts` not regenerated (no `label`) -> regenerate in Task 6 if wanted
3. [x] **Launcher installs + selects the model.** If `Tang/models/best.pt` exists: pip install `requirements-model.txt` when its hash changes (stamp key `model`), API env `DETECTOR=yolo`, `MODEL_PATH=<abs path>`; print `detector=yolo` / `detector=mock (no models/best.pt)`. pip failure -> warn and start with mock (printed loudly). No file -> exactly today's behaviour. | files: `demo/spds_live.py`, `demo/tests/test_spds_live.py`, `demo/README.md` (2 lines) | done when: `api/.venv/Scripts/python -m pytest demo/tests -q` green (new cases: file present/absent -> env; stamp unchanged -> no pip); with the file, launcher window shows `detector=yolo` and `curl :<api>/health` has `"detector":"yolo"`; Tang's torch install time noted
   - Result: done 2026-12-10, tester PASS (live) + reviewer PASS, not committed. `models/best.pt` present -> pip install `requirements-model.txt` on hash change (stamp `model`, written only on success); API env `DETECTOR=yolo` + absolute `MODEL_PATH` + `YOLO_OFFLINE=1`, each only if the user did not set it; pip failure -> loud warning + mock; no file -> unchanged; prints the detector line. Startup failure: launcher tees the API output and stops on "Application startup failed" -> error in ~2 s instead of the full wait (yolo 180 s, mock 90 s); browser not opened on failure. Deps: `ultralytics-opencv-headless` (Tang "Yes, use headless"); installed in `api/.venv` by Claude, not yet via the launcher: torch 2.15.0+cpu, ultralytics-opencv-headless 8.4.232, 117 s, venv 0.5 GB -> 1.2 GB. `DETECTOR_CONF` default 0.95 -> 0.25 provisional (D5). Live (memory mode, v8, CPU laptop): `/health` OK 3.1 s after start; first request 2.2 s (model load; 10 s on battery in the reviewer run); warm 0.6 s/image at 3060x4080; at 0.25 counts 397 / 538 / 57 on the 3 full-size re-saved chat photos (NOT validated, no hand counts), each photo all one class (circular pipe / no hole pipe / no hole pipe), conf 0.31-0.82 / 0.25-0.78 / 0.72-0.88; imgsz 1280 gave higher conf + more boxes on one photo (ask Game). Tests: demo 50 -> 87, api 432 -> 438. Still open: Tang's own launcher run (window shows `detector=yolo`, phone/PC upload with the real model) -> Task 6
4. [x] **Measure on real photos -> Tang picks the threshold.** Script runs the YOLO adapter on every photo in `Tang/samples/`: count at conf 0.25 / 0.50 / 0.75 / 0.95, `agnostic_nms` on vs off (at 0.95 and 0.25), count per class, first-load time, warm s/image (median of 3). Tang gives a hand count per photo. Results table -> Tang. | files: `api/scripts/yolo_sweep.py`, `docs/benchmarks/yolo-conf.md` | done when: table has 1 row per photo + Tang's hand count; Tang answers "keep 0.25" (provisional since Task 3) or a new number in chat; that number is the `DETECTOR_CONF` default (changed only on his words)
   - Note 2026-12-11: Task 4 still needs photos with Tang's hand counts that are NOT training images. The 5 photos brought 2026-12-11 (4 dataset-like 512x512 exports, 1 at 1477x1108, no camera Exif) may be training-set images -> not usable. m5-close C6 was closed without camera originals (waiver), so it no longer supplies them. RESOLVED 2026-12-11: Task 4 ran on the 5 top-level sample photos instead (re-saved phone photos, not camera originals; training overlap not checked); the dataset-like exports were not used
   - Result: done 2026-12-11 (4 days early, planned Tue 12-15), tester PASS x2 + reviewer PASS after 1 fix loop, not committed (branch `tang/yolo-sweep`). `api/scripts/yolo_sweep.py` (run `python -m scripts.yolo_sweep` from `api/`) + `api/tests/test_yolo_sweep.py` (34 tests, fake model): real adapter path; photos named photo_NN; `--hand` CSV validated before the model loads; `--images` writes numbered-box images to the gitignored samples folder; errors never print paths. Report `docs/benchmarks/yolo-conf.md` + `.csv`. Real run (v8, imgsz 1280, 5 sample photos): counts @0.25 481 / 36 / 419 / 746 / 58; @0.95 all 0 (max conf 0.84-0.94); 0.25 vs 0.50 differs by <= 2; agnostic NMS off changes nothing; photo_04 ~13 boxes on tail-lights / under the load (false positives), photo_05 box #1 on a roof beam; no photo near the `max_det` cap (746 = 75%). Tang's hand counts (on the numbered images, so they may lean towards the model): photo_02 = 36, photo_05 = 58 -> mean abs error @0.25 0.0 %, @0.50 2.3 %, @0.75 3.1 %, @0.95 100 %. A matching count does not prove every box is right (extras and misses can cancel). Tang "Keep 0.25" -> `DETECTOR_CONF` 0.25 FINAL, no code change (D5 closed). Reviewer must-fix (done in the loop): "matching count doesn't prove every box" line; also MAE label, load-failure message, unreadable photo leaks no path, training-overlap line, `--note` privacy warning
5. [x] **Real-model test + full gate.** Integration test `@skipif` no `models/best.pt` or no ultralytics: real model on 1 sample (or synthetic) -> shape valid, boxes inside image, `count == len(pipes)`. Then tester + reviewer (security: .pt only from Game's Drive, sha256 recorded and equal to the v8 hash recorded in decisions.md (2026-12-10); no `.pt`/`.env` staged; Docker path unchanged). | files: `api/tests/test_detector_yolo_real.py` | done when: tester PASS (pytest green WITH and WITHOUT ultralytics; `npm test` + `npm run build` in `web/` untouched-green); reviewer PASS; `git status` shows no `.pt`
   - Result: done 2026-12-11 (planned Wed 12-16), tester PASS + reviewer PASS, no must-fix, not committed (branch `tang/yolo-real-test`). New `api/tests/test_detector_yolo_real.py`: real v8 model through `detector.detect()` on a synthetic image (found 15 of 24 drawn pipe ends) and on the first local sample photo (name never printed); skipif no `models/best.pt` or no ultralytics; `YOLO_OFFLINE=1`; settings + model cache restored; teardown drops the ultralytics modules (fixes a test-order clash with `test_yolo_sweep`'s "no ultralytics import" test); ~7.5 s. Flaky mock timing test replaced: `test_large_image_downscaled_and_original_coordinates` spies the `cv2.HoughCircles` input size (960x1280) instead of wall-clock time, mutation-checked. `detector.py`: WARNING log (logger `app.detector`) when raw YOLO boxes >= `DETECTOR_MAX_DET`; no schema change, not shown in the app. `compression_benchmark`: `count_note` says mock vs yolo (note (j) closed), CSV column names unchanged. Launcher notes 1-5 fixed (see Task 3 notes). Results: api 485 passed with the model (x2), 482 passed + 3 skipped without ultralytics, several test orders green; demo 87 -> 121 passed; web `npm test` 246 + build OK; ruff clean; Docker + requirements files untouched; `best.pt` sha256 = recorded v8 hash `6cca917f...`; no `.pt` / `.env` / images stageable. For Task 6: the launcher reinstalls the model deps once after this upgrade (old stamps have no venv key), so the "5-15 min" install message shows once
6. [x] **Live check + docs.** Tang: ~~switch the SPDS clone to `tang/yolo-detector`~~ (no switch needed 2026-12-15: all YOLO PRs are merged, `main` has everything; run the SPDS clone on `main`), open the **SPDS** shortcut, upload the 5 real photos, check boxes sit on pipes, remove/add one box, confirm a DO; orchestrator verifies rows with read-only SQL. `cd web && npm run build:demo` (CLAUDE.md rule: `api/app` changed; expect no `demo/site` diff, commit only if one). Scribe: `api-contract.md` Field status (below), `decisions.md` lines (D1-D4 + design rows), `requirements.md` tick "Real model integration", `tech-stack.md` (ultralytics, separate file), `problem-log.md` if anything broke. | files: `docs/api-contract.md`, `docs/decisions.md`, `docs/requirements.md`, `docs/tech-stack.md` (+ `docs/problem-log.md`) | done when: Tang says the live run is OK; SQL shows the batch with `model_count` = YOLO count and pipe rows; docs updated; Tang pushes + opens the PR himself
   - Result: done Tue 2026-12-15 (planned Mon 12-21). Tang ran the SPDS shortcut on `main`; launcher `/health` showed `detector=yolo`, `storage=supabase`. First phone try (~03:50 UTC) failed with "database error": Supabase restarted PostgREST / reloaded the Postgres config at that moment (edge logs: POST `/rest/v1/batches` 526 twice, one storage upload 544); our API deleted the uploaded photos, no rows saved; the retry after 03:51 worked (problem log 2026-12-15). Batch A (real model, 3 photos): confirmed, counts 36 / 419 / 745 = 1200 (the Task 4 sweep had 746 on that photo: the browser shrinks/re-encodes before upload, so one borderline box changes), confidences 0.28-0.94 (real YOLO, not mock), 2 of 3 photos stored at ~0.55x (server jpeg 80), 1 kept as received (keep rule); no box corrections (skipped). Batch B (1 small photo, 36 pipes): confirmed with 1 model box removed + 1 `user_added` box, 35 model boxes kept, actual 36; corrections saved correctly with the real model. Rows checked by the orchestrator with read-only SQL on Supabase "Capstone". Pipe `label` is returned by the API but not stored, by design (D6), not a bug. `cd web && npm run build:demo` OK, no `demo/site` diff. Docs: api-contract Field status (table below), decisions, requirements, tech-stack, problem log, milestones. Differs from the plan: 4 photos in 2 batches instead of the 5. NOT checked: the web `LOW_CONFIDENCE` 0.5 highlight by eye (pipes at 0.25-0.5 exist, min 0.28, so it can fire) -> stays open (backlog note)

### Notes for later tasks (reviewer, 2026-12-09)
- Task 2: the fail-fast model check must stay lazy (not at import of `app.main`), otherwise `DETECTOR=yolo` in the shell breaks pytest collection before the conftest pin applies.
- Task 3: the launcher must pass an ABSOLUTE `MODEL_PATH` (a relative env value resolves against the CWD, not `api/`).
- Task 2 coder: reword or drop the `protected_namespaces=()` comment in `api/app/config.py:10` (pydantic 2.14 gives no warning without it; if kept, say it is future-proofing). (Done in Task 2: reworded.)

### Notes for later tasks (reviewer, Task 2, 2026-12-10, non-blocking)
- (a) `detector.py` ~206: `r.boxes` is None only for a classify model -> optional `continue`.
- (b) `detector.py` ~219: a class id not in `names` -> KeyError -> 500; optional `names.get`.
- (d) Task 3: the launcher uses `uvicorn --reload`, so a startup RuntimeError kills only the worker and the launcher waits the full 90 s -> launcher should detect the failure (read the log / poll the process) and show the message fast. The lifespan imports ultralytics + torch at startup (counts against the 90 s); the first upload loads the model (optional warm-up in the lifespan); pass an absolute `MODEL_PATH`.
- (i) Sort by centre y then x can order one physical row by small y differences (same as Hymn) -> note only.
- (j) Still open for Task 4/5: 0.95 vs recall, the web 0.5 highlight never firing, `compression_benchmark` `MOCK_WARNING` wrong under yolo. (Updated after Task 3: default is now 0.25, so the highlight DOES fire for 0.25-0.5 pipes, see Task 3 note 7; `MOCK_WARNING` still open.) (Updated after Task 4, 2026-12-11: 0.95 vs recall RESOLVED, 0.95 counts 0 on all 5 photos, 0.25 final; `MOCK_WARNING` -> Task 5.) (CLOSED Task 5, 2026-12-11: `compression_benchmark` `count_note` now says mock vs yolo; CSV column names unchanged.)
- (f) `api/tests/test_detector_yolo.py` has LF endings in the working tree (others CRLF); harmless with autocrlf.

### Notes for later tasks (reviewer, Task 3, 2026-12-10, non-blocking)
Notes 1-6 RESOLVED in Task 5 (2026-12-11); note 7 stays for Task 6.
1. `demo/spds_live.py` ~161-170: user-set `DETECTOR=yolo` + pip failure prints "starts with MOCK" but the API stays yolo (message wrong). FIXED Task 5: keeps yolo and says it will likely fail.
2. `DETECTOR=""` is treated two ways (pip check vs `detector_env`); uppercase `YOLO` not handled. FIXED Task 5: `DETECTOR` trimmed + lowercased once, blank removed.
3. Stale `api` / `model` stamps after the venv is recreated -> no reinstall. FIXED Task 5: stamps tied to the venv (`pyvenv.cfg` mtime); one-time reinstall after this upgrade (old stamps have no venv key).
4. Add `PYTHONIOENCODING=utf-8` next to `PYTHONUNBUFFERED` for the teed API output. FIXED Task 5 (yolo path).
5. Redundant "did not start in time" printed after the specific startup error. FIXED Task 5: no duplicate line.
6. Mock timing test `test_detector.py:93` flaky on battery -> fix before the Task 5 gate (problem log). FIXED Task 5: wall-clock assert replaced by a `cv2.HoughCircles` input-size spy.
7. At 0.25 the web `LOW_CONFIDENCE` 0.5 highlight now fires for 0.25-0.5 pipes -> check in Task 4/6 (updates note (j)). Still open -> Task 6. Task 6 (2026-12-15): live pipes at 0.25-0.5 exist (min 0.28), so it can fire; NOT checked by eye -> open, backlog note.

### Notes for later tasks (reviewer, imgsz 1280, 2026-12-11, non-blocking)
- (a) photo4's 746 boxes already use 75% of `DETECTOR_MAX_DET` 1000; a bigger stack could hit the cap and undercount silently -> add a warning when `len(pipes) == max_det` (Task 5). DONE Task 5: server WARNING log when raw YOLO boxes >= `DETECTOR_MAX_DET`; not shown in the app (UI warning = backlog idea).
- (b) `ruff format` is not enforced (pre-existing).

### Still open for Task 5 (after Task 4 review, 2026-12-11) -> all done or moved (Task 5, 2026-12-11)
- ~~Flaky mock timing test `test_detector.py:93` (Task 3 note 6) -> fix before the gate.~~ DONE: input-size spy instead of wall-clock.
- ~~`max_det` cap warning in the API when `len(pipes) == max_det` (imgsz note (a)); the sweep script flags it, the API does not yet.~~ DONE: server WARNING log only; showing it in the app -> backlog idea (needs an API contract change).
- ~~Launcher notes 1-5 from Task 3 (message on user-set yolo + pip failure, `DETECTOR=""`/uppercase, stale stamps, `PYTHONIOENCODING`, redundant timeout line).~~ DONE (see Task 3 notes).
- ~~`compression_benchmark` `MOCK_WARNING` wrong under yolo (note (j)).~~ DONE: `count_note` says mock vs yolo.
- Web `LOW_CONFIDENCE` 0.5 highlight firing for 0.25-0.5 pipes (Task 3 note 7) -> MOVED to the Task 6 live check (with the live run + api-contract rows).

### Still open after Task 5 (reviewer, 2026-12-11, non-blocking -> later / backlog)
- Launcher: an invalid `DETECTOR` value (e.g. "foo") fails slowly (~90 s wait) instead of at once -> optional early reject.
- `compression_benchmark`: the `mock_count*` CSV columns hold YOLO counts when run under yolo (documented; names kept so old CSVs still compare).
- Task 6: web `LOW_CONFIDENCE` 0.5 highlight check, Tang's live run, api-contract Field status rows. (2026-12-15: live run + Field status rows DONE; highlight NOT checked by eye -> open, backlog note.)
- For Task 6: the launcher reinstalls the model deps once after the Task 5 upgrade (old stamps have no venv key), so the "5-15 min" install message shows once.

### api-contract Field status after task 6
Applied to `docs/api-contract.md` 2026-12-15 (box format, crop_box, circles vs boxes, method; confidence already 2026-12-11; speed + classes stay OPEN).

| Field | From | To |
|---|---|---|
| box format | OPEN | CONFIRMED: pixels of the original image, `[x,y,w,h]` ints (adapter converts YOLO xyxy) |
| confidence | OPEN | CONFIRMED 0-1 (YOLO conf); cut-off = `DETECTOR_CONF` 0.25 (Tang "Keep 0.25" after task 4, 2026-12-11), not set by ML team. Contract row updated 2026-12-11 (Task 4), the other rows wait for task 6 |
| crop_box | OPEN | CONFIRMED: computed from pipe boxes (model gives none) |
| circles vs boxes | OPEN | CONFIRMED: boxes |
| method | OPEN | CONFIRMED: YOLO11s `best.pt` (Drive "v8"), mock kept for tests/Docker |
| speed | OPEN | MEASURED on Tang's PC (task 4 numbers), still no agreed target |
| classes (new row) | - | OPEN: which of the 4 count as a pipe; what is class `c`? -> ask Game |

## Model comparison 2026-12-11 (orchestrator, offline)
Why: Tang asked to "test whole" because Game was not sure about the OPEN model questions. Setup: real models on CPU, conf 0.25, `agnostic_nms`, `max_det` 1000; v8 (`models/best.pt`) vs Hymn's older v6 copy, each at imgsz 640 and 1280; the 5 sample photos (re-saved chat photos, NOT camera originals; photo1-2 1108x1477, photo3-5 3060x4080). Before loading v6, its pickle was scanned with pickletools: only torch / ultralytics / collections / builtins.set imports, nothing risky.

| Photo | v8@640 | v8@1280 | v6@640 | v6@1280 | v8<->v6 boxes matched @1280 (IoU>=0.5) |
|---|---|---|---|---|---|
| photo1 | 474 | 481 | 477 | 481 | 481 |
| photo2 | 35 | 36 | 37 | 35 | 35 |
| photo3 | 397 | 419 | 394 | 421 | 419 |
| photo4 | 538 | 746 | 376 | 741 | 728 |
| photo5 | 57 | 58 | 70 | 58 | 57 |

Counts NOT validated (no hand counts) -> Task 4.
- 640 vs 1280: at 640 the bundles are patchy (missed pipes, seen on marked-up images); at 1280 every bundle is covered. At 1280 conf 0.25 vs 0.5 gives almost the same counts (481/481, 36/35, 419/419, 746/744, 58/57); at 640 they differ a lot (photo4 538 vs 404).
- v8 vs v6: same counts at 1280, most boxes match; v8 more confident. v6@640 drew a few image-sized wrong boxes and labelled photo4 as "circular pipe".
- Classes: `c` never predicted by either model on any photo; "rectagular pipe" only 1-19 times (mostly v6@640).
- False positives: on photo4 v8@1280 put ~15 boxes on the truck's round tail-light reflectors below the load (v6@1280 ~3); the operator removes them on review.
- Speed (CPU): predict-only warm ~0.09 s at 640, ~0.33 s at 1280. Live through the API at 1280 (tester): first request 2.9 s (model load), warm 0.33 s (1108x1477) / 0.50 s (3060x4080), counts 481/36/419/746/58 exactly, batch of 5 in 2.3 s.
- Cap: photo4's 746 boxes use 75% of `DETECTOR_MAX_DET` 1000 -> warning at the cap (Task 5, reviewer note (a)).
- Decision: keep v8, `DETECTOR_IMGSZ` 640 -> 1280 (Tang "Yes, v8 at 1280", 2026-12-11). Game was not consulted.
- Marked-up comparison images stay in the gitignored samples folder (not committed).

## Schedule (blocks 08:30-11:30)
| Date | Block | Work |
|---|---|---|
| Wed 12-09 | 0 | Task 1 DONE (not committed). Thu 12-10: Tang commits + pushes it and opens the PR (without `docs/benchmarks/`), downloads `best.pt` to `Tang/models/` any time before Mon 12-21 |
| Thu 12-10 - Wed 12-16 | - | **paused for `plans/m5-close.md`** (C5-C7, Tang's "C plan first" 2026-12-09); ended early: PR #19 merged 12-10 |
| Thu 12-10 | - | m5-close PR #19 merged -> Tang "Start Task 2". **Task 2 DONE 12-10** (tester + reviewer PASS, not committed), a week ahead of the planned 12-17 / 12-18 |
| any day from 12-11 | 3 | Task 3 can start as soon as `best.pt` is in `Tang/models/` (first torch install on Tang's PC); planned Mon 12-21 at the latest. **Task 3 DONE Thu 12-10** (tester PASS live + reviewer PASS, not committed) |
| Fri 12-11 | - | Model comparison v8 vs v6 at 640 / 1280 (Tang "test whole") -> Tang "Yes, v8 at 1280": `DETECTOR_IMGSZ` 1280 on `tang/yolo-imgsz` (tester + reviewer PASS). Calendar dates set (Tang asked); Thu/Fri 12-17, 12-18, 12-24, 12-25 = Tang's other project, no blocks |
| Mon 12-14 | - | m5-close C6: Tang brings 5 camera originals + hand counts -> M5 DONE |
| Tue 12-15 | 4 | Task 4 on the same 5 camera originals + Tang's hand counts; Tang picks the threshold. **Task 4 DONE Fri 12-11** (4 days early; 5 re-saved sample photos, 2 hand counts, Tang "Keep 0.25") |
| Wed 12-16 | 5 | Task 5 (real-model test, `max_det` cap warning, full gate). **Task 5 DONE Fri 12-11** (tester + reviewer PASS, no must-fix, not committed, branch `tang/yolo-real-test`) |
| Mon 12-21 | 6 | Task 6 live check (phone run) + docs. **Task 6 DONE Tue 12-15** (live run on `main`, 2 batches confirmed, SQL verified; plan closed) |
| Tue 12-22 / Wed 12-23 | 7-8 | **buffer**: fix loop (max 3 FAIL loops) |
| Wed 12-30 | - | deadline: everything done |
| Thu 12-31 | - | holiday, no work |
Sundays 12-13 / 12-20 / 12-27: weekly review (scribe). If task 2 or 3 slips past Tue 12-22, or m5-close needs more than one extra block (past Thu 12-17): cut task 4's agnostic/class columns and the real-model integration test (task 5 -> backlog), keep the threshold table and the live check.

## Decisions needing Tang's yes
| # | Decision | Default (proposed) | Needed before |
|---|---|---|---|
| D1 | New dependency `ultralytics` (pulls torch CPU, ~several hundred MB on Windows). Kept in separate `api/requirements-model.txt`, installed by the launcher only when the model file exists; NOT in `requirements.txt` / Docker / tests | yes, separate file | Task 1 |
| D2 | Weights at gitignored `Tang/models/best.pt` + `MODEL_PATH` env; the `.pt` is never committed | yes | Task 1 |
| D3 | Load only the `best.pt` Tang downloaded from Game's Drive "v8" (a `.pt` runs pickle code on load); record its sha256 in `decisions.md`, check it equals the v8 hash recorded in decisions.md (2026-12-10) (Hymn's repo copy is the older v6 model, so not the reference) | yes | Task 3 |
| D4 | AGPL-3.0: OK for the capstone (no distribution); company rollout needs AGPL compliance or an Ultralytics licence -> backlog note for the team | yes, note only | Task 1 |
| D5 | ~~Threshold `DETECTOR_CONF` = 0.95 (Tang 2026-12-09)~~ SUPERSEDED 2026-12-10 (Tang "Yes, 0.25 for now"): 0.25 provisional, because v8 at 0.95 counted 0 pipes on all 3 sample photos (max conf 0.78-0.88). Final value from Task 4 (camera originals + Tang's hand counts). **CLOSED 2026-12-11: 0.25 FINAL** (Tang "Keep 0.25" after Task 4: hand counts photo_02 36 / photo_05 58 = model @0.25; @0.95 all 0) | 0.25 FINAL | done |
| D6 | Count all 4 classes, `agnostic_nms=True`, extra `label` field (default, not ML-confirmed) | yes | Task 2 |

## OPEN
- Which classes count as a pipe, and what is class `c`? -> ask Game (default: all 4, D6). 2026-12-11: `c` never predicted by v8 or v6 on the 5 sample photos
- Speed target per image on the server? -> ask Game/Opor (we only measure)
- ~~Does Hymn's repo copy have the same sha256 as the Drive file?~~ ANSWERED 2026-12-10: no, it's the older v6 model (see Source). We use v8 (D3).
- ~~Is v8 really better than v6 on real pipe photos?~~ ANSWERED 2026-12-11 by the model comparison: same counts at 1280 (most boxes match); v8 more confident, more false positives on round reflectors (~15 vs ~3 on photo4). Keep v8
- ~~imgsz 640 (trained) vs 1280?~~ DECIDED 2026-12-11 by Tang ("Yes, v8 at 1280"): 1280, Game not consulted. At 640 bundles patchy (photo4 538 vs 746)
- ~~Tang's own launcher run (window shows `detector=yolo`, PC + phone upload with the real model) -> Task 6~~ DONE 2026-12-15 (Task 6 Result)
- ~~5 camera originals still needed (Task 4 + m5-close C6). Update 2026-12-11: C6 closed with a waiver; Task 4 still needs photos with hand counts that are NOT training images~~ CLOSED 2026-12-11: Task 4 ran on the 5 re-saved sample photos (not camera originals, training overlap not checked), hand counts for photo_02 + photo_05 only; Tang chose 0.25 on that

## Risks
- **0.95 cut-off drops real pipes**: YOLO default is 0.25; val recall 0.86 is at the default. At 0.95 the count can be far below the truth on dense stacks. Task 4 shows the numbers; Tang's value is never changed silently. Side effect: with a 0.95 cut-off no pipe is ever below the web `LOW_CONFIDENCE` 0.5, so the "review this pipe" highlight never fires -> backlog note, not changed here. **CONFIRMED 2026-12-10 (Task 3 live): count 0 on all 3 sample photos (max conf 0.78-0.88). MITIGATED: default 0.25 provisional on Tang's words (D5); final value from Task 4. Side effect flips: the 0.5 highlight now fires for 0.25-0.5 pipes (Task 3 note 7).** **RESOLVED 2026-12-11 (Task 4): 0.95 counts 0 on all 5 photos (max conf 0.84-0.94); `DETECTOR_CONF` 0.25 FINAL (Tang). Highlight side effect -> Task 6 live check.** (Task 6, 2026-12-15: can fire, min live conf 0.28; not checked by eye -> open.)
- **Double counting across classes / cap**: per-class NMS can count one pipe twice (hence `agnostic_nms`); Ultralytics `max_det` default 300 would cap big stacks (hence 1000). Small pipes in 4000 px photos at imgsz 640 may be missed -> visible in task 4, imgsz change = backlog. **CONFIRMED + DONE 2026-12-11: at 640 photo4 got ~28% fewer boxes (538 vs 746); default imgsz 1280 (Tang). New: 746 boxes = 75% of `max_det` 1000 -> cap warning in Task 5.** **DONE Task 5 (2026-12-11): server WARNING log at the cap; not shown in the app (backlog idea).**
- **torch install on Tang's PC** (size, time, Windows wheel issues) and startup time (torch import + load must stay under the launcher's 90 s). Mitigation: install only via task 3 path, fail fast with a clear message, mock stays the default. Task 3: install 117 s, venv +0.7 GB, `/health` 3.1 s; launcher wait for yolo raised to 180 s; first install hit the opencv clash (problem log 2026-12-10), fixed with the headless package.
- Thread safety: concurrent uploads share one model -> lock (serialises inference; fine for one operator).
- `api/scripts/compression_benchmark.py` imports `detect`: it stays on mock unless `DETECTOR=yolo` is set (its `MOCK_WARNING` text then is wrong) -> out of scope, note only. (2026-12-11: listed under "Still open for Task 5".) (DONE Task 5, 2026-12-11: `count_note` says mock vs yolo.)
