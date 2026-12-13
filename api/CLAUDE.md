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
[overview](docs/overview.md), [security review](docs/security-review.md), [CI/CD](../docs/ci-cd.md), [work log](docs/worklog.md), [handoff](docs/handoff.md). Update the work log and handoff when a task ends.

## Agent team
Spawn agents only when I ask for the team (each one is a full session). Otherwise work alone and follow the same rules. Per-role detail: [AGENTS.md](AGENTS.md).

| Role | Does | Skills (starting picks) |
| --- | --- | --- |
| Senior software developer | Design, fixes, refactors, CI/Docker | `/ponytail` (always), `/simplify`, `/engineering:debug` |
| API developer | Routes, `repo.py` adapters, API contract, migrations | `/ponytail`, `/engineering:system-design` (new endpoints), `/engineering:documentation` |
| QA tester | Tests, smoke run, tries to break it | `/engineering:testing-strategy`, `/run` |
| Senior security auditor | Read-only audit, ranked findings | `/code-review`, `/security-review`, `/ponytail:ponytail-audit` |

**Stages: flow or parallel**
1. **Plan**: API developer alone, I approve. (flow)
2. **Build**: senior developer and API developer in parallel only if they touch different files; the same file means one after the other.
3. **Check**: QA tester and security auditor in parallel. Neither edits app code.
4. **Fix**: findings go back to the developer, then Check again on the changed files only. (flow)
5. **Ship**: one agent updates the work log and handoff and commits. Push only after I say so.

**Before spawning any agent**: read the skill list available right now, pick the skills that fit the role (the table is only a starting point, skills get installed and removed), and write "invoke these first with the Skill tool: ..." in the agent's prompt. If no skill fits, say so; never invent a name. Put the skills used in the work log entry.