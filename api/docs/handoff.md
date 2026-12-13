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

## Ask first in the next session
1. Push the local commits (`bd08e12` and the handoff commit) to `API`?
2. Is the Roboflow key rotated and the new one in `api/.env` as `ROBOFLOW_API_KEY`? (Never in chat.) Run the baseline?
3. Where are real, unstretched yard photos for the aspect-ratio check (`samples/`?), and how many have a known count?
4. Should `c-shape pipe` and `no hole pipe` count in the total? (Assumed yes: the API counts every box.)
5. Trial 2: YOLO11s as planned, or first fix the two worst photos' labels in Roboflow if they turn out to be label gaps?

## Next steps
1. Look at the two worst test photos (predictions drawn on them): label gaps or model failure?
2. Trial 2: YOLO11s, same command with `model=ml/pretrained/yolo11s.pt name=yolo11s-1280`; compare by `ml/count_eval.py` (threshold on valid, test once). Larger models (`m`) only if clearly better and they fit in 6 GB.
3. API with the real model: `DETECTOR=yolo` locally and the Docker YOLO image (`--build-arg YOLO=1`, weights mounted); latency with `api/scripts/latency.py` (memory instance). Fill "speed" in the contract.
4. Real unstretched photos through the API: does the count hold? If not, re-export with "Fit within".
5. Roboflow baseline run, if the key is ready.
6. Pull request `API` into `main`; ask the repository owner (`gxnxnccccc`, I may have the rights) for branch protection requiring CI.
7. Later: deploy job for the company server, authentication before customer access, AGPL answer.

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
