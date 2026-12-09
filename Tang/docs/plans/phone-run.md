# Plan: phone-run (Capstone C4)

Goal: Tang opens the web app on his phone (same Wi-Fi as the PC), photographs pipes, corrects, submits a DO and sees it in History; data lands in Supabase "Capstone". | Requirement: Core "capture/upload" + "send data to backend" (real phone, real camera photos); follows C3 (PC browser, 2026-12-03).

Branch: `tang/phone-run`. Not in scope: Guy's RN app, real model (mock detector stays), HTTPS / cloud hosting.

## Status: DONE 2026-12-08 (not committed)
| Part | State |
|---|---|
| Code (tasks 1-3) | DONE: Vite proxy behind `SPDS_API_PROXY`, launcher `--phone`, `SPDS-phone.bat`, "SPDS phone" shortcut; 50 launcher tests; tester PASS + reviewer PASS |
| Bug fix found by the phone run | DONE 2026-12-07: `crypto.randomUUID` TypeError on plain http over the LAN -> `web/src/lib/id.ts` `newId()`; web 244 tests, tsc/lint/build pass; reviewer PASS |
| Phone run (task 4) | DONE: 2 batches confirmed from the phone on real Supabase "Capstone" (home Wi-Fi 2026-12-07, campus Wi-Fi 2026-12-08), SQL verified by the orchestrator |
| Docs (task 5) | DONE 2026-12-08 |

## Why the phone can't use it today (verified 2026-12-07)
| Part | Now | Effect on a phone |
|---|---|---|
| Vite dev server | listens on `::1` only | phone can't open the page |
| API (uvicorn) | `127.0.0.1` only | phone can't reach it |
| Web -> API URL | `VITE_API_URL=http://localhost:<api_port>` (launcher), `web/.env` also sets one | phone would call itself -> "Can't reach the API" |

## Design: A = Vite dev proxy ("phone mode") (picked)
Phone -> `http://<PC Wi-Fi IPv4>:<web_port>` -> Vite (LAN) -> proxies `/api` + `/health` -> `http://127.0.0.1:<api_port>` -> Supabase.

| Option | Exposed on LAN | Config | Verdict |
|---|---|---|---|
| **A. Vite proxy, same origin** | web port only; API + secret key stay on localhost | no CORS change, one env var | **pick**: least exposure, same pattern as the Docker nginx proxy (tech-stack) |
| B. API on 0.0.0.0 + `VITE_API_URL=http://<LAN IP>:<api_port>` + CORS for LAN origin | web + API ports | IP baked into the web, CORS list, 2 firewall rules | reject: more config, API open to the whole Wi-Fi |
| C. Tunnel (ngrok / cloudflared) = HTTPS | public URL | new tool + account | reject: new dependency, = hosting (out of scope) |

How phone mode switches on: launcher flag `--phone`, started by a new `demo/SPDS-phone.bat` (+ a 2nd Desktop shortcut "SPDS phone" from `make-shortcut.bat`). The existing "SPDS" shortcut stays byte-for-byte the same behaviour.

Key detail: phone mode does NOT pass `VITE_API_URL=''` through the environment (Windows can drop empty env values, and `web/.env` would then win). Instead `vite.config.ts` reads `SPDS_API_PROXY` and, only when it is set, adds the proxy and forces `VITE_API_URL` to `''` (same trick as `--mode demo`, decisions 2026-12-04).

