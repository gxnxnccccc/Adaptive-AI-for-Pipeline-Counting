# CI/CD

## CI (`.github/workflows/ci.yml`)
Runs on every pull request and every push except to `main`. No secrets needed.

| Job | Checks | Same thing locally |
|---|---|---|
| `api` | ruff (API and `ml/`), API tests, launcher tests | `ruff check .` in `api/` and `ml/`; `pytest` in `api/`; `pytest demo/tests` at the root |
| `web` | lint, vitest, build (Node 24) | in `web/`: `npm ci`, `npm run lint`, `npx vitest run`, `npm run build` |
| `docker` | compose and bundled image build; the container answers `/health` and serves the site | `docker compose build`; `docker build -t spds .` |
| `secrets` | gitleaks over the whole history | `docker run --rm -v "${PWD}:/repo" ghcr.io/gitleaks/gitleaks:v8.30.1 git /repo --redact` |

Red build: open the failed step in the Actions tab, then run the command in the last column. If `secrets` fails, treat the key as leaked and **rotate it**; removing the commit is not enough.

## CD (`.github/workflows/release.yml`)
Runs on a push to `main` and on `v*` tags. It runs all of CI first and publishes nothing if a check fails.

| Trigger | Image tags on `ghcr.io/gxnxnccccc/adaptive-ai-for-pipeline-counting` |
|---|---|
| push to `main` | `latest`, `sha-<commit>` |
| tag `v1.0.0` | `v1.0.0`, `sha-<commit>`, plus a GitHub Release |

Release: `git tag v1.0.0 && git push origin v1.0.0`.

Run a published image:
```bash
docker run -p 127.0.0.1:8000:8000 ghcr.io/gxnxnccccc/adaptive-ai-for-pipeline-counting:latest
docker run -p 127.0.0.1:8000:8000 --env-file api/.env <image>   # with Supabase
```
A new package is private. For others to pull it, the repository owner must grant access or make it public (see the security review first).

Dependabot proposes updates for Python, npm and GitHub Actions monthly.

## Not built yet
- **Published YOLO image.** The published image runs the mock detector. The YOLO image (`--build-arg YOLO=1`) works locally with weights on this PC, see the overview; publishing it waits for the AGPL answer (security review) and a place to host `best.pt`.
- **Deploy to the company server.** Needs: how to reach it, whether it runs Docker, and what sits in front of it (TLS, authentication).
