# Integration test: web app and API (2026-12-14)

The web app driven in Edge against the real API and the real model (YOLO26s at 0.45), data in memory. Each screen was compared with what the API returned. Looks and design were not tested.

## Problems to fix

> **API side fixed the same day, after this test:** actual amounts above 100,000 are refused (1), `0` is refused when every photo failed (2), and the limit is now 3,000 pipes (3). The web side of 1, 2 and 4 is still open, and there is still no warning when a limit is reached. The table shows what was found before the fixes.

| # | Severity | Problem | How to repeat | Who |
|---|---|---|---|---|
| 1 | **High** | **The dashboard goes blank** (`Maximum call stack size exceeded`) | Confirm a batch with actual amount `99999999`, open the dashboard. Up to 1,000,000 it still works | Full-stack + API |
| 2 | **High** | **A total that misses photos can be confirmed without a flag.** If every photo failed, `0` is prefilled, shown as "matches model" and saved unflagged. If some failed, their pipes are missing from the prefilled total | Make the model fail (or stop it), upload, confirm | Decision, then API + full-stack |
| 3 | Medium | **Counts stop at 2,000 pipes and the operator is not told.** One dataset photo gives 2,082 without the limit. Only the API log warns | Upload a very dense photo | Decision, then API |
| 4 | Medium | **The status label says "online" whenever `/health` answers `200`:** model down (`degraded`), no database (`storage: none`), mock detector. With `npm run dev` and no `web/.env`, it says online although uploads return `404` | Stop the model or the database and watch the label | Full-stack |

**1, cause:** the "model vs actual" chart draws an axis mark every 20 pipes ([DashboardCharts.tsx:252](../../web/src/components/DashboardCharts.tsx#L252)), so a huge value asks for millions of marks. There is no error boundary, so the whole page disappears. One typing mistake does this for every user until 10 newer batches are confirmed. The web form accepts 9 digits and the API has no upper limit. A value above 2,147,483,647 (not possible from the web) would not fit the database column; this was read from the schema, not tested.

## What worked

| Area | Checked |
|---|---|
| Upload | 1 photo; 10 photos (432 pipes, 4.8 s on this PC's CPU); an 11th photo and a text file rejected with a message; a broken image shown as failed and not sent |
| Phone photos | A rotated photo, sent as it is or re-encoded by the web: upright, boxes on the pipes |
| Model failure | 1 of 3 fails: the other 2 counted and saved, the failed one marked; all fail: every photo marked |
| Corrections | Remove 2 and add 1 box: totals and the request were right; removing 1,500 boxes accepted (sent to the API directly) |
| Confirm | Empty fields send nothing; spaces trimmed; Thai text, quotes and new lines kept; same DO number warns first; already confirmed shows the API's message; API down keeps the corrections and retry works |
| Dashboard | Totals, latest 10 and the CSV (30 rows) match the API |
| Outages | API unreachable and no database (`503`): clear message, photos kept, retry works |
| Phone mode | The launcher's proxy setup (same address): upload and confirm |
| Load | 6 uploads at once give the same counts as one at a time |

## Not tested
- Live Supabase (no keys), so stored photos, signed URLs and database limits are untested.
- The Docker images and the nginx proxy (Docker was off; CI builds the images).
- A real phone and camera capture.
- `demo/site` itself. Only the generated types changed since it was built.
- The dashboard has no filters, search or paging, although the API supports them.
