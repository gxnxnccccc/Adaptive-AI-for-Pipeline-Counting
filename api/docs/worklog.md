# API work log

Newest first. Done with Claude Code.

## 2026-12-12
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
| Detection takes about 5 s per photo (3 photos: p50 15.9 s) | The mock detector's `HoughCircles` | Not tuned: YOLO replaces it |