## Tasks
| # | Task | Who | Files | Done when | Time |
|---|---|---|---|---|---|
| 1 | [x] DONE (tester + reviewer PASS). **Vite proxy behind env.** If `process.env.SPDS_API_PROXY` is set: `server.proxy` for `/api` and `/health` -> that URL (`changeOrigin: true`) and define `import.meta.env.VITE_API_URL = ''`. Not set -> config unchanged. | coder | `web/vite.config.ts` | `npm run build` + `npm test` pass; with `SPDS_API_PROXY=http://127.0.0.1:<api>` and API running, `curl http://localhost:<web>/health` returns the API JSON; without the env var, `/health` on the web port is NOT proxied (PC mode unchanged) | 45 min |
| 2 | [x] DONE (tester + reviewer PASS; `lan_ipv4` tries the private route address first; `port_busy` probes 127.0.0.1 + ::1 with a 0.2 s timeout; PC mode drops a stray `SPDS_API_PROXY`; "SPDS phone" Desktop shortcut created 2026-12-07, `SPDS.lnk` untouched). **Launcher phone mode.** `spds_live.py --phone`: pure helpers `pick_lan_ipv4(addrs)` (skip 127.*, 169.254.*; prefer 192.168.* / 10.* / 172.16-31.*) + `lan_ipv4()` (stdlib UDP-connect trick, no packet sent) + `build_envs(phone, api_port, web_url)`; phone mode = web env `SPDS_API_PROXY=http://127.0.0.1:<api_port>`, no `VITE_API_URL`, `npm run dev -- --port <p> --strictPort --host`; API stays `127.0.0.1`, CORS unchanged. After start: print `PHONE: http://<ip>:<web_port>`, storage mode from `/health` (`supabase` / `memory`), and a one-line firewall hint. QR code: skip (needs a new dependency). New `SPDS-phone.bat`; `make-shortcut.bat` also makes "SPDS phone". | coder | `demo/spds_live.py`, `demo/SPDS-phone.bat`, `demo/make-shortcut.bat`, `demo/README.md` (2 lines) | `py -3 demo/spds_live.py` (no flag) starts exactly as before; `--phone` prints a 192.168/10/172.16-31 URL and `storage=supabase` when `api/.env` has keys | 1.5 h |
| 3 | [x] DONE: `demo/tests/test_spds_live.py` 50 tests; tester PASS + reviewer PASS (API stays on 127.0.0.1; no secret reaches the browser; `.env` and `/@fs` paths return 403 from the LAN). **Tests + review.** pytest for the pure helpers (`pick_lan_ipv4` cases: loopback only, link-local, several adapters, none -> None; `build_envs` PC vs phone: PC has `VITE_API_URL=http://localhost:<api>` and no `SPDS_API_PROXY`, phone the reverse). Vitest or curl check for task 1. Full `npm test`, `npm run build`, `api` pytest still green. PC regression: default shortcut, upload 1 photo on the PC browser works. LAN check from the PC itself: `curl http://<LAN IP>:<web>/health` = API JSON. | tester -> reviewer | `demo/tests/test_spds_live.py` (run with `api/.venv` python) | tester PASS + reviewer PASS (reviewer checks: API still bound to 127.0.0.1, no secret in web env, default mode unchanged) | 1 h |
| 4 | [x] DONE 2026-12-08 (results in the checklist below). **Phone run (manual).** See checklist below. | Tang (phone) + orchestrator (SQL) | none | all checklist rows ticked, batch id + DO written in this file | 1 h |
| 5 | [x] DONE 2026-12-08; `web/src` changed (`id.ts`) but `build:demo` was NOT rerun (backlog in `requirements.md`). **Docs.** decisions (phone mode = Vite proxy; HTTPS camera deferred), problem-log (anything that broke, esp. firewall/Wi-Fi), requirements Core line 1 + 4 notes, tech-stack row "Phone on LAN". `build:demo` not needed unless `web/src` changed. | scribe | `docs/*` | rows written; requirement notes cite the batch id | 30 min |

Fits: block 1 = tasks 1-2 (2h15, split over 2 mornings if needed), block 2 = task 3 + 4, task 5 at the end of block 2.

