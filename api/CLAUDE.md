# API: working rules

Scope: `api/` is my part. `web/`, `demo/` and the model are teammates' work: change them only when the task needs it, and say so.

## How I work
- Ask me when a requirement is unclear or your confidence drops. Do not guess.
- Plan first for anything bigger than a small fix, then build.
- Make a backup (branch + tag) before deleting or moving many files.
- Smallest change that fully solves it. No "for later" code.
- Branch `API`, then a pull request into `main`. Do not push without asking.

## Commands (Windows, from `api/`)
```
python -m venv .venv                                  # Python 3.12
.venv/Scripts/pip install -r requirements-dev.txt
.venv/Scripts/python -m uvicorn app.main:app --port 8000
.venv/Scripts/python -m pytest -q
.venv/Scripts/python -m ruff check .
```
Run pytest and ruff before every commit. If you touch `demo/`, also run `api/.venv/Scripts/python -m pytest demo/tests -q` from the repo root.

## Rules for this code
- `app/detector.py` is the only place model output enters; `app/repo.py` is the only file that imports supabase. Keep it so.
- `InMemoryRepo` must behave like `SupabaseRepo`: change both.
- Never edit an applied migration in `supabase/migrations/`; add a new one.
- Never commit `.env`, `models/` or `samples/`.
- An API shape change goes into `../docs/api-contract.md` in the same commit.
- Do not set `DETECTOR` in `api/.env` (the tests read that file).

## Docs
[overview](docs/overview.md), [security review](docs/security-review.md), [CI/CD](docs/ci-cd.md), [work log](docs/worklog.md), [handoff](docs/handoff.md). Update the work log and handoff when a task ends.
