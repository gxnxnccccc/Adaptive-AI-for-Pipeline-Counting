# Handoff (2026-12-13)

## State
- Branch `API`, with `main` merged in (`2047933`, pushed, CI green). Docs commit after it is local until pushed.
- API 486 tests (1 skipped), demo 121, web 246 pass. `DETECTOR_CONF` 0.45, `DETECTOR_IMGSZ` 1280, `DETECTOR_MAX_DET` 2000.
- `models/best.pt` is YOLO26s (git-ignored). Tested through the API and the YOLO Docker image: same counts as the model alone.
- Never run against a real Supabase project.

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
1. Decide the model: YOLO26s (rule: lower MAE on valid as labelled) or YOLO11s (better once the label gap is set aside).
2. Fix labels in Roboflow (`IMG_20250114_155532`, `DO25110257_3_Pittawat`, then look for more), re-export, re-score both.
3. Real unstretched photos in `samples/` through the API: does the count hold?
4. Roboflow baseline, when the key is in `api/.env`.
5. Pull request `API` into `main`; branch protection requiring CI.
6. Tell Tang the threshold is 0.45, not 0.25.

## Decisions (2026-12-12)
1. **Push / CI:** pushing is allowed when I say so. Goal: CI/CD for the whole project, `main` included. CI already checks api, web, demo, docker, secrets and lints `ml/`; branches get it once they contain `main` after the merge.
2. **Model:** trained locally (I am on the ML team, AI engineer), not the hosted Roboflow workflow. The Roboflow snippet became a baseline.
3. **Supabase keys:** none. Latency on the memory instance only.
4. **Company server:** open, no deploy job.
5. **Authentication:** me + web owner, before any customer access. No auth code yet.
6. **AGPL:** still open. A model trained with Ultralytics stays AGPL-3.0; the fallback if the company refuses is RF-DETR (Apache-2.0), which needs a `detector.py` change.
7. **Problem log (P7):** the work log's "Problems found" tables cover it for now; restore `problem-log.md` from the tag only if the professor needs that file.
8. **Drafts:** `CLAUDE.md` "How I work" and the `AGENTS.md` skill picks stay as they are.
9. **Pull request into `main`:** after the real-weights tests, not before.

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
