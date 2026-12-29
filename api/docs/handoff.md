# Handoff (2026-12-29)

## Read first
1. This file: state, next steps, decisions.
2. [Future improvements](../../docs/FUTURE-IMPROVEMENTS.md): what to improve, with evidence, team and order (codes A1 to D6).
3. [api/CLAUDE.md](../CLAUDE.md): working rules and commands.

When the task needs it: [API contract](../../docs/api-contract.md) and [API guide](../../docs/api-guide.md) (fields), [ml/README.md](../../ml/README.md) (training, entry test), [CI/CD](../../docs/ci-cd.md), [security review](security-review.md), [work log](worklog.md) (history).

## State
- The API work is merged into `main` (PR #26 and #29), without `ml/weights/`; the old `Tang/` folders are gone there. Start new branches from `main`.
- Branch `API` holds the model backup. **Do not merge `API` itself into `main`.**
- **Company package (2026-12-29):** the app and YOLO26s in one `.tar` file, built with `Dockerfile.bundle` ([how](../../docs/company-package.md)). On branch `tang/company-bundle`, not merged yet. Not verified: loading the file on another computer, and a build of the base image without cache.
- API 505 tests (1 skipped), entry test 5, demo 121 pass.
- **Model slot:** `models/best.pt` + `models/best.json` (git-ignored), now YOLO26s at 0.45. New models go in through `ml/promote.py` ([how](../../ml/README.md#put-a-model-in-the-slot)). `/health` lists models as up or down.
- **Done 2026-12-14:** C1 (a model error costs that photo only), D2 (no location data stored), C5 (remove up to 2,000 boxes), D4 (`torch` pinned). No field changed. Then, from the integration test: `actual_amount` up to 100,000, no `0` confirm when every photo failed, up to 3,000 pipes per photo (removed 500 at a time).
- **Backup:** both models in `ml/weights/` (public). Label list and pictures zipped in OneDrive `SPDS-backup/`.
- **Integration test (web + API, 2026-12-14):** [report](integration-test.md). Two high problems: the dashboard can go blank, and a total that misses photos can be confirmed.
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

- Weights: `ml/runs/yolo26s-1280/weights/best.pt`, `ml/runs/yolo11s-1280/weights/best.pt`; copies in `ml/weights/`.
- Trials used: 2 of 5 on this export.
- `ml/roboflow_baseline.py` still never run (no key in `api/.env`). By filename, 21 of the 133 test photos were in the v8 training set.

## Next steps
Codes are from [Future improvements](../../docs/FUTURE-IMPROVEMENTS.md).

**Mine**
1. The pull request is merged: tell everyone that `Tang/...` has moved. The repository owner then requires the `passed` check.
2. Tell the full-stack team about the [integration test](integration-test.md) problems.
3. Fix the labels in Roboflow from `datasets/label-check/suspicious.csv` (268 photos; the 54 with 50+ missing labels first).
4. Put 10 or more counted, unstretched phone photos in `samples/` (B3).
5. Tell Tang: the threshold now lives in `best.json`; the v8 model needs its own (`conf` 0.25).

**Claude can start now (nothing above blocks it)**
1. A6: a "limit reached" field, only if the full-stack team will show it. A5's partial case would need a Supabase migration (`flagged` is computed by the database).
2. B4: fairer entry test.
3. B5: photos of one delivery kept in one split. It changes the splits, so old and new scores can't be compared; do it together with the re-export.
4. C2: model counts and pipe type. Own branch; the [SQL](../../docs/api-contract.md#planned-migration-model-counts-and-pipe-type-not-applied) goes to Supabase before the code is merged.

**After the labels are fixed**
1. Re-export, run both models through `ml/promote.py`, retrain if needed. Don't choose a model before that.
2. A2: "needs review" per photo, limits set on the fixed labels.
3. Three-model voting, once a third model exists (decision 10).

**Questions still open**

## Decisions
1. **Push / CI:** pushing is allowed when I say so. Goal: CI/CD for the whole project, `main` included. Branches get the checks once they contain `main` after the merge.
2. **Model:** trained locally (I am on the ML team, AI engineer), not the hosted Roboflow workflow. The Roboflow snippet became a baseline.
3. **Supabase keys:** none. Latency on the memory instance only.
4. **Company server:** open, no deploy job.
5. **Authentication:** me + web owner, before any customer access. No auth code yet.
6. **AGPL:** still open. A model trained with Ultralytics stays AGPL-3.0; the fallback if the company refuses is RF-DETR (Apache-2.0), which needs a `detector.py` change.
7. **Problem log (P7):** the work log's "Problems found" tables cover it for now; restore `problem-log.md` from the tag only if the professor needs that file.
8. **Drafts:** `CLAUDE.md` "How I work" and the `AGENTS.md` skill picks stay as they are.
9. **Pull request into `main`:** after the real-weights tests, not before. Done: merged (PR #26 and #29).
10. **Black box (2026-12-13):** up to three models. A pipe counts when at least 2 of 3 find it (not an average of the counts). When a fourth arrives, the weakest in the entry test leaves, not the oldest. Build it after the labels are fixed and a third model exists; untested until then. The operator always confirms.
11. **Model errors (2026-12-14):** per photo, always `200`, also when every photo fails.
12. **One photo per stack (2026-12-14):** adding up the photos is correct. The app should say so (C3, full-stack).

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
