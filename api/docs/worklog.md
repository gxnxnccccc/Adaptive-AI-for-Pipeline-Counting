# API work log

Newest first. Done with Claude Code.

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
