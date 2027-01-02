"""SSIM/PSNR benchmark of the stored photo (docs/plans/compression-benchmark.md)."""

import argparse
import csv
import datetime
import hashlib
import math
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from statistics import fmean

import cv2
import numpy as np

from app.config import settings
from app.detector import detect

C1 = (0.01 * 255) ** 2
C2 = (0.03 * 255) ** 2
WINDOW = 11
KERNEL = cv2.getGaussianKernel(WINDOW, 1.5, cv2.CV_64F)

# Project assumptions, no source. Fixed before the real run, not moved after (plan, "Good enough").
MIN_SSIM = 0.95
MIN_PSNR = 35
MAX_WEBP_RATIO = 0.8
WEBP_SETTINGS = ("webp-80", "webp-90", "jpeg-80>webp-80")

# What the photos must be for a run to count as P5 evidence (plan, task 5).
MIN_PHOTOS = 5
MIN_BIG_PHOTOS = 3

MOCK_WARNING = "mock detector: count_changed is not evidence about the real model"


def count_note() -> str:
    """What the count columns mean for the detector this run uses (DETECTOR, read at call time)."""
    if settings.detector == "yolo":
        return (
            f"yolo detector (conf {settings.detector_conf}, imgsz {settings.detector_imgsz}): "
            "count_changed is measured with the team model"
        )
    return MOCK_WARNING

LIMITS = """\
- JPEG: cv2 matched Chrome pixel for pixel on one small generated image. Not checked: photos, other
  Chrome versions, Safari, Firefox, Android. File sizes differ by a few percent.
- Resize is not matched: the browser uses canvas drawImage, the benchmark uses INTER_AREA. Not measured.
- WebP: cv2 is close to Chrome, not identical. Some browsers may not encode WebP from canvas at all
  (not checked).
- SSIM/PSNR are numbers, not a human test. cv2 ignores colour profiles (assumed).
"""


def target_size(width: int, height: int, max_side: int = 2048) -> tuple[int, int]:
    """Same formula as targetSize in web/src/lib/compress.ts (floor(x + 0.5) = JS Math.round).

    The default stays at the old 2048: the published results used it (the web sends 3072 since 2027-01-02)."""
    scale = min(1, max_side / max(width, height))
    return max(1, math.floor(width * scale + 0.5)), max(1, math.floor(height * scale + 0.5))


def _require_same_shape(a: np.ndarray, b: np.ndarray) -> None:
    if a.shape != b.shape:
        raise ValueError(f"images differ in shape: {a.shape} vs {b.shape}")


def psnr(a: np.ndarray, b: np.ndarray) -> float:
    """dB over all three channels; inf when identical (cv2.PSNR returns 361 there)."""
    _require_same_shape(a, b)
    mse = float(np.mean((a.astype(np.float64) - b.astype(np.float64)) ** 2))
    return math.inf if mse == 0 else 10 * math.log10(255**2 / mse)


def _blur(x: np.ndarray) -> np.ndarray:
    """Gaussian window mean at every position where the window fits inside the image."""
    edge = WINDOW // 2
    return cv2.sepFilter2D(x, cv2.CV_64F, KERNEL, KERNEL)[edge:-edge, edge:-edge]


def ssim(a: np.ndarray, b: np.ndarray) -> float:
    """Mean SSIM on grayscale: 11x11 Gaussian sigma 1.5, K1 0.01, K2 0.03, L 255."""
    _require_same_shape(a, b)
    if min(a.shape[:2]) < WINDOW:
        raise ValueError(f"SSIM needs at least {WINDOW}x{WINDOW} px, got {a.shape[1]}x{a.shape[0]}")
    x = cv2.cvtColor(a, cv2.COLOR_BGR2GRAY).astype(np.float64)
    y = cv2.cvtColor(b, cv2.COLOR_BGR2GRAY).astype(np.float64)
    mx, my = _blur(x), _blur(y)
    vx = _blur(x * x) - mx * mx
    vy = _blur(y * y) - my * my
    cov = _blur(x * y) - mx * my
    score = ((2 * mx * my + C1) * (2 * cov + C2)) / ((mx**2 + my**2 + C1) * (vx + vy + C2))
    return float(score.mean())


def _decode(data: bytes) -> np.ndarray:
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR) if data else None
    if img is None:
        raise ValueError("cannot decode image")
    return img


def _encode(ext: str, img: np.ndarray, *params: int) -> bytes:
    ok, buf = cv2.imencode(ext, img, params)
    if not ok:
        raise ValueError(f"cannot encode image as {ext}")
    return buf.tobytes()


