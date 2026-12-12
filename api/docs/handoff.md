# Handoff (2026-12-12)

## State
- Branch `API`, latest commit `f28573d`. **Nothing is pushed.** Layout: `api/ web/ demo/ docs/` at the root.
- The API works with the mock detector; tests, lint and the smoke test pass (445 API, 87 demo, 246 web).
- The YOLO path runs in Docker with the weights mounted from `models/best.pt` on this PC (`docker build --build-arg YOLO=1`, see the [overview](overview.md)). Tested only with a stand-in model (`AI/yolov8n.pt`), not the real pipe weights.
- CI/CD is written and reproduced locally on Linux. It has **not run on GitHub** until the branch is pushed. The release image runs the mock detector.
- Agent team (roles, stages, skill-picking rule): [AGENTS.md](../AGENTS.md) and [CLAUDE.md](../CLAUDE.md).
- Never run against a real Supabase project: the latency comparison and the live smoke test with keys.

## Ask first in the next session
These are open. Ask them before building; do not guess.
1. Push `API`, `backup/pre-restructure` and the tag `pre-restructure` to `origin`? (Needed for the first CI run.)
2. Is the real `best.pt` on this PC now, and where? Then run the YOLO image with it and re-measure latency.
3. Do I have Supabase keys in `api/.env` for the memory-vs-Supabase latency run? (Keys stay in the file, never in chat.)
4. Company server: how to reach it, does it run Docker, what sits in front (TLS, login)?
5. Authentication: the API has none, so it must not be exposed to customers. Who builds it, when, and do customers mean outside the university?
6. Ultralytics is AGPL-3.0: who asks the company, and may a YOLO image be published to GHCR?
7. Professor requirement P7 (problem log): restore `problem-log.md` from the backup tag, or keep using [worklog.md](worklog.md)?
8. Is the "How I work" section in `CLAUDE.md` and the skill picks per role in `AGENTS.md` right? (Both are drafts for me to correct.)

## Open items
| Item | Needed from |
|---|---|
| Real `best.pt` into `models/` on this PC (local hosting for now); later where to host it | ML team |
| Company server: access, Docker, reverse proxy, TLS | Company |
| Authentication before customers can reach the app ([security review](security-review.md)) | Me + web owner |
| Ultralytics AGPL-3.0 for a company rollout | Company |
| Make the GHCR package visible to testers | Repository owner |
| Problem log for the professor (P7); the old `problem-log.md` was removed in the restructure | Me |
| Box format, confidence threshold and crop box are still OPEN in the [contract](../../docs/api-contract.md) | ML team |

## Next steps, once the answers are in
1. Push, then check the Actions tab; fix anything that fails on GitHub but passed locally.
2. Real weights: YOLO image test, latency run, tune `DETECTOR_CONF` / `DETECTOR_IMGSZ`.
3. Pull request `API` into `main`.
4. Deploy job and image for the company server; authentication before any customer access.

## After merging to main
- Branches that still use `Tang/...` need a rebase.
- Anyone using the Windows desktop shortcut runs `demo/make-shortcut.bat` again.

## Old documents
Removed files are in the backup tag:
```bash
git show pre-restructure:Tang/docs/problem-log.md
git ls-tree -r --name-only pre-restructure Tang/docs
```
The tag and the branch `backup/pre-restructure` are local until pushed.
