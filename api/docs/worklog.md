# API work log

Newest first. Done with Claude Code.

## 2026-12-29
- **Company package:** `Dockerfile.bundle` adds `best.pt` and `best.json` to the YOLO image, so the whole app is handed over as one `.tar` file (1.35 GB). The normal image stays model-free. Steps: [company package](../../docs/company-package.md). No API code changed.
- **Model in it:** YOLO26s at 0.45 (Tang's choice; comparison with v8 in [decisions](../../docs/decisions.md)).
- **Checked:** tester and reviewer PASS. Not verified: loading the file on another computer, and a build of the base image without cache.
- **Merged:** the API work is in `main` (PR #26 and #29).

## 2026-12-14
- **C1:** a model error on one photo no longer loses the upload. The photo gets a fixed `error` text, the others are counted and saved; unreadable files keep their own message (`BadImage`). Contract, guide, future improvements and handoff updated. No field changed.
- **Checked:** new tests failed before the fix; API 497 (1 skipped), ruff, schema unchanged; real model with one forced failure in 3 photos (in-memory repo). Not pushed.
- **Decided:** always `200`, also when every photo fails; one photo per stack.
- **Backup:** YOLO26s and YOLO11s in `ml/weights/` (local paths and git details removed, same boxes on 8 photos); label check zipped to OneDrive. Pushed `525180a`, CI green.
- **Fixes:** D2 (photos with EXIF or XMP are always re-encoded), C5 (`removed` up to 2,000), D4 (`torch` 2.15.0, `torchvision` 0.29.2). API 505 tests, `api-types.ts` unchanged.
- **Integration test:** web app in Edge against the real API and model: [report](integration-test.md). Found: dashboard goes blank on a huge amount, a total missing failed photos can be confirmed, silent cap at 2,000, status label says online when degraded.
- **API fixes from the test:** `actual_amount` max 100,000; `0` refused when every kept photo failed; `DETECTOR_MAX_DET` and `removed` 3,000, Supabase removal in batches of 500 (URL length).

### Problems found (for the report)
| Problem | Cause | What happened |
|---|---|---|
| A `ValueError` from the model showed its text, with file paths, to the app | The route treated every `ValueError` as a bad file | Only `BadImage` text is shown |

## 2026-12-13
- **Merged `main` into `API`** (Tang's YOLO sweep, real-model test, `max_det` warning, launcher fixes) and moved them to the new layout. Kept `DETECTOR_CONF` 0.45 (main had 0.25 for the v8 model); one sweep test now checks "untouched" instead of 0.25. Backup tag `pre-merge-main`. Pushed; CI green on `2047933`.
- **Trial 2 (YOLO11s, imgsz 1280):** 150 epochs, best 125, 2.7 h; P 0.829, R 0.882, mAP50 0.891, mAP50-95 0.707. Valid counting MAE 30.89 at conf 0.30 (YOLO26s: 29.21 at 0.45), so `models/best.pt` stays YOLO26s. Test once at 0.30: MAE 14.47, mean error 9.9%, 75.2% within 5%, bias +5.82 (YOLO26s: 17.9, 10.2%, 71.4%, +0.75).
- **The choice is not settled:** without one mislabelled valid photo the order flips (YOLO11s 28.70 at 0.25, YOLO26s 29.17 at 0.45). YOLO11s also counts the failed test photo right (+3 against -483).
- **Real model checked:** API, YOLO Docker image and a direct model call give the same count on 8 test photos. API 486 tests (1 skipped, no sample photo), demo 121, web 246, ruff, web lint and build pass.
- **Latency (CPU, 3 photos per upload, p50):** YOLO26s 1.24 s, YOLO11s 1.61 s, Docker (YOLO26s) 1.26 s.

- **Hybrid check (valid, 193 photos):** merging both models' boxes hardly changes the count (MAE 28.6 against 28.8 for YOLO11s alone). Flagging photos by low confidence or disagreement works better: about 32% of photos hold 68% of the counts that are off by more than 5%. YOLO11s's own confidence alone reaches 65%. Re-measure once the labels are fixed.
- **Label check:** 268 of 989 photos look wrong (test 32, valid 62, train 174), about 14,500 likely missing labels. List and pictures in `datasets/label-check/` (not in git).
- **Model slot:** `best.json` next to `best.pt` holds the model's name, threshold and image size; the API reads it, environment variables still win. The model now loads at startup, so a broken file stops the API there.
- **Entry test:** `ml/promote.py` installs a model only if it beats the current one on valid. Dry run on YOLO11s: rejected (30.89 against 29.21).
- **`/health`:** lists the models in use with `up` / `down`, and `degraded` when one is down.
- **Docs:** [API guide](../../docs/api-guide.md) for the full-stack team, with examples captured from the running API.
- **Checked:** API 495 tests (1 skipped), entry test 5, demo 121, ruff; real model locally and in the YOLO Docker image (8 photos, same counts as the model alone).
- **Pushed** with tag `api-2026-12-13`; all seven CI checks passed.
- **Improvement review:** [docs/FUTURE-IMPROVEMENTS.md](../../docs/FUTURE-IMPROVEMENTS.md). New findings: the app shows "online" with the mock detector, 16 of 59 badly counted photos have no highlight, one model error loses the whole upload, the worst 10 photos hold 65% of the counting error.
- **CI/CD for every team:** separate `ml` job (also builds the real-model image), new `contract` job (the web's API types must match the API), one `passed` check for branch protection, code owners, pull request template. Guide moved to [docs/ci-cd.md](../../docs/ci-cd.md). Regenerated `web/src/lib/api-types.ts` (full-stack team's file): it was already missing `label`.

### Problems found (for the report)
| Problem | Cause | What happened |
|---|---|---|
| The web's generated API types were out of date (`label` missing) | Nothing checked them | New `contract` job |
| 14 photos have exactly 300 labels | Probably auto-labelled with YOLO's default limit of 300 boxes | Part of the label check list |
| `IMG_20250114_155532` (test): model +545 | Label gap: four small-pipe bundles only partly labelled | Fix in Roboflow, then re-score |
| `DO25110257_3_Pittawat` (valid): 47 labels, about 480 pipes counted by YOLO11s | Label gap: most of the load is unlabelled | Changes which model wins on valid |
| `IMG_20250205_094527` (test): YOLO26s -483 | Model failure on grey pipe ends with tape crosses | YOLO11s counts it within 3 |
| Local `api/.venv` loads OpenCV 4.13, not the pinned 5.1 | `inference-sdk` installed there brought `opencv-python` | Left as is; CI and Docker use the pins |

## 2026-12-12
- **Trial 1 result (YOLO26s, imgsz 1280):** early stop at epoch 116, best epoch 86, 3.1 h on the RTX 4050. Valid: P 0.857, R 0.883, mAP50 0.889, mAP50-95 0.704. Counting error, threshold 0.45 chosen on valid, test split (133 photos, 23,629 pipes): MAE 17.9 pipes per photo, mean error 10.2%, 71.4% of photos within 5%, bias +0.75. Two dense photos (~775 pipes) hold most of the error (+545 and -483); without them MAE is about 10. `best.pt` copied to `models/` (not committed); `DETECTOR_CONF` default 0.25 -> 0.45.
- **Training set-up (`ml/`):** own venv (CUDA torch 2.11 + Ultralytics 8.4.234, same range as the API image). `prep.py` turns a Roboflow export into a training copy, `count_eval.py` measures counting error and picks `DETECTOR_CONF`, `roboflow_baseline.py` measures the hosted Roboflow workflow the same way. Trial 1 (YOLO26s, imgsz 1280, batch 2) is running. CI lints `ml/`.
- **API for the real model:** `DETECTOR_MAX_DET` default 1000 -> 2000. Contract: box format, crop box, boxes vs circles, `label` and method marked implemented; confidence and speed stay OPEN until the counting-error run.
- **Answers to the handoff questions:** recorded in the [handoff](handoff.md). Push approved; the model comes from Roboflow.
- **Roboflow template:** `scripts/roboflow_weights.py` loads `ROBOFLOW_API_KEY` from `api/.env` and writes to `models/`; the Roboflow snippet is pasted in by me. `roboflow` is not added to requirements.
- **Push:** `API`, `backup/pre-restructure` and tag `pre-restructure` pushed for the first CI run.
- **YOLO image:** `docker build --build-arg YOLO=1` adds CPU torch + Ultralytics (1.66 GB); weights are mounted at run time, never baked in. Without weights the container stops with a clear error; with a stand-in model it starts and returns detections. Not tested with the real `best.pt`.
- **Agent team:** roles, stages and skill-picking rule added to `CLAUDE.md` and `AGENTS.md`.

## 2026-12-11
- **Review:** read the API, scanned the git history for secrets (none), audited dependencies. Result: [security review](security-review.md).
- **Restructure:** removed the previous agent and workflow documents, moved everything from `Tang/` to the repository root. Backup: tag `pre-restructure`.
- **Hardening:** pinned runtime dependencies, split off test tools, limited decoded image size.
- **CI/CD:** one Docker image for API + web; GitHub Actions for lint, tests, Docker and secret scan; image publishing to GHCR. All jobs reproduced locally on Linux; not yet run on GitHub.
- **Latency:** added `scripts/latency.py`.

### Problems found (for the report)
| Problem | Cause | What happened |
|---|---|---|
| A huge-dimension image gave a 500 once a pixel limit applied | OpenCV 5 raises `cv2.error` there instead of returning nothing | Caught and reported per photo |
| Setting the OpenCV pixel limit from Python did nothing | OpenCV reads the variable from the process start environment | Set in the Dockerfiles |
| Roboflow v8 export not trainable: no valid split, 21 photos in both train and test, 3-6 augmented copies per photo, stretched to 512 px | Roboflow export settings | New export (v10): 1280 px, no augmentation |
| 91 photos uploaded twice to the Roboflow project, 47 of them across splits | Duplicate uploads, which a Roboflow re-split does not remove | `ml/prep.py` keeps one copy (test > valid > train) |
| Photos with up to 1,557 pipes; Ultralytics keeps 300 boxes, the API kept 1000 | Defaults made for sparse scenes | `max_det=2000` in training, evaluation and the API |
| AutoBatch chose batch 1 on the 6 GB GPU; batch 4 spilled into system RAM (2.2 s/step) | AutoBatch's memory fit failed | Fixed `batch=2` (3.4 GB) |
| Ultralytics saved runs under `runs/detect/ml/runs/` | Relative `project=` is nested by Ultralytics 8.4 | Absolute `project=` path |
| Detection takes about 5 s per photo (3 photos: p50 15.9 s) | The mock detector's `HoughCircles` | Not tuned: YOLO replaces it |
