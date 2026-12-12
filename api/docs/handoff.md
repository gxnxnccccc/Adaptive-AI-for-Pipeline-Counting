# Handoff (2026-12-12, end of day)

## State
- Branch `API`. Pushed up to `5d6c76a`; **`bd08e12` (DETECTOR_CONF 0.45 + trial 1 results) and the handoff commit are local only.** `backup/pre-restructure` and tag `pre-restructure` are on `origin`.
- CI on GitHub: green on both pushes (api incl. `ml/` lint, web, docker, secrets). The release job (`main`) has not run: it runs once `API` is merged.
- API: 445 tests and ruff pass. Mock detector by default. `DETECTOR_CONF` 0.45, `DETECTOR_IMGSZ` 1280, `DETECTOR_MAX_DET` 2000.
- First real model: YOLO26s, in `models/best.pt` on this PC (git-ignored, copy of `ml/runs/yolo26s-1280/weights/best.pt`). **Not yet run through the API or the Docker YOLO image.**
- Layout: `api/ web/ demo/ docs/ ml/` at the root. Agent team: [AGENTS.md](../AGENTS.md), [CLAUDE.md](../CLAUDE.md).
- Never run against a real Supabase project: the latency comparison and the live smoke test with keys.

## Training (`ml/`, details in [ml/README.md](../../ml/README.md))
- Venv `ml/.venv`: CUDA torch 2.11 (cu128) + Ultralytics 8.4.234, on an RTX 4050 Laptop (6 GB). `batch=2`, absolute `project=` path.
- Data: Roboflow project `final-project-kfecg`, version 10, unzipped in `datasets/v9/` (CC BY 4.0, 4 classes: `c-shape pipe`, `circular pipe`, `no hole pipe`, `rectangular pipe`; all counted). Stretched to 1280x1280, no augmentation. `ml/prep.py` -> `datasets/v9-prep/`: 91 duplicate uploads dropped, train 662 / valid 194 / test 133 photos, no photo in two splits. Old export v8 in `datasets/v8/` (unusable: 512 px, augmented, leaks).
- Trial 1, YOLO26s, imgsz 1280: early stop at epoch 116 (best 86), 3.1 h. Valid mAP50 0.889, mAP50-95 0.704. Counting error on test at conf 0.45: **MAE 17.9 pipes per photo (about 178 per photo), mean error 10.2%, 71.4% of photos within 5%, bias +0.75**. Two photos hold most of the error: `IMG_20250114_155532` (+545 of 779) and `IMG_20250205_094527` (-483 of 771).
- Trials used: 1 of 5 on this export. After 5 failed trials: re-export with "Fit within" 1280 and split 70/15/15.
- `ml/roboflow_baseline.py` (hosted workflow `final-project-8-v8-logic`, same metrics) is written but **never run**: it needs a new key and `inference-sdk`. It assumes the output holds a `predictions` list; if not, it stops and prints the first result.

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
| Contract: "method" needs ML sign-off, "speed" needs the latency run ([contract](../../docs/api-contract.md)) | Me |

## After merging to main
- Branches that still use `Tang/...` need a rebase (and get CI only after that).
- Anyone using the Windows desktop shortcut runs `demo/make-shortcut.bat` again.

## Old documents
Removed files are in the backup tag (also on `origin`):
```bash
git show pre-restructure:Tang/docs/problem-log.md
git ls-tree -r --name-only pre-restructure Tang/docs
```
