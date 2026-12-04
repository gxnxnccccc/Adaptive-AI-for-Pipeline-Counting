RETIRED 2026-12-01: built in the parallel repo/ API, not merged; kept for the report.

# Plan: confirm + history, BACKEND half (blocks B4 and B5)

Date: 2026-11-25 (Wed evening). Planner output. Status: OPEN-C1..C7, OPEN-H1..H4 and OPEN-W AGREED 2026-11-25 by Tang (all defaults). Plan otherwise unchanged. Backend B4/B5 build was gated by T1. On 2026-11-25 (late evening) Tang asked to build T2-T5 now, before T1 ran. See "Status" below.
Sources read: `CLAUDE.md`, `docs/requirements.md`, `docs/milestones.md`, `docs/api-contract.md`, `docs/decisions.md`, `docs/plans/mock-api-and-tables.md`, `api/supabase/migrations/20261124090000_init.sql`, `api/app/main.py`, `api/app/repo.py`, `api/tests/test_migration.py`, `api/tests/conftest.py`, `api/tests/test_repo.py` (fake client shape only). `api/.env` not read.

## TL;DR
- 6 tasks, none over 1.5 h. Thu 26 starts with the Demo 1-2 smoke test, then the new migration and the pure validation rules (test-first). Fri 27 is full: confirm endpoint, history endpoint, live check.
- Backend only. The web half of B4/B5 is OUT (see "Not in this plan"). Demo items 4 and 5 can NOT be ticked or shown through the UI on Mon 30 Nov. At best they can be shown through `/docs` (Swagger) and the Supabase dashboard.
- Priority lock: Demo items 4 and 5 are in "Demo scope", so this is allowed. Nothing from the web-interview additions (DO Number, pipe size, note, Actual Amount), auth, compression or quality is in any task.
- Tang runs the new migration by hand in the Supabase SQL editor (same as T3 of the previous plan).

## Status (scribe, 2026-11-25 late evening)
Tang asked to build T2-T5 now instead of Thu/Fri. T1 has NOT run, so the gate in this plan was skipped on purpose by Tang. Code-done is not the same as proven: no live run has happened yet.