def _encodings(ref: np.ndarray) -> dict[str, bytes]:
    """Setting -> encoded bytes, in row order. resize-only is a lossless PNG."""
    jpeg80 = _encode(".jpg", ref, cv2.IMWRITE_JPEG_QUALITY, 80)
    upload = _decode(jpeg80)
    return {
        "resize-only": _encode(".png", ref),
        "jpeg-80": jpeg80,
        "jpeg-90": _encode(".jpg", ref, cv2.IMWRITE_JPEG_QUALITY, 90),
        "webp-80": _encode(".webp", ref, cv2.IMWRITE_WEBP_QUALITY, 80),
        "webp-90": _encode(".webp", ref, cv2.IMWRITE_WEBP_QUALITY, 90),
        # what server-side WebP would do: the API receives the JPEG, not the original
        "jpeg-80>webp-80": _encode(".webp", upload, cv2.IMWRITE_WEBP_QUALITY, 80),
        # server JPEG re-encode of the same upload; proof for a jpeg default, not a WebP candidate
        "jpeg-80>jpeg-80": _encode(".jpg", upload, cv2.IMWRITE_JPEG_QUALITY, 80),
    }


def run_photo(data: bytes, detect: Callable[[bytes], dict] | None = detect) -> list[dict]:
    """One row per setting for one photo. detect=None leaves the count fields empty."""
    original = _decode(data)
    height, width = original.shape[:2]
    target = target_size(width, height)
    ref = cv2.resize(original, target, interpolation=cv2.INTER_AREA)  # same size = plain copy
    encodings = _encodings(ref)

    rows = []
    count_ref = None
    for setting, encoded in encodings.items():
        decoded = _decode(encoded)
        back = cv2.resize(decoded, (width, height), interpolation=cv2.INTER_CUBIC)
        size = None if setting == "resize-only" else len(encoded)
        count = None if detect is None else detect(encoded)["count"]
        if setting == "resize-only":
            count_ref = count
        rows.append(
            {
                "setting": setting,
                "source_width": width,
                "source_height": height,
                "target_width": target[0],
                "target_height": target[1],
                "encode_psnr": psnr(decoded, ref),
                "encode_ssim": ssim(decoded, ref),
                "total_psnr": psnr(back, original),
                "total_ssim": ssim(back, original),
                "source_bytes": len(data),
                "encoded_bytes": size,
                "ratio_to_source": None if size is None else size / len(data),
                "ratio_to_jpeg80": None if size is None else size / len(encodings["jpeg-80"]),
                "kept_original": None if size is None else size >= len(data),
                "mock_count_ref": count_ref,
                "mock_count": count,
                "count_changed": None if detect is None else count != count_ref,
            }
        )
    return rows


def _summaries(rows: list[dict]) -> list[dict]:
    """One dict per setting: its Markdown cells, plus the flags the recommendation needs."""
    groups: dict[str, list[dict]] = {}
    for row in rows:
        groups.setdefault(row["setting"], []).append(row)
    jpeg_bytes = fmean(row["encoded_bytes"] for row in groups["jpeg-80"])

    summaries = []
    for setting, group in groups.items():
        cells = {"Setting": setting}
        for loss in ("encode", "total"):
            for metric, digits in (("ssim", 4), ("psnr", 2)):
                values = [row[f"{loss}_{metric}"] for row in group]
                label = f"{loss.capitalize()} {metric.upper()}"
                cells[f"{label} mean"] = f"{fmean(values):.{digits}f}"
                cells[f"{label} worst"] = f"{min(values):.{digits}f}"
        passed = small = False
        mean_bytes = vs_source = vs_jpeg = quality = "-"
        if setting != "resize-only":
            size = fmean(row["encoded_bytes"] for row in group)
            small = size <= MAX_WEBP_RATIO * jpeg_bytes
            # every photo, raw values; total loss is reported, not gated
            passed = all(row["encode_ssim"] >= MIN_SSIM and row["encode_psnr"] >= MIN_PSNR for row in group)
            mean_bytes = f"{size:.0f}"
            vs_source = f"{size / fmean(row['source_bytes'] for row in group):.3f}"
            vs_jpeg = f"{size / jpeg_bytes:.3f}"
            quality = "PASS" if passed else "FAIL"
        counted = group[0]["count_changed"] is not None
        cells["Mean bytes"] = mean_bytes
        cells["vs source"] = vs_source
        cells["vs jpeg-80"] = vs_jpeg
        cells["Count changed"] = f"{sum(row['count_changed'] for row in group)}/{len(group)}" if counted else "-"
        cells["Quality"] = quality
        summaries.append({"setting": setting, "cells": cells, "passed": passed, "small": small})
    return summaries


