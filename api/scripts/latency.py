"""Compare request latency between running API instances (e.g. in-memory vs Supabase).

Run from api/, with the servers already running:
  .venv/Scripts/python -m scripts.latency --base http://127.0.0.1:8001 http://127.0.0.1:8002 --dir ../samples

Prints a markdown table of p50 / p95 per endpoint. Per base URL: one unmeasured warm-up, then --runs rounds.
Against Supabase it WRITES REAL ROWS: one draft batch per round (+ warm-up), operator_id "latency". Clean up with
  delete from batches where operator_id = 'latency';   -- images and pipes cascade; stored photos stay in the bucket
"""

import argparse
import statistics
import time
from pathlib import Path

import httpx

SUFFIXES = {".jpg", ".jpeg", ".png", ".webp"}


def summarize(seconds: list[float]) -> tuple[float, float]:
    """-> (p50, p95) in milliseconds. Needs at least 2 samples."""
    p95 = statistics.quantiles(seconds, n=20, method="inclusive")[-1]
    return statistics.median(seconds) * 1000, p95 * 1000


def timed(client: httpx.Client, method: str, url: str, **kw) -> float:
    start = time.perf_counter()
    client.request(method, url, **kw).raise_for_status()  # an error reply is never counted as a fast one
    return time.perf_counter() - start


def measure(base: str, photos: list[tuple[str, bytes]], runs: int) -> list[str]:
    files = [("images", photo) for photo in photos]
    calls = {
        "POST /api/counts": ("POST", "/api/counts", {"files": files, "data": {"operator_id": "latency"}}),
        "GET /api/counts": ("GET", "/api/counts", {}),
        "GET /api/stats": ("GET", "/api/stats", {}),
    }
    with httpx.Client(base_url=base, timeout=120) as client:
        storage = client.get("/health").raise_for_status().json()["storage"]
        rows = []
        for name, (method, url, kw) in calls.items():
            timed(client, method, url, **kw)  # warm-up: first call builds the database client
            p50, p95 = summarize([timed(client, method, url, **kw) for _ in range(runs)])
            rows.append(f"| {base} | {storage} | {name} | {p50:.0f} | {p95:.0f} |")
    return rows


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--base", nargs="+", required=True, help="one or more API base URLs")
    ap.add_argument("--dir", type=Path, required=True, help="folder with photos")
    ap.add_argument("--count", type=int, default=3, help="photos per upload (default 3)")
    ap.add_argument("--runs", type=int, default=20, help="measured rounds per endpoint, at least 2 (default 20)")
    args = ap.parse_args()
    if args.runs < 2:
        ap.error("--runs must be at least 2")
    paths = sorted(p for p in args.dir.iterdir() if p.suffix.lower() in SUFFIXES)[: args.count]
    if not paths:
        ap.error(f"no photos in {args.dir}")
    photos = [(p.name, p.read_bytes()) for p in paths]

    print(f"{len(photos)} photos, {sum(len(d) for _, d in photos)} bytes per upload, {args.runs} runs\n")
    print("| API | storage | endpoint | p50 ms | p95 ms |\n|---|---|---|---|---|")
    for base in args.base:
        print(*measure(base, photos, args.runs), sep="\n")


if __name__ == "__main__":
    main()
