# Handoff (2026-12-11)

## State
- Branch `API`. Layout: `api/ web/ demo/ docs/` at the root.
- The API works with the mock detector; tests, lint and the smoke test pass. The YOLO path runs in Docker with the weights mounted from `models/best.pt` (weights stay on the PC for now). Tested only with a stand-in model (`AI/yolov8n.pt`), not the real pipe weights.
- CI/CD is written and reproduced locally. It has **not run on GitHub** until the branch is pushed.

## Open items
| Item | Needed from |
|---|---|
| Real `best.pt` into `models/` on this PC (local hosting for now); later where to host it | ML team |
| Company server: access, Docker, reverse proxy, TLS | Company |
| Authentication before customers can reach the app ([security review](security-review.md)) | Me + web owner |
| Ultralytics AGPL-3.0 for a company rollout | Company |
| Make the GHCR package visible to testers | Repository owner |
| The professor asks for a problem log (requirement P7). The old `problem-log.md` was removed in the restructure | Me: restore it or keep using the work log |
| Box format, confidence threshold and crop box are still OPEN in the [contract](../../docs/api-contract.md) | ML team |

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
