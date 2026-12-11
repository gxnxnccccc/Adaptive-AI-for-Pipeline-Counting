# Security and readiness review (2026-12-11)

**Verdict:** ready for local use and a supervised demo. **Not ready to be reachable by customers or the internet**, because there is no authentication.

## What was checked
| Check | Result |
|---|---|
| Secrets in git history (`gitleaks`, 68 commits, plus a manual pattern search) | None. Only fake keys in tests |
| `.env` ever committed | No (only `.env.example`) |
| Known vulnerabilities: `pip-audit` (runtime), `npm audit --omit=dev` | None found |
| `npm audit` including dev tools | 10 (9 moderate, 1 critical `cross-spawn`), all under `eslint`; not shipped, not fixed |
| Manual code read of `app/` and the 4 migrations | Findings below |
| Tests | 445 API + 87 launcher + 246 web pass; smoke test passes (memory mode) |
| Bundled image | Runs as non-root, contains no `.env` |

Not checked: live Supabase (no keys used in this review), the YOLO path with real weights (none on this PC), load testing, penetration testing.

## What already protects the data
- Row Level Security on all tables with no policies; the photo bucket is private. Only the server's secret key can read or write.
- Photos are reached through signed URLs that expire in 10 minutes.
- Database and storage errors are shortened before they reach the client.
- Search text is stripped of query characters; ids are checked to be UUIDs.
- The web file server cannot read outside its folder.

## Fixed in this review
- A tiny image claiming huge dimensions could exhaust memory. The Docker images now cap decoding at 100 MP, and the resulting OpenCV error is a per-photo error instead of a 500.

## Open risks
| Severity | Risk | Suggested fix |
|---|---|---|
| High | **No authentication.** Anyone who can reach the API can upload, confirm any draft, and read every record and photo. The web password is cosmetic | Before exposing it: at least a password at the reverse proxy; properly, Supabase Auth tokens checked by the API |
| Medium | `operator_id` is whatever the client sends, so the history does not prove who counted | Comes with real authentication |
| Medium | No rate limit, and the single container has no total request size limit (docker compose has nginx at 160 MB) | Reverse proxy on the server |
| Medium | Stored photos can keep EXIF data, including GPS, when re-encoding would not make them smaller (see the contract, "Privacy limit") | Always strip EXIF |
| Medium | The 100 MP cap is set only in the Dockerfiles; a local run keeps OpenCV's default (about 1 gigapixel) | Set the variable where the server is started |
| Low | Memory mode keeps every photo in RAM until restart | Use Supabase for anything long-running |
| Low | Two simultaneous confirms of one draft can mix their corrections (`repo.py`, `confirm_batch`) | Database transaction (RPC) |
| Low | Only direct Python dependencies are pinned, not their dependencies | Add a lock file if builds drift |
| Licence | The YOLO runtime (Ultralytics) is AGPL-3.0: fine for the capstone, a company rollout needs compliance or a commercial licence | Ask the company before shipping |

## Local running
`docker run -p 8000:8000` and `docker compose up` publish on **all network interfaces**. On a shared network use `-p 127.0.0.1:8000:8000`.
