# Handoff (2026-12-12)

## State
- Branch `API`, pushed to `origin` with `backup/pre-restructure` and tag `pre-restructure` (2026-12-12). CI green on GitHub.
- First real model trained (YOLO26s, `ml/`), in `models/best.pt` on this PC; not yet run through the API. Layout: `api/ web/ demo/ docs/` at the root.
- The API works with the mock detector; tests, lint and the smoke test pass (445 API, 87 demo, 246 web).
- The YOLO path runs in Docker with the weights mounted from `models/best.pt` on this PC (`docker build --build-arg YOLO=1`, see the [overview](overview.md)). Tested only with a stand-in model (`AI/yolov8n.pt`), not the real pipe weights.
- CI/CD is written and reproduced locally on Linux. It has **not run on GitHub** until the branch is pushed. The release image runs the mock detector.
- Agent team (roles, stages, skill-picking rule): [AGENTS.md](../AGENTS.md) and [CLAUDE.md](../CLAUDE.md).
- Never run against a real Supabase project: the latency comparison and the live smoke test with keys.

## Answers (2026-12-12)
1. **Push:** yes, `API`, `backup/pre-restructure` and tag `pre-restructure`, to test CI/CD. Goal: CI/CD for the whole project, `main` included, so the whole team gets it.
2. **Weights:** the model is on Roboflow. I am also on the ML team (AI engineer). I fill in [`scripts/roboflow_weights.py`](../scripts/roboflow_weights.py) myself; the key goes in `api/.env` as `ROBOFLOW_API_KEY`.
3. **Supabase keys:** none yet. Latency is measured on the memory instance only.
4. **Company server:** open, no deploy job.
5. **Authentication:** me + web owner, before any customer access. Nothing exposed, no auth code yet.
6. **AGPL:** analyze the Roboflow model first (how it was trained, what can be exported, which license applies), then decide on GHCR.
7. **Problem log (P7):** analyze first; restore `problem-log.md` from the tag only if the work log does not cover P7.
8. **Drafts:** `CLAUDE.md` "How I work" and the `AGENTS.md` skill picks stay as they are.

## Open items
| Item | Needed from |
|---|---|
| Real `best.pt` from Roboflow into `models/` via `scripts/roboflow_weights.py`; later where to host it | Me (ML team) |
| Company server: access, Docker, reverse proxy, TLS | Company |
| Authentication before customers can reach the app ([security review](security-review.md)) | Me + web owner |
| Ultralytics AGPL-3.0 for a company rollout | Company |
| Make the GHCR package visible to testers | Repository owner |
| Problem log for the professor (P7); the old `problem-log.md` was removed in the restructure | Me |
| Box format, confidence threshold and crop box are still OPEN in the [contract](../../docs/api-contract.md) | ML team |

## Next steps
1. Trial 1 done (YOLO26s: test MAE 17.9, 71% of photos within 5%, see the work log); `models/best.pt` is that model. Look at the two worst test photos first (`IMG_20250114_155532`: +545, `IMG_20250205_094527`: -483): label gaps or a model failure? Then trial 2 (YOLO11s, same command with `model=ml/pretrained/yolo11s.pt`); up to 5 trials before re-exporting with "Fit within" 1280.
2. YOLO image test with `models/best.pt`, latency (memory instance).
3. Check counts on real, unstretched photos: the v10 export is stretched to 1280x1280, the API keeps the aspect ratio. A test-split score does not show this gap.
4. Roboflow baseline: new key in `api/.env` (the old one passed through chat: rotate it), `pip install inference-sdk` in `ml/.venv`, run `ml/roboflow_baseline.py`.
5. Pull request `API` into `main` (after the real tests). Branch protection on `main` by the repository owner.
6. Deploy job and image for the company server; authentication before any customer access.

## After merging to main
- Branches that still use `Tang/...` need a rebase.
- Anyone using the Windows desktop shortcut runs `demo/make-shortcut.bat` again.

## Old documents
Removed files are in the backup tag:
```bash
git show pre-restructure:Tang/docs/problem-log.md
git ls-tree -r --name-only pre-restructure Tang/docs
```
The tag and the branch `backup/pre-restructure` are on `origin`.