| Task | Status | Evidence / what is still missing |
|---|---|---|
| T1 Demo 1-2 smoke test (real Supabase) | **SUPERSEDED: retired API (2026-12-03)** | Never run on this API. POST /api/counts on real Supabase with rows checked was proven on main's API by the 2026-12-01 live smoke (`plans/merge-api.md` task 5). The local `api/data/images/<batch_id>/` file check and the 5-file curl belong to the retired API and do not apply (photos now go to the `pipe-images` bucket, proven 2026-12-02 in `plans/image-storage.md`). |
| T2 migration `20261126083000_confirm_columns.sql` | **CODE DONE, NOT RUN** | Tester PASS, reviewer PASS. Tang has NOT run it in the Supabase SQL editor yet. |
| T3 confirm rules (`confirm.py`, test-first) | **CODE DONE** | Red run shown first (ModuleNotFoundError, before `confirm.py` existed), then green. Tester PASS, reviewer PASS. |
| T4 POST /api/counts/{batch_id}/confirm | **CODE DONE, live pending** | Tester PASS (35 probe tests). Reviewer FAIL, then PASS after fix loop 1. |
| T5 GET /api/counts?limit=20 | **CODE DONE, live pending** | Tester PASS (24 probe tests). Reviewer FAIL, then PASS after fix loop 1 (same loop as T4). |
| T6 live POST -> confirm -> history on real Supabase | **DONE 2026-12-03 (on main's API)** | Field names changed with the API: `status = "confirmed"` instead of `confirmed=true`, `model_total` / `actual_amount` instead of `total_count`. 2026-12-01 and 2026-12-02 live runs proved POST, confirm, 409 and history-listed-as-confirmed, but sent no corrections and did not check history totals. `api/scripts/smoke.ps1` now sends corrections on the first good image (removed [0] + added [[10,10,20,20]]) and checks model_total, actual_amount, variance 0, flagged false, confirmed_at in history (tester PASS, reviewer PASS, pytest 348 passed). Tang's live run on "Capstone" 2026-12-03: ALL CHECKS PASSED, storage = supabase, model total 50, confirm 200, second confirm 409, history 50/50 variance 0 flagged false confirmed_at set, stats confirmed_total 1. Read-only SQL: batch `2740b2da-34b6-4c16-a249-709420283159`, DO `SMOKE-20261203144410`, status confirmed, model_total = actual_amount = 50, flagged false, confirmed_at set; image 1: 17 model pipes removed=false, 1 removed=true (position 0), 1 user_added (box [10,10,20,20], confidence null, position null); images 2 and 3: 16 model pipes each; 3 stored photos. Test batch still in "Capstone" (Tang decides on cleanup). Other T6 checks (coordinator, 2026-12-03, branch `tang/smoke-t6`): key scan (JWT-shaped tokens, `sb_secret_` with 20+ chars) over all changed files found nothing; `git status` lists no `.env` and no `data/` folder (`api/.env` is gitignored; `api/data/` does not exist on main's API, photos go to the `pipe-images` bucket); 3 good photos + 1 non-image in the POST counts as covering "2 images". |

Web flow live check (2026-12-03, C3, Claude in the built-in browser at Tang's request; launcher web :5173 + API :8001, storage = supabase "Capstone"): operator WEB-SMOKE uploaded 2 generated JPEGs of drawn circles (compressed 68->47 KB, 62->43 KB, upload 200, mock 19+18 = 37); photo 1: 1 removed + 1 added ("1 removed, 1 added", corrected 37); DO WEB-SMOKE-0312, actual 37; DO check GET 200, confirm 200, "Saved DO WEB-SMOKE-0312"; second confirm sent straight to the API 409; history and Dashboard "Recent 10": confirmed, 2 photos, 37/37, variance 0, flagged false, confirmed_at set. Read-only SQL: 2 images (stored_bytes = original_bytes = 48371, 44044), photo 1: 18 model rows kept + 1 removed=true + 1 user_added (confidence null), photo 2: 18 model rows, 2 objects in `pipe-images`. Batch `bfed71d2-461a-485f-a7c6-a20a60a40782` deleted after (images/pipes cascaded); its 2 photos removed by Tang in the dashboard, checked with SQL 2026-12-04 (0 left, bucket private). DO6545484 and the old draft left alone. Not covered: real camera photos, real model (mock detector), phone/RN app.

Fix loop 1 (T4/T5): `batch_id` normalised to canonical uuid; README note on the `final_count` rule and live 409 troubleshooting. Full suite reported at 316 passed (reported by coder, not re-run by scribe).

### Unproven items (nothing below is proven yet)
1. Live run of migration `20261126083000_confirm_columns.sql` on Supabase (T2).
2. T1 smoke test: POST /api/counts on real Supabase. CLOSED: superseded (see status table, T1).
3. supabase-py `update().data` behaviour on the live client (PostgREST default `returning=representation`). Only the fake client is tested.
4. `.order()` and `.in_()` on real PostgREST. Only the fake client is tested.
5. PostgREST 1000-row cap. History reads up to 100 batches x 10 images, which can reach 1000 rows.
6. PowerShell quoting of the README curl examples (not tested in PowerShell).
7. Live end-to-end pass (T6). CLOSED: done 2026-12-03 (see status table, T6).

### Non-blocking cleanups (not done, for a later pass)
1. Rename `test_huge_added_array_400_no_writes`. The name says 400, but the test asserts 200.
2. Tighten the stale docstring and assert in `test_uppercase_uuid_does_not_match_lowercase_row`.

### Requirements
Demo items 4 and 5 stay UNTICKED in `docs/requirements.md`. The web half (tap add/remove UI, history screen) is not built.

## Priority check
| Item | Demo item | In scope? |
|---|---|---|
| POST /api/counts/{batch_id}/confirm, store final result, set `confirmed = true` | 5 (4 is client-side count, backend only stores the corrections) | yes |
| GET /api/counts?limit=20 (history list) | 5 | yes |
| New migration with minimum columns | 5 | yes |
| DO Number, pipe size, note, Actual Amount, mismatch rule | web-interview additions | NO (OPEN-W below) |
| Auth, supervisor edit of confirmed counts | M5 / backlog | NO |
| Compression, real quality check | 6, 7 | NO |
| History filter/search | web-interview addition | NO |

## Blockers and dependencies
| # | Item | Effect |
|---|---|---|
| BLOCKER-1 | Demo items 1-2 are NOT ticked. Real-Supabase smoke test (T4 of the previous plan), the 5-file live `curl` and the dashboard row check are still pending (Tang runs them). | Must run first on Thu (T1 here). If it fails, confirm cannot be proven live. |
| BLOCKER-2 | `web/` is not scaffolded (README only). No Figma spec for Result / Correct / History: `docs/design/` has only `web-brief.md`. `docs/workflow/` does not exist (also noted in the previous plan). | Web half is blocked. Backend can be built and proven with pytest + curl only. |
| BLOCKER-3 | Box format and `crop_box` source are OPEN with the ML team (`api-contract.md`). | `added` boxes are stored as received and validated only for shape (OPEN-C4). Only `detector.py` and the contract change when ML answers. |
| NOTE | The contract does not define the confirm RESPONSE or the history WRAPPER shape. | Defaults below, flagged OPEN. Freeze after T4/T5 so the web can build against it. |

## OPEN questions (Tang answers BEFORE the coder starts; default is used if no answer)
Tang's yes on each default: AGREED 2026-11-25 (Tang: all defaults). Logged in `docs/decisions.md`.

| # | Question | Default used |
|---|---|---|
| OPEN-C1 **AGREED 2026-11-25 (Tang: all defaults)** | Confirm the same batch twice: 409 or overwrite? | **409** with a Thai message ("ยืนยันแล้ว"). Reason: no supervisor edit/change log exists yet (that is later), so a silent overwrite would lose the first confirmed count. |
| OPEN-C2 **AGREED 2026-11-25 (Tang: all defaults)** | `image_id` in the body that is not in this batch (or not a uuid) | **400**, Thai message naming the 1-based position in the body, never echoing the id back. |
| OPEN-C3 **AGREED 2026-11-25 (Tang: all defaults)** | Unknown `batch_id` (also: not a uuid, which would otherwise make Postgres error and become a 500) | **404**. |
| OPEN-C4 **AGREED 2026-11-25 (Tang: all defaults)** | `removed` index out of range, and `added` box validation | `removed`: ints, each `0 <= i < len(pipes)` of that image, no duplicates, else **400**. Index means position in the `pipes` array returned by POST /api/counts (order is kept). `added`: each box is exactly 4 numbers `[x,y,w,h]`, ints, `x>=0`, `y>=0`, `w>0`, `h>0`, else **400**. NO upper-bound check against image size in v1: image width/height is not stored in the DB (only `crop_box` and pipes), reading the file back from disk for this is extra coupling, and the box format itself is still OPEN (pixels vs normalized, BLOCKER-3). Risk noted: a box outside the photo is accepted. |
| OPEN-C5 **AGREED 2026-11-25 (Tang: all defaults)** | Is `final_count` free, or checked? | **Server computes and checks**: `final_count == count - len(removed) + len(added)`, else **400**. The server stores the checked value. PROPOSED CHOICE, flag it: if Tang wants a free number (e.g. for the typed Actual Amount idea later), drop the check and keep only `final_count >= 0`. |
| OPEN-C6 **AGREED 2026-11-25 (Tang: all defaults)** | Must the body cover EVERY image in the batch? | **Yes**, exactly one entry per image, no duplicates, else **400**. Reason: a confirmed batch with some images unconfirmed makes `total_count` ambiguous. |
| OPEN-C7 **AGREED 2026-11-25 (Tang: all defaults)** | Confirm response shape (contract is silent) | `{"batch_id","confirmed":true,"confirmed_at","total_count","images":[{"image_id","final_count"}]}`. Proposed. |
| OPEN-H1 **AGREED 2026-11-25 (Tang: all defaults)** | `total_count` definition for history | **PROPOSED CHOICE, flag it**: confirmed batch = sum of `images.final_count`; unconfirmed batch = sum of `images.count` (the AI count, not reviewed). A batch with no image rows = 0. |
| OPEN-H2 **AGREED 2026-11-25 (Tang: all defaults)** | `date` field | `batches.created_at` as ISO-8601 UTC string (not `confirmed_at`). Proposed. |
| OPEN-H3 **AGREED 2026-11-25 (Tang: all defaults)** | Limit bounds and order | `limit` default 20, allowed 1-100, outside the range = **422** (FastAPI validation, no silent clamp). Newest first (`created_at` descending). No offset/paging in v1. |
| OPEN-H4 **AGREED 2026-11-25 (Tang: all defaults)** | History wrapper shape | `{"batches":[{"batch_id","date","total_count","confirmed"}]}` (object, so fields can be added later without breaking the web). Alternative: bare array. Unconfirmed batches ARE listed (the contract has a `confirmed` bool). |
| OPEN-W **AGREED 2026-11-25 (Tang: all defaults)** | Web-interview additions (DO Number, pipe size, note, Actual Amount, mismatch rule) are still "proposed, confirm with Tang". They are NOT in any task here. If Tang says yes, they need their own migration and plan, and they will not fit before 30 Nov. | Not built. |

## Design notes (so the coder does not guess)
- Write order for confirm, because there is no real transaction (same limit as `save_batch`, revisit in M5): (1) read batch + its images; 404 if the batch is missing, 409 if `confirmed` is already true. (2) validate everything (pure function, nothing written if any check fails). (3) update each `images` row (`final_count`, `added`, `removed`). (4) LAST: `update batches set confirmed=true, confirmed_at=<utc now> where id=<id> and confirmed=false`; if that returns no row, answer 409. If step 3 fails midway the batch is still unconfirmed, so a retry is safe (it overwrites the same rows). The failure answer is 500 with a Thai message and no exception text (same rule as POST).
- Known race, accepted for the demo: two simultaneous confirms can both pass step 1; the guarded flip in step 4 means only one gets 200, the other 409. The image rows may be overwritten by the loser. Revisit with a Postgres function in M5.
- `confirmed_at` is set by Python in UTC (the supabase-py client cannot send `now()`).
- Repo functions mirror `repo.py`: injected `client=None` argument, real client only through `get_client()`, a `get_*` dependency in `main.py` as the swap point for tests. No real Supabase in pytest.
- Existing `FakeTable` in `tests/test_repo.py` supports only insert/delete/eq. The new tests need select/update/in_/order/limit, so the coder adds a new fake in a NEW test file (or `tests/fakes.py`); do not rewrite the old fake.
- History = two queries, no join: (a) `batches` ordered by `created_at` desc, limit N; (b) `images` for those ids (`in_`), then sum in Python. 100 batches x 10 images = 1000 rows, which is exactly the PostgREST default row cap, so keep the `limit <= 100` bound and note it in code.
- New migration file, never edit `20261124090000_init.sql`. `tests/test_migration.py` reads only the init file and forbids `final_count` there; leave that test alone and add a separate test for the new file.

## Target changes (inside `Tang/api/`)
```
api/supabase/migrations/20261126083000_confirm_columns.sql   NEW (Tang runs by hand)
api/app/confirm.py        NEW  pure validation + total (no I/O)
api/app/schemas.py        add request/response models for confirm + history
api/app/repo.py           add get_batch_for_confirm, confirm_batch, list_batches
api/app/main.py           add 2 routes + 2 dependencies
api/tests/                new test files only
```

## Tasks

### T1. Gate: Demo items 1-2 smoke test (Tang, then close the previous plan)
- Owner: **Tang** (agents may not read `api/.env`). Scribe logs the result. No coder.
- Depends on: nothing. Do it FIRST on Thu 26.
- Time: 45 min (Thu 08:30-09:15).
- Goal: prove POST /api/counts against the real Supabase, so T4/T5 of `mock-api-and-tables.md` can be closed.
- Files allowed to change: none (Tang's problem-log entry via scribe if anything takes > 30 min).
- Done-criteria:
  - The manual smoke test in `mock-api-and-tables.md` T4 runs; `batches` has 1 row `confirmed=false`, `images` has the matching row, the file exists under `api/data/images/<batch_id>/`.
  - Server up, `curl` with 5 files from `Tang/samples/` returns `batch_id` + 5 results; dashboard shows 5 `images` rows where `count == jsonb_array_length(pipes)`.
  - Screenshot or pasted result handed to scribe. Only then scribe may update the status in `mock-api-and-tables.md`. Demo items 1-2 stay unticked until the web half exists.
  - If it FAILS: stop this plan, fix it (`systematic-debugging`), and tell Tang which tasks below move to Fri.

### T2. Migration: confirm columns + Tang runs it
- Owner: `coder` writes the file (15 min); **Tang runs it** in the Supabase SQL editor (15 min); reviewer reads the SQL.
- Depends on: T1 passed (tables exist and work).
- Time: 30-45 min (Thu 09:15-10:00).
- Goal: the minimum columns to store the confirmed result.
- Files allowed to change: `api/supabase/migrations/20261126083000_confirm_columns.sql`, `api/tests/test_migration_confirm.py`, `api/README.md` (one line: run the second migration).
- Schema (exactly this, nothing else):
  - `alter table public.images add column if not exists final_count integer check (final_count >= 0);` (null until confirmed)
  - `alter table public.images add column if not exists added jsonb not null default '[]';`
  - `alter table public.images add column if not exists removed jsonb not null default '[]';`
  - `alter table public.batches add column if not exists confirmed_at timestamptz;` (null until confirmed)
  - No new policies. RLS stays on with no policies, so the new columns are not readable with the anon key.
  - Header comment lists what is NOT here: DO Number, pipe size, note, Actual Amount, auth fields, change log.
- Done-criteria:
  - `cd Tang/api && python -m pytest tests/test_migration_confirm.py tests/test_migration.py -q` green. New test (text parse, same style as `test_migration.py`): the 4 columns and types exactly, every `add column` uses `if not exists`, no `drop`, no `create policy`, none of `pipe_size|do_number|note|actual` appear; old test still green.
  - `rg -n "pipe_size|do_number|actual" Tang/api/supabase` returns nothing.
  - Tang manual check in the SQL editor after running: `select column_name, data_type from information_schema.columns where table_name in ('images','batches') order by table_name, column_name;` shows `final_count integer`, `added jsonb`, `removed jsonb` on `images` and `confirmed_at timestamp with time zone` on `batches`. Tang pastes the result to scribe. Then `select count(*) from images where final_count is not null;` returns 0.

### T3. Confirm rules as a pure function (TEST-FIRST)
- Owner: `coder` writes the tests first (show the red run), then the code. Skill: `test-driven-development` (count logic = allowed test-first area).
- Depends on: OPEN-C1..C6 answered or defaults accepted. Does not need T2 to be run on the real DB.
- Time: 1 h (Thu 10:00-11:00).
- Goal: `confirm.py` with `validate_confirm(body_images, db_images) -> list[ConfirmedImage]` and `batch_total(...)`. No I/O, no FastAPI. Raises a small error class carrying an HTTP status (400) and a Thai message that names the 1-based position.
- Files allowed to change: `api/app/confirm.py`, `api/app/schemas.py` (confirm/history models only), `api/tests/test_confirm_rules.py`.
- Tests written first (must fail before the code exists):
  - valid: 10 pipes, 2 removed, 1 added, `final_count=9` passes; `final_count=10` -> 400 (OPEN-C5).
  - `removed` index `-1`, `len(pipes)`, `1.5`, `"3"`, duplicate -> 400; empty `removed` and `added` ok.
  - `added` box with 3 numbers, `w=0`, negative `x`, a float, a string -> 400.
  - `image_id` not in batch -> 400; duplicate `image_id` -> 400; batch image missing from body -> 400; empty body list -> 400.
  - nothing partially returned on error (function either returns all or raises).
  - history total: confirmed uses `final_count`, unconfirmed uses `count`, no images -> 0 (OPEN-H1).
- Done-criteria: `cd Tang/api && python -m pytest tests/test_confirm_rules.py -q` all green, and the red-first run is in the coder's report.

### T4. Repo + POST /api/counts/{batch_id}/confirm
- Owner: `coder`, then tester, reviewer.
- Depends on: T3 (rules), T2 (columns exist, for the live check only; unit tests do not need it).
- Time: 1.5 h (Fri 27, 08:30-10:00).
- Goal: the endpoint and repo functions, using the write order in "Design notes".
- Files allowed to change: `api/app/repo.py`, `api/app/main.py`, `api/app/schemas.py`, `api/tests/test_confirm_endpoint.py`, `api/tests/fakes.py` (new fake client), `api/README.md`.
- Notes: `get_batch_for_confirm(batch_id, client=None)` returns confirmed flag + per image `id`, `count`, `len(pipes)`, or `None`. `confirm_batch(batch_id, confirmed_images, client=None)` does steps 3-4. `main.py` gets a `get_confirmer` dependency like `get_saver`. 500 hides exception text and paths.
- Done-criteria:
  - `python -m pytest tests -q` all green, including the old 122 tests (nothing regressed).
  - New endpoint tests with the fake client: 200 happy path (response keys equal OPEN-C7 exactly); unknown batch 404; non-uuid batch 404; second confirm 409 and the first result unchanged; each 400 case from T3 reaches the API as 400 and writes NOTHING (fake client records zero updates); image update failure -> 500, batch still `confirmed=false`; flip returns no row -> 409.
  - `rg -n "SUPABASE_SERVICE_ROLE_KEY" Tang/api/app` still shows no literal.
  - Tang manual (needs T2 run): server up, take the `batch_id` and `image_id`s from a new POST /api/counts, call confirm from `/docs` or `curl -X POST localhost:8000/api/counts/<batch_id>/confirm -H "Content-Type: application/json" -d '{...}'`. Dashboard: `batches.confirmed = true` and `confirmed_at` filled; `images.final_count`, `added`, `removed` filled. A second identical call returns 409.

### T5. Repo + GET /api/counts?limit=20
- Owner: `coder`, then tester, reviewer.
- Depends on: T3 (total function), T4 (shared fake client and schemas).
- Time: 1 h (Fri 27, 10:00-11:00).
- Goal: history list from the DB.
- Files allowed to change: `api/app/repo.py`, `api/app/main.py`, `api/app/schemas.py`, `api/tests/test_history_endpoint.py`, `api/tests/fakes.py`.
- Notes: two queries and a sum in Python (see Design notes). `list_batches(limit, client=None)`. `get_history_reader` dependency in `main.py`. CORS already allows GET. The route shares the path with POST /api/counts; check `/docs` shows both.
- Done-criteria:
  - `python -m pytest tests -q` all green.
  - New tests: default limit is 20; `limit=0`, `101`, `abc` -> 422; `limit=100` ok; newest first; confirmed batch uses `final_count` sum, unconfirmed uses `count` sum; a batch with no images -> `total_count` 0; empty DB -> `{"batches":[]}`; response keys exactly `batch_id, date, total_count, confirmed`; `date` is an ISO string; read failure -> 500 with a Thai message and no exception text.
  - Tang manual: `curl -s "localhost:8000/api/counts?limit=5"` lists the batches in the dashboard order (newest first). The batch confirmed in T4 shows `confirmed:true` and `total_count` equal to the sum of its `final_count` in the dashboard; an unconfirmed batch shows the sum of its `count`.

### T6. Live end-to-end check + docs (Tang runs, scribe writes)
- Owner: **Tang** runs, `scribe` records. No coder.
- Depends on: T4, T5, T2 run, T1 passed.
- Time: 30 min (Fri 27, 11:00-11:30).
- Goal: one real pass through POST -> confirm -> history on the real Supabase, with the numbers matching the dashboard.
- Files allowed to change: `docs/api-contract.md` (confirm response, history wrapper, status codes 400/404/409, `total_count` definition), `docs/decisions.md`, `docs/problem-log.md` (if anything took > 30 min), this plan file (status lines only). Scribe edits these, not the planner.
- Done-criteria:
  - Sequence works: POST 2 images, confirm with 1 removed + 1 added, GET history shows `confirmed:true` with the right total; confirm again gives 409.
  - `rg -n "service_role|eyJ" Tang --glob "!*.md"` finds no key value; `git status` from `Tang/` shows no `.env`, `data/`.
  - `api-contract.md` "What the API really returns" section lists the new endpoints and codes. Box format stays OPEN.
  - Demo items 4 and 5 stay UNTICKED in `docs/requirements.md` (no web half). Scribe adds a "backend done" note only.

## Block schedule
| Block | Time | Tasks |
|---|---|---|
| Thu 26 Nov B4 | 08:30-09:15 | **T1 smoke test (FIRST, nothing else before it)** |
| | 09:15-10:00 | T2 migration (coder file, Tang runs SQL) |
| | 10:00-11:00 | T3 rules, test-first |
| | 11:00-11:30 | slip buffer (T1 overrun, Supabase trouble, problem-log entry) |
| Fri 27 Nov B5 | 08:30-10:00 | T4 confirm endpoint |
| | 10:00-11:00 | T5 history endpoint |
| | 11:00-11:30 | T6 live check + docs |
| Sat 28 | no block | nothing planned |
| Sun 29 10:30-11:30 | review + M4 rehearsal | weekly review only, no new backend work |
| Mon 30 | DEMO | |

Honest limits:
- Fri has zero slack. All slack is Thu 11:00-11:30 (30 min). If T1 takes the whole first hour or Supabase misbehaves, T5 (history) moves past the demo.
- The web half does not fit before the demo. Add/remove tapping (item 4), the confirm button and the history screen need `web/` scaffolded and Figma specs for Result/Correct/History. Neither exists and neither is in this plan. Realistic Demo outcome: backend flow shown with `/docs` + the Supabase dashboard; items 4 and 5 are not demonstrable in the UI. Tang should decide Thu whether to spend Fri on web instead (see conflict 3 below).
- Backend built before a consumer exists: the web may want different shapes. Mitigation: shapes frozen after T5, listed as proposed in the contract, adapter pattern on the web side.

## Cut first if time slips (in order)
1. T6 doc polish (keep only the live pass and the contract lines for the confirm/history shapes).
2. T5 edge tests (limit 100 vs 101, empty DB); keep the total-count tests.
3. T4 failure-path tests (image update failure, flip-returns-no-row); keep happy path, 404, 409, 400-writes-nothing.
4. T5 itself (history moves after the demo; confirm alone already stores the result).
5. NEVER cut: the new migration as a separate file, the write order with the guarded flip last (no half-confirmed batch), validation before any write, the test-first rules in T3.

## Test-first summary
| Task | Test-first? |
|---|---|
| T1 | no (manual) |
| T2 | no (text parse test alongside, Tang runs SQL) |
| T3 | **yes** (count logic) |
| T4 | tests alongside, fake client only |
| T5 | tests alongside, fake client only |
| T6 | no (manual) |

## Not in this plan (blocked / out of scope)
- **Web half of B4 and B5**: Result, Correct (tap add/remove, count update, +/- fallback), Confirm, History screens and the API calls to the endpoints above. Blocked by: `web/` not scaffolded (README only), no Figma spec in `docs/design/` for these screens (milestones rule: Figma frame + `docs/design/<screen>.md` before the coder starts). Needs its own plan after Tang decides.
- DO Number, pipe size, note, Actual Amount, mismatch rule, TH/EN toggle, history filter/search (OPEN-W).
- Auth, roles, supervisor edit with change log (M5).
- Compression, quality check, SSIM/PSNR (demo items 6-7 and backlog).
- Supabase Storage bucket, real transaction/RPC for confirm (M5).

## Conflicts with `milestones.md`
1. **Order rule**: "Don't build a later milestone's items before the current one is done." M2 (items 1-2, due Sun 15 Nov) is not done: smoke test pending and no web. M3 (items 3, 4, 5, due Sun 22 Nov) is already past its date with no web either. This plan builds item 5 backend, which is M3/M4 work, while M2 is open. Allowed here only because Tang's calendar assigns B4/B5 and T1 gates it; Tang should confirm.
2. **Item 5 split across milestones**: M3 lists items 3, 4, 5 (confirm/submit); M4 lists 5, 6, 7 (history list). This plan does both halves of item 5 backend-side in one week, which matches Tang's calendar but not the milestone table. Items 6 and 7 (M4) are not planned and will not fit before the demo.
3. **Dates**: M3 and M4 assume a web app that does not exist. The milestone table says M4 (Sun 29 Nov) is the rehearsal, but Sat/Sun have no work blocks and no web, so there is no rehearsable end-to-end flow. Flag to Tang: choose between finishing backend (this plan) and starting web (blocked on Figma specs) with Fri's blocks.
   **DECIDED 2026-11-25 (Tang): backend first; web scaffold after T6.**
4. Milestones say Supabase is M5; already moved forward on 2026-11-24 (logged in `decisions.md`). No new conflict.