## Task 4 checklist (Tang, phone on the same Wi-Fi)
| # | Step | Pass when | Result (2026-12-07 / 12-08) |
|---|---|---|---|
| 0 | PC: Wi-Fi network profile = **Private** (Settings > Network > Wi-Fi > properties) | shows "Private" | pass: orchestrator checked `Get-NetConnectionProfile` = Private on both home (12-07) and campus (12-08) Wi-Fi, Node.js firewall rule allowed on Private; the phone reached the PC on both home and campus Wi-Fi (campus did NOT block phone-to-PC traffic) |
| 1 | Double-click **SPDS phone**; Windows firewall prompt for Node.js -> tick **Private**, click **Allow** | window prints `PHONE: http://...` and `storage=supabase` | pass: "SPDS phone" shortcut created 2026-12-07; all runs wrote to Supabase "Capstone". The PC's Wi-Fi IP differs per network, so the PHONE URL changes (reopen SPDS phone) |
| 2 | Phone browser: open the PHONE URL; also `<URL>/health` | login page loads; `/health` shows `supabase` | pass (page loads in Chrome/Safari on the phone); `/health` on the phone not recorded |
| 3 | Login (any ID + password `spds`) | Processing page | pass |
| 4 | Take **5 photos** with the phone camera (camera button / file picker -> Camera) of a real pipe stack (or a printed photo of one) | 5 status rows, each with count + boxes, sizes shown (original vs compressed) | first try: picking photos did nothing (`crypto.randomUUID` bug, fixed 2026-12-07). After the fix: 5 phone-camera photos uploaded and detected (batch `0bf88b02-bd20-4745-93bf-87c51f61c2f2`, left as draft, not submitted). Campus 2026-12-08: picker did not open inside a chat app's in-app browser; worked in Chrome/Safari |
| 5 | Result: remove 1 box (or add 1), count changes by 1 | count updates | not exercised from the phone. Box corrections travel in the same confirm request as photo exclusion (exercised 2026-12-08) and were proven on the PC in C3 (2026-12-03) |
| 6 | Submit DO `PHONE-<yyyymmdd>-1` | success, no error toast | pass, with other DO numbers: `DO5646473` (2026-12-07), `DO5746464` (2026-12-08) |
| 7 | Dashboard / History on the phone | the DO is in Recent 10, confirmed, totals match the screen | not recorded separately; row 8 SQL confirms both batches |
| 8 | Orchestrator SQL (read-only) on "Capstone" | batch `confirmed`, 5 images with `storage_path` set, pipes count = shown total, 1 user correction (removed or `user_added`) | pass, 2 batches: `2199af71-6af1-4700-a9f0-01ccd2801cbd` (`DO5646473`, home Wi-Fi): confirmed, 4 phone photos, 4 stored, 0 errors, 38/38, flagged false, no correction. `c9f595e1-b0d8-4836-b64d-baf2df7f5439` (`DO5746464`, campus Wi-Fi): confirmed, 2 phone photos, 2 stored, 0 errors, 1 photo excluded at review, 19 detected -> 7 kept = 7 submitted, flagged false. Only the phone's address talked to the web port during this run. Also a draft `5123b68b-5e99-4d13-b534-75d1ca373c4a` (1 photo, not submitted) |
| 9 | Cleanup: Tang decides keep or delete the batch (delete = his "yes" first, storage objects removed by hand) | decision written here | decided 2026-12-07 (Tang): keep the phone test batches until the report screenshots are done, then delete rows + storage photos. Done 2026-12-09: 8 test batches deleted (rows by SQL after Tang's yes, photos by hand), 0 photos left, bucket private |
| 10 | Close the SPDS phone window | phone URL stops loading | not recorded |

Not counted as phone runs: 2026-12-07 first attempt (accidentally in the PC browser, live in-app camera, which only works on localhost) and 2026-12-08 PC-browser batch `9d1160d4-21b8-4451-91ac-97ffff6bc165` (`DO651656816`, 1 of 2 photos excluded).

## Findings from the phone run
- `crypto.randomUUID()` only exists in secure contexts (https / localhost); plain http over the LAN is not one, so `Processing.tsx` threw a TypeError and no batch started. Fix: `web/src/lib/id.ts` `newId()` (randomUUID -> getRandomValues v4 -> Math.random fallback); test with randomUUID absent written first (failed with the same TypeError). The id is client-side only, never sent to the API.
- A chat app's in-app browser cannot open the photo picker; open the PHONE URL in Chrome / Safari.
- The PC's Wi-Fi IP changes per network; an old PHONE URL fails, reopen SPDS phone for the current one.
- Upload page: the ✕ (remove photo) is disabled after detection by design but still looks clickable -> backlog (`requirements.md`). Fixed 2026-12-08 (branch `tang/locked-x`): the ✕ is hidden once detection is done; still shown + disabled while uploading, usable before upload and after an API error.
- Box-level corrections from the phone were not exercised; covered by C3 on the PC (2026-12-03).

Not needed from the phone: second confirm -> 409 (proven in C3 on the PC).

Optional side benefit (not a task): the 5 phone photos can become P5 benchmark originals ONLY if Tang copies the original files from the phone to `Tang/samples/` (USB / Google Drive). The uploaded copies are already compressed by the web (long side 2048 px, JPEG 0.8, `web/src/lib/compress.ts`), so they are not originals.

## OPEN (Tang decides) - DECIDED 2026-12-07 (Tang): all 3 recommendations (native camera via file picker; second shortcut "SPDS phone"; keep the batch until report screenshots, then delete)
| # | Question | Recommendation |
|---|---|---|
| 1 | In-app live camera (CameraModal, `getUserMedia`) needs HTTPS; on plain http the phone shows the native camera through the file input instead (`DropZone` `capture=environment`, CameraModal already falls back). OK for C4? HTTPS = `@vitejs/plugin-basic-ssl` or mkcert = new dependency + a certificate warning on the phone. | **Accept native camera for C4.** HTTPS later, together with hosting. |
| 2 | Second shortcut "SPDS phone" vs flag only (Tang runs `SPDS-phone.bat` from the folder). | **Second shortcut** (Tang never types commands); needs rerunning `make-shortcut.bat` once. |
| 3 | Keep or delete the phone test batch in "Capstone" after the run. | Keep until the report screenshots are done, then delete. |

## Risks
| Risk | Mitigation |
|---|---|
| Windows firewall: prompt clicked "Cancel" once -> Node silently blocked | Windows Security > Firewall > "Allow an app" > Node.js, tick Private. Launcher prints this hint. |
| Wi-Fi profile is Public, or guest/campus Wi-Fi with client isolation (phones can't reach PCs) | set Private; fallback: phone hotspot, PC joins it |
| Wrong IP printed (VPN, Hyper-V/WSL, Docker adapters) | `pick_lan_ipv4` prefers private ranges; Vite's own "Network:" lines are also printed, use one that matches the phone's Wi-Fi |
| Security: page + API (via proxy) reachable by anyone on that Wi-Fi while the window is open; login is fake; images endpoint has no auth (backlog) | phone mode only on home/own Wi-Fi, close the window after; API + `SUPABASE_SECRET_KEY` never leave localhost (option A); Vite `server.fs` default deny keeps `.env` files unserved |
| Big phone photos (12 MP, 3-6 MB) over Wi-Fi | already handled: web compresses before upload (2048 px, JPEG 0.8); API limit 15 MB/file, 10 files/request |
| iPhone HEIC photos | iOS Safari converts to JPEG when picked through `<input accept=image/*>`; if a row shows "can't decode", log it in problem-log |
| Vite proxy on a slow mock detector request | no proxy timeout by default; 5 photos took seconds in C3 |
