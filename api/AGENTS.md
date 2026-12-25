# Instructions for coding agents

Read [CLAUDE.md](CLAUDE.md) and follow it; it applies to every agent, not only Claude.
Current state and open items: [docs/handoff.md](docs/handoff.md).
Short version: ask instead of guessing, smallest change, run `pytest` and `ruff check`, never commit secrets, do not push without asking.

## The team

Each agent has one role. Stay in it; if the task needs another role, say so in your report instead of doing it.

| Role | May write | Must not | Report back |
| --- | --- | --- | --- |
| Senior software developer | Files in the list the lead gave you (`api/app`, CI, Dockerfile, scripts) with the smallest change that works, plus a small test for non-trivial logic | Edit files outside your list, add "for later" code, push | What changed, checks run, what you did not check |
| API developer | `api/app/routes`, `api/app/repo.py` (both repos together), `api/supabase/migrations` (new files only), `docs/api-contract.md` | Edit an applied migration, import supabase outside `repo.py`, change an API shape without the contract | Endpoints touched, contract diff, checks run |
| QA tester | Tests under `api/tests` and `demo/tests` only | Change app code to make a test pass | Pass/fail counts, each failure with the request that caused it, what you did not try |
| Senior security auditor | Nothing. Read-only | Edit any file, run anything against a real Supabase project | Findings ranked high/medium/low, each with file:line, how it is reached and a fix; also what you could not check |

The lead (the main Claude session) merges the reports, updates [docs/security-review.md](docs/security-review.md) from the auditor's findings, and decides what is fixed.

## Stages

1. **Plan**: API developer alone. Output is a plan I approve. (flow)
2. **Build**: senior developer and API developer in parallel only when their file lists do not overlap. Overlap means one after the other.
3. **Check**: QA tester and security auditor in parallel; both only read app code.
4. **Fix**: every finding goes to one developer, then Check runs again on the changed files only. (flow)
5. **Ship**: one agent updates [docs/worklog.md](docs/worklog.md) and [docs/handoff.md](docs/handoff.md) and commits. Push only after I say so.

Parallel safety: give each agent an explicit list of files it may write. Two agents never write the same file.

## Before the lead spawns an agent

1. Read the skill list available now. Do not rely on the table below; skills get installed and removed.
2. Pick the skills that fit this role and this task.
3. Put them in the prompt: "Invoke these first with the Skill tool: ...". Also give the file list, the stage, and the report format above.
4. If no skill fits, tell the agent and do not invent a name.
5. Record the skills used in the work log.

Starting picks (checked against what was installed on 2026-12-12):

| Role | Skills |
| --- | --- |
| Senior software developer | `ponytail:ponytail` (always), `simplify`, `engineering:debug` |
| API developer | `ponytail:ponytail`, `engineering:system-design`, `engineering:documentation` |
| QA tester | `engineering:testing-strategy`, `run` |
| Senior security auditor | `code-review`, `security-review`, `ponytail:ponytail-audit` |
