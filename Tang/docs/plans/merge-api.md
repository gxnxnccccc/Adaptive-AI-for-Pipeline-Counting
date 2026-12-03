# Plan: merge-api (M5, Option A)

Goal: one API codebase. Keep team `main`'s API (PR #5), retire the parallel `repo/Tang/api` (branch `tang/setup`, never merged), port only what main lacks. | Requirement: M5 (Supabase DB live), Core "send data to backend". | Decided by Tang 2026-12-01 (see `decisions.md`, `problem-log.md`).

Branch: `tang/merge-api`. Read-only source for ports: `repo/Tang/` (commits 4f2750b, 3c9d9d9, docs 7cec25d, fc13645).

## Status: DONE 2026-12-01
| Part | Status |
|---|---|
| Supabase "Capstone" reset to main's 3 migrations | DONE (3 tables, RLS on, 0 policies; "SN Project" untouched) |
| Code ports (tasks 2-4) | Code DONE 2026-12-01 (175 tests green, smoke 19/19 vs in-memory server, tester + reviewer PASS, 1 fix loop) |
| Live test against Supabase (task 5) | DONE 2026-12-01 (Tang's `scripts\smoke.ps1` vs "Capstone": ALL CHECKS PASSED) |
| Docs merge (task 6) | DONE |

## Tasks
1. [x] **DB reset.** Drop repo's `batches` + `images` (0 rows each, checked), apply `20261104_init`, `20261104_images_excluded`, `20261109_pipes_position` to project `cxgurtdgtrldhtawkrrr`. | done when: 3 tables, RLS on, 0 policies. DONE 2026-12-01.
2. [x] **Port uuid normalisation.** DONE 2026-12-01, tester + reviewer PASS. urn/brace/uppercase ids return 404 (not 503) and are used in canonical form. | files: `api/app/` (routes/repo), `api/tests/` | done when: pytest covers urn, brace, uppercase, no-dash and non-uuid ids; all green.
3. [x] **Port retry-safe confirm.** DONE 2026-12-01, tester + reviewer PASS (fix loop 1: retry leftover bug, see `problem-log.md`). Write children first, flip batch status last with a guard (only draft -> confirmed), so a failed confirm can be retried. | files: `api/app/repo.py`, `api/tests/` | done when: pytest simulates a failure mid-confirm, retry succeeds, no double confirm; all green.
4. [x] **Port PowerShell smoke script.** DONE 2026-12-01, ran 19/19 PASS against an in-memory server; Tang's own run on his PC against Supabase PASSED 2026-12-01 (task 5). | files: `api/` script + README line | done when: script runs the main flow against a running API (memory mode) on Tang's PC.
5. [x] **Live test on Supabase.** Tang fills `api/.env`, runs the smoke script against "Capstone". | done when: rows appear in `batches`/`images`/`pipes`, confirm works, logged here. DONE 2026-12-01: storage=supabase; upload 200 (3 photos + 1 non-image -> per-image error), confirm 200, second confirm 409, history search finds it, stats confirmed_total=1. SQL check: status confirmed, model_total=actual_amount=50, flagged=false, confirmed_at set, 4 images (1 error), 50 model pipes, 0 user_added. Batch `1affa6a3-6db8-4496-942f-1fcf45e4fe5a`, DO `SMOKE-20261201170707`: deleted from "Capstone" 2026-12-02 after Tang's "Yes, delete it" (images + pipes cascaded); a separate draft batch `a0a26873-6a21-4998-8e19-dddfcd7906ac` (created 2026-12-01 15:14 UTC; 1 image, 13 pipes) was left alone.
6. [x] **Docs merge.** problem log, decisions, requirement ticks, milestones, retired plans copied with a RETIRED header. DONE 2026-12-01.

Kept from main, not ported: per-image errors (bad photo -> that image gets `error`, request 200) instead of repo's whole-request 413/415.

## Done when
One codebase, all tests green, committed (Tang commits; agents don't). `repo/Tang/api` is no longer used.

## OPEN
- None from the team. Tang: delete the smoke test batch or keep it?

## Risks
- The ported code was written for repo's schema (jsonb pipes); it must be adapted to main's batches -> images -> pipes, not copied.
- Closed 2026-12-01: task 5 passed, so supabase-py update `.data`, the guarded flip, `in_`/`eq` filters and the full flow are proven live.
