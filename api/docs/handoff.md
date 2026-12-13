# Handoff (2026-12-13)

## State
- Branch `API`, with `main` merged in. Pushed up to `d531c66`, tag `api-2026-12-13` (CI green); later commits are local until pushed.
- API 495 tests (1 skipped), entry test 5, demo 121 pass.
- **Model slot:** `models/best.pt` + `models/best.json` (git-ignored), now YOLO26s at 0.45. New models go in through `ml/promote.py` ([how](../../ml/README.md#put-a-model-in-the-slot)). `/health` lists models as up or down.
- **Full-stack team:** [API guide](../../docs/api-guide.md).
- **CI/CD for every team:** [guide](../../docs/ci-cd.md). An API change fails CI until `web/src/lib/api-types.ts` is regenerated.
- The model is tested through the API and the YOLO Docker image: same counts as the model alone.
- This version with the real model has not run against Supabase. An earlier version with the mock detector passed live tests on "Capstone" (last 2026-12-10).

## Training (`ml/`, details in [ml/README.md](../../ml/README.md))
| | YOLO26s (trial 1) | YOLO11s (trial 2) |
|---|---|---|
| Threshold picked on valid | 0.45 | 0.30 |
| Valid MAE | 29.21 | 30.89 |
| Valid MAE without the mislabelled photo | 29.17 | 28.70 (at 0.25) |
| Test MAE / mean error / within 5% | 17.9 / 10.2% / 71.4% | 14.47 / 9.9% / 75.2% |
| 3-photo upload, CPU p50 | 1.24 s | 1.61 s |

- Weights: `ml/runs/yolo26s-1280/weights/best.pt`, `ml/runs/yolo11s-1280/weights/best.pt` (only on this PC).
- Trials used: 2 of 5 on this export.
- `ml/roboflow_baseline.py` still never run (no key in `api/.env`). By filename, 21 of the 133 test photos were in the v8 training set.

## Next steps
All improvements with evidence, owner and order: **[docs/FUTURE-IMPROVEMENTS.md](../../docs/FUTURE-IMPROVEMENTS.md)**.

1. Me: fix labels in Roboflow from `datasets/label-check/suspicious.csv` (268 photos; the 54 with 50+ missing labels first).
2. Re-export, run both models through `ml/promote.py`, retrain if needed. Don't choose a model before that: the scores are too close for these labels.
3. Per-photo checks ("needs review") with limits set on the fixed labels. Design and open questions: [whiteboard](https://claude.ai/artifact/Lk3k64Yyk8mphXTZBMaysD).
4. Migration to store each model's count per photo and the type per pipe: agreed, SQL in the [contract](../../docs/api-contract.md#planned-migration-model-counts-and-pipe-type-not-applied). Build it on its own branch; apply it to Supabase first, then merge the code.
5. Real unstretched photos in `samples/` through the API: does the count hold?
6. Roboflow baseline, when the key is in `api/.env`.
7. Pull request `API` into `main`; then the repository owner requires the `passed` check on `main`.
8. Tell Tang: the threshold now lives in `best.json`; the v8 model needs its own (`conf` 0.25).

## Decisions (2026-12-12)
1. **Push / CI:** pushing is allowed when I say so. Goal: CI/CD for the whole project, `main` included. Branches get the checks once they contain `main` after the merge.
2. **Model:** trained locally (I am on the ML team, AI engineer), not the hosted Roboflow workflow. The Roboflow snippet became a baseline.
3. **Supabase keys:** none. Latency on the memory instance only.
4. **Company server:** open, no deploy job.
5. **Authentication:** me + web owner, before any customer access. No auth code yet.
6. **AGPL:** still open. A model trained with Ultralytics stays AGPL-3.0; the fallback if the company refuses is RF-DETR (Apache-2.0), which needs a `detector.py` change.
7. **Problem log (P7):** the work log's "Problems found" tables cover it for now; restore `problem-log.md` from the tag only if the professor needs that file.
8. **Drafts:** `CLAUDE.md` "How I work" and the `AGENTS.md` skill picks stay as they are.
9. **Pull request into `main`:** after the real-weights tests, not before.
10. **Black box (2026-12-13):** up to three models. A pipe counts when at least 2 of 3 find it (not an average of the counts). When a fourth arrives, the weakest in the entry test leaves, not the oldest. Build it after the labels are fixed and a third model exists; untested until then. The operator always confirms.

## Open items
| Item | Needed from |
|---|---|
| Where to host `best.pt` beyond this PC | Me (ML team) |
| Company server: access, Docker, reverse proxy, TLS | Company |
| Authentication before customers can reach the app ([security review](security-review.md)) | Me + web owner |
| Ultralytics AGPL-3.0 for a company rollout | Company |
| Make the GHCR package visible to testers; branch protection on `main` | Repository owner |
| Contract: "method" needs ML sign-off ([contract](../../docs/api-contract.md)) | Me |

## After merging to main
- Branches that still use `Tang/...` need a rebase (and get CI only after that).
- Anyone using the Windows desktop shortcut runs `demo/make-shortcut.bat` again.

## Old documents
Removed files are in the backup tag (also on `origin`):
```bash
git show pre-restructure:Tang/docs/problem-log.md
git ls-tree -r --name-only pre-restructure Tang/docs
```