def _recommendation(summaries: list[dict]) -> str:
    switch = [s["setting"] for s in summaries if s["setting"] in WEBP_SETTINGS and s["passed"] and s["small"]]
    if switch:
        return f"plan a switch to {', '.join(switch)}"
    if any(s["setting"] == "jpeg-80" and s["passed"] for s in summaries):
        return "keep jpeg-80"
    return "none, jpeg-80 fails and no WebP setting qualifies"


def _markdown(rows: list[dict], note: str, photos: int, skipped: int) -> str:
    summaries = _summaries(rows)
    columns = list(summaries[0]["cells"])
    table = [columns, ["---"] * len(columns), *(list(s["cells"].values()) for s in summaries)]
    long_sides = {row["sha256_8"]: max(row["source_width"], row["source_height"]) for row in rows}  # copies count once
    distinct, big = len(long_sides), sum(side > 2048 for side in long_sides.values())
    evidence = distinct >= MIN_PHOTOS and big >= MIN_BIG_PHOTOS
    paragraphs = [
        "# Compression benchmark",
        f"Note: {note}",
        f"Date: {datetime.date.today().isoformat()}, OpenCV {cv2.__version__}, numpy {np.__version__}",
        f"Photos: {photos}, skipped files: {skipped}",
        f"Photos with long side > 2048 px: {big} of {distinct}",
        f"Counts come from the {rows[0]['count_note']}.",
        "Encode loss: the encoded photo against the resized photo. It shows what the JPEG/WebP setting costs.",
        (
            "Total loss: the encoded photo scaled back up against the original. It shows what resize and encode "
            "cost together: the resize drops detail above 2048 px, which the encode loss does not show."
        ),
        (
            f"Thresholds (project assumption, no source): encode loss SSIM >= {MIN_SSIM} and "
            f"PSNR >= {MIN_PSNR} dB on every photo. WebP only if it also averages at least "
            f"{1 - MAX_WEBP_RATIO:.0%} fewer bytes than jpeg-80. Total loss is reported, not gated. "
            "They were proposed after seeing the numbers on the synthetic drawings; the real run must not move them."
        ),
        *([] if evidence else [f"NOT P5 evidence: needs at least {MIN_PHOTOS} photos, {MIN_BIG_PHOTOS} over 2048 px"]),
        f"Recommendation: {_recommendation(summaries)}",
        "\n".join(f"| {' | '.join(cells)} |" for cells in table),
        "## Limits",
        LIMITS,
    ]
    return "\n\n".join(paragraphs)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SSIM/PSNR and bytes per storage setting, for a folder of photos.")
    parser.add_argument("--dir", type=Path, required=True, help="folder of original photos")
    parser.add_argument("--note", required=True, help="what the photos are, written into both files")
    parser.add_argument("--out", type=Path, required=True, help="folder for compression.csv and compression.md")
    parser.add_argument("--no-count", action="store_true", help="skip the detector (DETECTOR=mock or yolo)")
    args = parser.parse_args(argv)

    # Names and paths go to stderr only: it escapes what the terminal cannot show (Thai on cp1252).
    if not args.dir.is_dir():
        print(f"folder not found: {args.dir}", file=sys.stderr)
        return 1

    files = [(path.name, path.read_bytes()) for path in args.dir.iterdir() if path.is_file()]
    rows: list[dict] = []
    photos = skipped = 0
    note = count_note()
    for digest, name, data in sorted((hashlib.sha256(data).hexdigest(), name, data) for name, data in files):
        try:
            photo_rows = run_photo(data, detect=None if args.no_count else detect)
        except (ValueError, cv2.error) as error:
            print(f"skipped {name}: {error}", file=sys.stderr)
            skipped += 1
            continue
        photos += 1
        label = {"note": args.note, "photo": f"photo_{photos:02d}", "sha256_8": digest[:8]}
        rows += [{**label, **row, "count_note": note} for row in photo_rows]
    if not rows:
        print(f"no usable photos in {args.dir}", file=sys.stderr)
        return 1

    args.out.mkdir(parents=True, exist_ok=True)
    with open(args.out / "compression.csv", "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (args.out / "compression.md").write_text(_markdown(rows, args.note, photos, skipped), encoding="utf-8")
    print(f"photos: {photos}, skipped files: {skipped}, rows: {len(rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
