# CI/CD for every team

Every push and pull request is checked automatically. When a change reaches `main` and all checks pass, the app is packaged and published.

## How a change gets to `main`
1. Branch from the latest `main` and push your work. The checks run on every push.
2. Open a pull request into `main`. GitHub asks the owners of the folders you touched for a review (`.github/CODEOWNERS`).
3. Merge when the **passed** check is green and the review is done.

## Which checks are yours

| Team | Folder | Job | Checks | Run it yourself |
|---|---|---|---|---|
| API | `api/` | `api` | Lint, API tests, launcher tests | in `api/`: `ruff check .`, `pytest`; at the root: `pytest demo/tests` |
| AI / ML | `ml/` | `ml` | Lint, entry test rules, and that the image for the real model builds | in `ml/`: `ruff check .`; at the root: `pytest ml`, `docker build --build-arg YOLO=1 -t spds-yolo .` |
| Full-stack | `web/` | `web` | Lint, tests, build (Node 24) | in `web/`: `npm ci`, `npm run lint`, `npx vitest run`, `npm run build` |
| API + full-stack | both | `contract` | The web's API types match the API | with the API running, in `web/`: `npm run gen:types` |
| Everyone | all | `docker` | The app builds, starts and answers | `docker compose build`, `docker build -t spds .` |
| Everyone | all | `secrets` | No keys in the git history | `docker run --rm -v "${PWD}:/repo" ghcr.io/gitleaks/gitleaks:v8.30.1 git /repo --redact` |
| Everyone | all | `passed` | All of the above | |

## When a check is red
Open the failed step in the Actions tab, then run the command from the table.

- **`contract`:** the API's fields changed. Run `npm run gen:types`, commit `web/src/lib/api-types.ts`, and fix what TypeScript then reports. This is how the full-stack team learns about an API change before it breaks the app.
- **`secrets`:** treat the key as leaked and **rotate it**. Removing the commit is not enough.

## What CI cannot check
- **How well the model counts.** The weights and photos are not in git and there is no GPU. The ML team runs `ml/promote.py` on its own PC before a model goes in ([how](../ml/README.md#put-a-model-in-the-slot)).
- **The real database.** Tests use an in-memory one. Apply a new migration to Supabase **before** merging the code that needs it.

## Publishing (`.github/workflows/release.yml`)
Runs on a push to `main` and on `v*` tags. It repeats all checks first and publishes nothing if one fails.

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
A new package is private. For others to pull it, the repository owner must grant access or make it public (see the [security review](../api/docs/security-review.md) first).

Dependabot proposes updates for Python, npm and GitHub Actions monthly.

## One-time setup (repository owner)
In **Settings → Branches**, add a rule for `main`:
- Require a pull request with 1 approval. Leave "review from Code Owners" off while a folder has only one owner: nobody can approve their own pull request.
- Require the status check **passed**.

Until this is set, the checks only warn: nothing stops a merge.

## Not built yet
- **Published image with the real model.** The published image runs the mock detector. The real one waits for the AGPL answer (security review) and a place to host the model file.
- **Deploy to the company server.** Needs: how to reach it, whether it runs Docker, and what sits in front of it (TLS, authentication).
