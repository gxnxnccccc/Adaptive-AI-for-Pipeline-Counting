"""Tests for scripts/compression_benchmark.py (docs/plans/compression-benchmark.md).

Task 1 signatures (images are uint8 BGR arrays, h x w x 3, as cv2.imdecode(IMREAD_COLOR) returns):

    target_size(width: int, height: int, max_side: int = 2048) -> tuple[int, int]
        (width, height), same rule as web/src/lib/compress.ts targetSize:
        long side capped, aspect kept, never upscaled, at least 1 px, JS Math.round = floor(x + 0.5).
    psnr(a, b) -> float
        dB over all three channels; inf when identical.
    ssim(a, b) -> float
        uint8 grayscale (cv2.COLOR_BGR2GRAY), then float64: 11x11 Gaussian sigma 1.5,
        K1 0.01, K2 0.03, L 255, 5 px border dropped, mean.
    psnr and ssim raise ValueError when the shapes differ.
    ssim raises ValueError when a side is under 11 px.

Task 2 signature:

    run_photo(data: bytes, detect: Callable[[bytes], dict] | None = app.detector.detect) -> list[dict]
        Seven rows, in SETTINGS order (below). Each row is a plain dict with exactly the keys of
        FIELDS (below), in that order, so it can go straight into csv.DictWriter.
        ValueError when data cannot be decoded (empty bytes included).

        O = the decoded source, R = O resized to target_size (INTER_AREA; R is O when no resize),
        E = the decoded encoding ("resize-only": E = R).
        Encodings are cv2.imencode with only the quality set. "jpeg-80>webp-80" is WebP 80 and
        "jpeg-80>jpeg-80" is JPEG 80 of the decoded "jpeg-80" (server WebP / server JPEG re-encode of
        a web upload), the others are made from R.

        setting                         name from SETTINGS
        source_width, source_height     size of O
        target_width, target_height     size of R and E
        encode_psnr, encode_ssim        E against R
        total_psnr, total_ssim          E resized to O's size (INTER_CUBIC) against O
        source_bytes                    len(data)
        encoded_bytes                   None for "resize-only"
        ratio_to_source                 encoded_bytes / source_bytes, None for "resize-only"
        ratio_to_jpeg80                 encoded_bytes / those of "jpeg-80", None for "resize-only"
        kept_original                   encoded_bytes >= source_bytes (the compress.ts rule), None for
                                        "resize-only"; the scores stay those of E
        mock_count_ref                  detector count on the lossless PNG of R, same in every row
        mock_count                      detector count on the encoded bytes ("resize-only": the ref)
        count_changed                   mock_count != mock_count_ref

        detect is called exactly once per row, in row order ("resize-only" gets the PNG of R), and
        only its ["count"] is read. With detect=None the three count fields are None (--no-count).

Task 3 command, from api/ (real command: python -m scripts.compression_benchmark):

    main(argv: Sequence[str] | None = None) -> int
        --dir FOLDER --note TEXT --out FOLDER [--no-count]; the first three are required (argparse,
        so a missing one is SystemExit 2). The module ends with: raise SystemExit(main()).

        Reads every file directly in --dir (no subfolders) and calls the module-level
        run_photo(data, detect=...) on it; --no-count passes detect=None. A file for which it raises
        ValueError or cv2.error is skipped. Skipped names are printed to the terminal only (must not
        crash on a non-ASCII name in a cp1252 terminal) and take no photo number.
        Photos are ordered by the SHA-256 of their bytes: photo_01, photo_02, ...

        Returns 0, or 1 with a message on stderr and nothing written (--out not created either):
        "folder not found" + the folder, or "no usable photos".

        Writes to --out (created if missing), UTF-8, no file names or paths in either:
        compression.csv  CSV_COLUMNS (below), one row per photo x setting, no timestamp. FIELDS hold
                         str(value), "" for None. count_note is the same in every row: MOCK_WARNING
                         when DETECTOR=mock; with DETECTOR=yolo a note that starts "yolo detector",
                         names conf + imgsz and never says "mock" (YOLO Task 5). The mock_count*
                         column names stay as they are (CSV shape unchanged).
        compression.md   Before the table: the note, date (ISO), "OpenCV <version>",
                         "numpy <version>", that count_note, and these lines:
            Photos: <used>, skipped files: <n>
            Photos with long side > 2048 px: <n> of <N>
                N = distinct usable photos (by SHA-256: copies count once), n = those whose source long
                side is over 2048. "Photos:", the CSV rows and the numbering still count every file.
            NOT P5 evidence: needs at least 5 photos, 3 over 2048 px
                A line of its own, before the Recommendation line, only when N < 5 or n < 3.
            Encode loss: the encoded photo against the resized photo...
            Total loss: the encoded photo scaled back up against the original...
            Thresholds ...  (holds "assumption", "SSIM >= 0.95", "PSNR >= 35 dB" and "20%")
                Anywhere in the md (line breaks do not matter): "resize drops detail above 2048 px",
                "proposed after seeing the numbers on the synthetic drawings" and "real run must not
                move them".
            Recommendation: <one of the three below>
                         Table with MD_COLUMNS (below), one row per setting, header "| Setting | ...":
            SSIM 4 decimals, PSNR 2 (inf as "inf"), Mean bytes 0, ratios 3, no value "-".
            vs source / vs jpeg-80 = mean encoded bytes / mean source (jpeg-80) bytes.
            Count changed = "<photos changed>/<photos>", "-" with --no-count.
            Quality = PASS when the WORST photo has encode SSIM >= 0.95 and encode PSNR >= 35 (raw
            values, not the rounded ones), else FAIL; "-" for resize-only. Total loss is not gated.
                         Last, a "## Limits" section (the plan's limits: Chrome, INTER_AREA, WebP).

        A WebP setting (webp-80, webp-90, jpeg-80>webp-80) qualifies when its Quality is PASS and its
        mean bytes are <= 0.8 x the jpeg-80 mean bytes. "jpeg-80>jpeg-80" is never named: it is
        not a WebP switch candidate (its row is proof for a server JPEG re-encode).
            "Recommendation: plan a switch to <qualifying settings, comma separated>"
            "Recommendation: keep jpeg-80"          none qualifies, jpeg-80 is PASS
            "Recommendation: none, jpeg-80 fails and no WebP setting qualifies"

No scripts/__init__.py is needed: pytest.ini has pythonpath = . and scripts is a namespace package.
"""

import csv
import datetime
import functools
import hashlib
import math
import os
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

from app.config import settings
from app.detector import detect
from scripts.compression_benchmark import psnr, ssim, target_size

C1 = (0.01 * 255) ** 2
C2 = (0.03 * 255) ** 2


SETTINGS = ["resize-only", "jpeg-80", "jpeg-90", "webp-80", "webp-90", "jpeg-80>webp-80", "jpeg-80>jpeg-80"]
N = len(SETTINGS)
FIELDS = [
    "setting",
    "source_width",
    "source_height",
    "target_width",
    "target_height",
    "encode_psnr",
    "encode_ssim",
    "total_psnr",
    "total_ssim",
    "source_bytes",
    "encoded_bytes",
    "ratio_to_source",
    "ratio_to_jpeg80",
    "kept_original",
    "mock_count_ref",
    "mock_count",
    "count_changed",
]
CSV_COLUMNS = ["note", "photo", "sha256_8", *FIELDS, "count_note"]
MD_COLUMNS = [
    "Setting",
    "Encode SSIM mean",
    "Encode SSIM worst",
    "Encode PSNR mean",
    "Encode PSNR worst",
    "Total SSIM mean",
    "Total SSIM worst",
    "Total PSNR mean",
    "Total PSNR worst",
    "Mean bytes",
    "vs source",
    "vs jpeg-80",
    "Count changed",
    "Quality",
]
MOCK_WARNING = "mock detector: count_changed is not evidence about the real model"


def _flat(value, h=24, w=32):
    return np.full((h, w, 3), value, np.uint8)


def _gray_noise(seed, h, w):
    """Random gray image stored as BGR, so its grayscale is exactly the input."""
    g = np.random.default_rng(seed).integers(0, 256, (h, w), dtype=np.uint8)
    return np.dstack([g, g, g])


def _textured(h=120, w=160):
    """Gradient + circles + mild noise: something JPEG visibly damages."""
    ramp = np.tile(np.linspace(40, 200, w), (h, 1))
    img = np.dstack([ramp, ramp, ramp]).astype(np.uint8)
    for x in range(20, w, 30):
        cv2.circle(img, (x, h // 2), 12, (30, 90, 220), -1)
    noise = np.random.default_rng(7).integers(-15, 16, img.shape)
    return np.clip(img.astype(int) + noise, 0, 255).astype(np.uint8)


def _jpeg(img, quality):
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality])
    assert ok
    return cv2.imdecode(buf, cv2.IMREAD_COLOR)


def _ssim_by_hand(a, b):
    """SSIM from the definition with plain loops: no cv2, no numpy maths."""
    n = range(11)
    raw = [[math.exp(-((i - 5) ** 2 + (j - 5) ** 2) / (2 * 1.5**2)) for j in n] for i in n]
    total = sum(map(sum, raw))
    h, w = a.shape[:2]
    scores = []
    for top in range(h - 10):
        for left in range(w - 10):
            cells = [
                (raw[i][j] / total, float(a[top + i, left + j, 0]), float(b[top + i, left + j, 0]))
                for i in n
                for j in n
            ]
            mx = sum(k * x for k, x, _ in cells)
            my = sum(k * y for k, _, y in cells)
            vx = sum(k * (x - mx) ** 2 for k, x, _ in cells)
            vy = sum(k * (y - my) ** 2 for k, _, y in cells)
            cov = sum(k * (x - mx) * (y - my) for k, x, y in cells)
            num = (2 * mx * my + C1) * (2 * cov + C2)
            den = (mx**2 + my**2 + C1) * (vx + vy + C2)
            scores.append(num / den)
    return sum(scores) / len(scores)


# --- target_size: the web/src/lib/compress.test.ts cases ---


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        ((4000, 3000), (2048, 1536)),
        ((3000, 4000), (1536, 2048)),
        ((1000, 500, 400), (400, 200)),
        ((800, 600), (800, 600)),
        ((2048, 100), (2048, 100)),
        ((3001, 1999, 1000), (1000, 666)),
        ((10000, 1, 100), (100, 1)),
    ],
)
def test_target_size_matches_the_web(args, expected):
    assert target_size(*args) == expected


def test_target_size_rounds_half_up_like_javascript():
    # 3001 * 0.5 = 1500.5: Math.round gives 1501, Python's round() gives 1500
    assert target_size(4096, 3001) == (2048, 1501)


def test_target_size_returns_ints():
    assert all(type(side) is int for side in target_size(4000, 3000))


# --- psnr ---


def test_psnr_of_a_constant_offset():
    # MSE 100 -> 10 * log10(255^2 / 100)
    assert psnr(_flat(100), _flat(110)) == pytest.approx(28.131, abs=1e-3)


def test_psnr_of_black_against_white_is_zero():
    # MSE 255^2; uint8 arithmetic would wrap here (an offset of 10 happens to survive it)
    assert psnr(_flat(0), _flat(255)) == pytest.approx(0.0, abs=1e-9)


def test_psnr_averages_the_three_channels():
    shifted = _flat(100)
    shifted[:, :, 0] = 110  # MSE 100 / 3
    assert psnr(_flat(100), shifted) == pytest.approx(10 * math.log10(255**2 * 3 / 100), abs=1e-9)


def test_psnr_of_identical_images_is_infinite():
    img = _textured()
    assert psnr(img, img.copy()) == math.inf


# --- ssim ---


def test_ssim_of_identical_images_is_one():
    img = _textured()
    assert ssim(img, img.copy()) == pytest.approx(1.0, abs=1e-9)


def test_ssim_of_black_against_white():
    assert ssim(_flat(0), _flat(255)) == pytest.approx(C1 / (255**2 + C1), abs=1e-9)


@pytest.mark.parametrize(("a", "b"), [(100, 150), (10, 240)])
def test_ssim_of_constant_images(a, b):
    expected = (2 * a * b + C1) / (a**2 + b**2 + C1)
    assert ssim(_flat(a), _flat(b)) == pytest.approx(expected, abs=1e-9)


def test_ssim_works_on_bgr_grayscale():
    # BT.601 luma, rounded to uint8: pure blue = 29, pure green = 150
    expected = (2 * 29 * 150 + C1) / (29**2 + 150**2 + C1)
    assert ssim(_flat((255, 0, 0)), _flat((0, 255, 0))) == pytest.approx(expected, abs=1e-9)


@pytest.mark.parametrize(("h", "w"), [(11, 11), (13, 12)])
def test_ssim_matches_a_hand_written_loop(h, w):
    # 11x11 is one window; 13x12 is the mean of six
    a, b = _gray_noise(1, h, w), _gray_noise(2, h, w)
    assert ssim(a, b) == pytest.approx(_ssim_by_hand(a, b), abs=1e-9)


def test_ssim_is_symmetric():
    a = _textured()
    b = _jpeg(a, 40)
    assert ssim(a, b) == pytest.approx(ssim(b, a), abs=1e-9)


def test_ssim_drops_as_jpeg_quality_drops():
    img = _textured()
    q95, q80, q40 = (ssim(img, _jpeg(img, q)) for q in (95, 80, 40))
    assert 1.0 > q95 > q80 > q40


# --- sizes must match ---


@pytest.mark.parametrize("metric", ["psnr", "ssim"])
@pytest.mark.parametrize("other", [(32, 24), (24, 1)], ids=["rotated", "broadcastable"])
def test_different_sizes_raise_value_error(metric, other):
    fn = {"psnr": psnr, "ssim": ssim}[metric]
    with pytest.raises(ValueError):
        fn(_flat(100), _flat(100, *other))


@pytest.mark.parametrize(("h", "w"), [(10, 32), (32, 10)])
def test_ssim_of_an_image_smaller_than_the_window_raises_value_error(h, w):
    with pytest.raises(ValueError):
        ssim(_flat(100, h, w), _flat(100, h, w))


# --- run_photo (task 2) ---


def _run_photo(*args, **kwargs):
    # imported here so the task 1 tests still run while run_photo is missing
    from scripts.compression_benchmark import run_photo

    return run_photo(*args, **kwargs)


def _encode(ext, img, *params):
    ok, buf = cv2.imencode(ext, img, list(params))
    assert ok
    return buf.tobytes()


def _png(img):
    return _encode(".png", img)


def _jpeg_bytes(img, quality):
    return _encode(".jpg", img, cv2.IMWRITE_JPEG_QUALITY, quality)


def _webp_bytes(img, quality):
    return _encode(".webp", img, cv2.IMWRITE_WEBP_QUALITY, quality)


def _decode(data):
    return cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)


class _StubDetector:
    """Records the bytes it is given and returns the counts it was built with."""

    def __init__(self, counts=(5,) * N):
        self.seen = []
        self._counts = list(counts)

    def __call__(self, data):
        self.seen.append(data)
        return {"count": self._counts[len(self.seen) - 1]}


@functools.cache
def _photo(width, height):
    """(original image, rows, bytes the detector saw) for a PNG of a generated image."""
    original = _textured(height, width)
    stub = _StubDetector()
    rows = _run_photo(_png(original), detect=stub)
    return original, rows, stub.seen


def _resized(original):
    return cv2.resize(original, (2048, 1365), interpolation=cv2.INTER_AREA)


def _by_setting(rows):
    return {row["setting"]: row for row in rows}


def test_run_photo_returns_one_row_per_setting_in_order():
    _, rows, _ = _photo(400, 300)
    assert [row["setting"] for row in rows] == SETTINGS


def test_run_photo_rows_have_the_documented_fields_in_order():
    _, rows, _ = _photo(400, 300)
    assert [list(row) for row in rows] == [FIELDS] * N


def test_run_photo_reports_source_and_target_size():
    _, rows, _ = _photo(3000, 2000)
    for row in rows:
        assert (row["source_width"], row["source_height"]) == (3000, 2000)
        assert (row["target_width"], row["target_height"]) == (2048, 1365)


def test_run_photo_does_not_resize_a_small_photo():
    original, rows, seen = _photo(400, 300)
    assert {(row["target_width"], row["target_height"]) for row in rows} == {(400, 300)}
    assert np.array_equal(_decode(seen[0]), original)


def test_run_photo_encodes_the_area_resized_photo():
    original, _, seen = _photo(3000, 2000)
    assert seen[0].startswith(b"\x89PNG")
    assert np.array_equal(_decode(seen[0]), _resized(original))
    assert [_decode(data).shape for data in seen] == [(1365, 2048, 3)] * N


@pytest.mark.parametrize(
    ("setting", "encode", "quality"),
    [
        ("jpeg-80", _jpeg_bytes, 80),
        ("jpeg-90", _jpeg_bytes, 90),
        ("webp-80", _webp_bytes, 80),
        ("webp-90", _webp_bytes, 90),
    ],
)
def test_run_photo_uses_the_named_codec_and_quality(setting, encode, quality):
    original, _, seen = _photo(400, 300)
    assert seen[SETTINGS.index(setting)] == encode(original, quality)


def test_run_photo_second_pass_webp_is_made_from_the_decoded_jpeg():
    original, _, seen = _photo(400, 300)
    second_pass = seen[SETTINGS.index("jpeg-80>webp-80")]
    assert second_pass == _webp_bytes(_decode(_jpeg_bytes(original, 80)), 80)
    assert second_pass != _webp_bytes(original, 80)


def test_run_photo_second_pass_jpeg_is_made_from_the_decoded_jpeg():
    original, _, seen = _photo(400, 300)
    second_pass = seen[SETTINGS.index("jpeg-80>jpeg-80")]
    assert second_pass == _jpeg_bytes(_decode(_jpeg_bytes(original, 80)), 80)
    assert second_pass.startswith(b"\xff\xd8")  # a JPEG, not WebP


@pytest.mark.parametrize("setting", SETTINGS)
def test_run_photo_encode_loss_compares_with_the_resized_photo(setting):
    original, rows, seen = _photo(3000, 2000)
    small, encoded = _resized(original), _decode(seen[SETTINGS.index(setting)])
    row = _by_setting(rows)[setting]
    assert row["encode_psnr"] == pytest.approx(psnr(encoded, small), abs=1e-9)
    assert row["encode_ssim"] == pytest.approx(ssim(encoded, small), abs=1e-9)


@pytest.mark.parametrize("setting", SETTINGS)
def test_run_photo_total_loss_compares_with_the_original(setting):
    original, rows, seen = _photo(3000, 2000)
    encoded = _decode(seen[SETTINGS.index(setting)])
    back = cv2.resize(encoded, (3000, 2000), interpolation=cv2.INTER_CUBIC)
    row = _by_setting(rows)[setting]
    assert row["total_psnr"] == pytest.approx(psnr(back, original), abs=1e-9)
    assert row["total_ssim"] == pytest.approx(ssim(back, original), abs=1e-9)


def test_run_photo_resize_only_has_no_encode_loss():
    _, rows, _ = _photo(3000, 2000)
    row = _by_setting(rows)["resize-only"]
    assert row["encode_psnr"] == math.inf
    assert row["encode_ssim"] == pytest.approx(1.0, abs=1e-9)
    assert math.isfinite(row["total_psnr"])
    assert row["total_ssim"] < 1.0


def test_run_photo_small_photo_has_equal_encode_and_total_loss():
    _, rows, _ = _photo(400, 300)
    for row in rows:
        assert row["encode_psnr"] == row["total_psnr"]
        assert row["encode_ssim"] == row["total_ssim"]


def test_run_photo_reports_bytes_and_ratios():
    original, rows, seen = _photo(3000, 2000)
    source_bytes, jpeg80_bytes = len(_png(original)), len(seen[1])
    for row, data in zip(rows[1:], seen[1:], strict=True):
        assert row["source_bytes"] == source_bytes
        assert row["encoded_bytes"] == len(data)
        assert row["ratio_to_source"] == pytest.approx(len(data) / source_bytes)
        assert row["ratio_to_jpeg80"] == pytest.approx(len(data) / jpeg80_bytes)


def test_run_photo_resize_only_reports_no_encoded_bytes():
    original, rows, _ = _photo(400, 300)
    row = _by_setting(rows)["resize-only"]
    assert row["source_bytes"] == len(_png(original))
    for field in ("encoded_bytes", "ratio_to_source", "ratio_to_jpeg80", "kept_original"):
        assert row[field] is None


def test_run_photo_does_not_keep_the_original_when_every_encoding_is_smaller():
    _, rows, _ = _photo(400, 300)
    assert [row["kept_original"] for row in rows[1:]] == [False] * (N - 1)


def test_run_photo_keeps_the_original_when_the_encoding_is_bigger():
    source = _jpeg_bytes(_textured(), 10)
    row = _by_setting(_run_photo(source, detect=None))["jpeg-90"]
    assert row["encoded_bytes"] > len(source)
    assert row["kept_original"] is True


def test_run_photo_keeps_the_original_when_the_encoding_is_the_same_size():
    source = _jpeg_bytes(_flat(128), 80)  # a flat JPEG re-encodes to the same bytes
    row = _by_setting(_run_photo(source, detect=None))["jpeg-80"]
    assert row["encoded_bytes"] == len(source)
    assert row["kept_original"] is True


def test_run_photo_counts_every_row_against_the_resized_photo():
    stub = _StubDetector([10, 10, 11, 10, 9, 10, 12])
    rows = _run_photo(_png(_textured()), detect=stub)
    assert [row["mock_count"] for row in rows] == [10, 10, 11, 10, 9, 10, 12]
    assert [row["mock_count_ref"] for row in rows] == [10] * N
    assert [row["count_changed"] for row in rows] == [False, False, True, False, True, False, True]


def test_run_photo_calls_the_detector_once_per_row():
    _, _, seen = _photo(400, 300)
    assert len(seen) == N


def test_run_photo_without_a_detector_leaves_the_counts_empty():
    for row in _run_photo(_png(_textured()), detect=None):
        assert row["mock_count_ref"] is None
        assert row["mock_count"] is None
        assert row["count_changed"] is None


def test_run_photo_uses_the_mock_detector_by_default():
    img = np.full((300, 300, 3), 60, np.uint8)
    for x in range(40, 300, 60):
        for y in range(40, 300, 60):
            cv2.circle(img, (x, y), 25, (200, 200, 200), -1)
    expected = detect(_png(img))["count"]
    assert expected > 0
    assert _run_photo(_png(img))[0]["mock_count_ref"] == expected


@pytest.mark.parametrize("data", [b"not an image", b""], ids=["garbage", "empty"])
def test_run_photo_of_undecodable_bytes_raises_value_error(data):
    with pytest.raises(ValueError):
        _run_photo(data, detect=None)


# --- command line, CSV and Markdown (task 3) ---

NOTE = 'real photos, "Pixel 8"'


def _main(*args):
    # imported here so the task 1 and 2 tests still run while main is missing
    from scripts.compression_benchmark import main

    return main([str(arg) for arg in args])


def _fill(folder, files):
    folder.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        (folder / name).write_bytes(data)
    return folder


def _photo_bytes(shade=0):
    """A small generated photo; a different shade gives different bytes."""
    img = _textured(60, 80)
    img[:20, :20] = shade
    return _png(img)


def _run(folder, out, *extra, note=NOTE):
    return _main("--dir", folder, "--note", note, "--out", out, *extra)


def _csv_rows(out):
    with open(out / "compression.csv", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _md(out):
    return (out / "compression.md").read_text(encoding="utf-8")


def _md_table(out):
    """The table per setting: {setting: {column: cell}}."""
    lines = [line for line in _md(out).splitlines() if line.startswith("|")]
    start = next(i for i, line in enumerate(lines) if line.startswith("| Setting |"))
    cells = [[cell.strip() for cell in line.strip("|").split("|")] for line in lines[start:]]
    return {row[0]: dict(zip(cells[0], row, strict=True)) for row in cells[2:]}


def _line(out, start):
    return next(line for line in _md(out).splitlines() if line.startswith(start))


def _fake_photo(**per_setting):
    """Seven run_photo rows that pass everything, with fields overridden per setting.

    Keyword names are setting names with - and > replaced by _ (jpeg_80, webp_80, jpeg_80_webp_80, jpeg_80_jpeg_80).
    """
    rows = []
    for setting in SETTINGS:
        lossless = setting == "resize-only"
        row = {
            "setting": setting,
            "source_width": 3000,
            "source_height": 2000,
            "target_width": 2048,
            "target_height": 1365,
            "encode_psnr": math.inf if lossless else 40.0,
            "encode_ssim": 1.0 if lossless else 0.98,
            "total_psnr": 38.0,
            "total_ssim": 0.97,
            "source_bytes": 4000,
            "encoded_bytes": None if lossless else 1000,
            "ratio_to_source": None if lossless else 0.25,
            "ratio_to_jpeg80": None if lossless else 1.0,
            "kept_original": None if lossless else False,
            "mock_count_ref": 10,
            "mock_count": 10,
            "count_changed": False,
        }
        row.update(per_setting.get(setting.replace("-", "_").replace(">", "_"), {}))
        rows.append(row)
    return rows


@pytest.fixture
def run_fake(tmp_path, monkeypatch):
    """Run the command on photos whose run_photo rows are given; returns the output folder."""

    def run(*photos, copies=1):
        by_data = {bytes([i]): rows for i, rows in enumerate(photos)}
        monkeypatch.setattr(
            "scripts.compression_benchmark.run_photo", lambda data, detect=None: by_data[data]
        )
        for copy in range(copies):
            folder = _fill(tmp_path / "in", {f"{i}_{copy}.jpg": data for i, data in enumerate(by_data)})
        assert _run(folder, tmp_path / "out") == 0
        return tmp_path / "out"

    return run


# files


def test_cli_writes_the_csv_and_the_markdown(tmp_path):
    folder = _fill(tmp_path / "in", {"a.png": _photo_bytes()})
    out = tmp_path / "new" / "benchmarks"  # created when missing
    assert _run(folder, out) == 0
    assert sorted(p.name for p in out.iterdir()) == ["compression.csv", "compression.md"]


def test_cli_csv_has_one_row_per_setting_per_photo_in_the_documented_columns(tmp_path):
    folder = _fill(tmp_path / "in", {"a.png": _photo_bytes(), "b.png": _photo_bytes(99)})
    assert _run(folder, tmp_path / "out") == 0
    rows = _csv_rows(tmp_path / "out")
    assert [list(row) for row in rows] == [CSV_COLUMNS] * (2 * N)
    assert [row["setting"] for row in rows] == SETTINGS * 2
    assert b"\r\r" not in (tmp_path / "out" / "compression.csv").read_bytes()


def test_cli_csv_holds_the_run_photo_values(tmp_path):
    data = _photo_bytes()
    assert _run(_fill(tmp_path / "in", {"a.png": data}), tmp_path / "out") == 0
    for got, expected in zip(_csv_rows(tmp_path / "out"), _run_photo(data), strict=True):
        assert {field: got[field] for field in FIELDS} == {
            field: "" if value is None else str(value) for field, value in expected.items()
        }


def test_cli_labels_photos_by_number_and_hash_in_hash_order(tmp_path):
    photos = [_photo_bytes(shade) for shade in (0, 60, 120)]
    folder = _fill(tmp_path / "in", {f"{i}.png": data for i, data in enumerate(photos)})
    assert _run(folder, tmp_path / "out") == 0
    labels = [(row["photo"], row["sha256_8"]) for row in _csv_rows(tmp_path / "out")[::N]]
    hashes = sorted(hashlib.sha256(data).hexdigest()[:8] for data in photos)
    assert labels == list(zip(["photo_01", "photo_02", "photo_03"], hashes, strict=True))


def test_cli_csv_is_identical_on_a_second_run(tmp_path):
    folder = _fill(tmp_path / "in", {"a.png": _photo_bytes(), "b.png": _photo_bytes(99)})
    assert _run(folder, tmp_path / "out1") == 0
    assert _run(folder, tmp_path / "out2") == 0
    first = (tmp_path / "out1" / "compression.csv").read_bytes()
    assert first == (tmp_path / "out2" / "compression.csv").read_bytes()


def test_cli_csv_does_not_depend_on_file_names(tmp_path):
    a, b = _photo_bytes(), _photo_bytes(99)
    assert _run(_fill(tmp_path / "in1", {"a.png": a, "b.png": b}), tmp_path / "out1") == 0
    assert _run(_fill(tmp_path / "in2", {"a.png": b, "b.png": a}), tmp_path / "out2") == 0
    first = (tmp_path / "out1" / "compression.csv").read_bytes()
    assert first == (tmp_path / "out2" / "compression.csv").read_bytes()


def test_cli_output_holds_no_file_name_or_path(tmp_path):
    folder = _fill(
        tmp_path / "secretfolder",
        {"secretphoto.png": _photo_bytes(), "secretbroken.jpg": b"not an image"},
    )
    out = tmp_path / "secretout"
    assert _run(folder, out) == 0
    for text in ((out / "compression.csv").read_text(encoding="utf-8"), _md(out)):
        assert "secret" not in text
        assert str(tmp_path) not in text
        assert tmp_path.as_posix() not in text


def test_cli_ignores_subfolders(tmp_path, capsys):
    folder = _fill(tmp_path / "in", {"a.png": _photo_bytes()})
    _fill(folder / "nested", {"b.png": _photo_bytes(99)})
    assert _run(folder, tmp_path / "out") == 0
    assert len(_csv_rows(tmp_path / "out")) == N
    assert "nested" not in "".join(capsys.readouterr())


# note, warning, versions, limits


@pytest.mark.parametrize("missing", ["--dir", "--note", "--out"])
def test_cli_requires_dir_note_and_out(tmp_path, missing):
    args = {"--dir": _fill(tmp_path / "in", {"a.png": _photo_bytes()}), "--note": NOTE, "--out": tmp_path / "out"}
    del args[missing]
    with pytest.raises(SystemExit) as exit_info:
        _main(*[part for pair in args.items() for part in pair])
    assert exit_info.value.code == 2


@pytest.mark.parametrize("note", [NOTE, "ภาพจริง"], ids=["quotes_and_comma", "thai"])
def test_cli_puts_the_note_in_both_files(tmp_path, note):
    folder = _fill(tmp_path / "in", {"a.png": _photo_bytes()})
    assert _run(folder, tmp_path / "out", note=note) == 0
    assert {row["note"] for row in _csv_rows(tmp_path / "out")} == {note}
    md = _md(tmp_path / "out")
    assert md.index(note) < md.index("| Setting |")


def test_cli_both_files_warn_that_the_detector_is_a_mock(run_fake):
    out = run_fake(_fake_photo())
    assert {row["count_note"] for row in _csv_rows(out)} == {MOCK_WARNING}
    assert MOCK_WARNING in _md(out)


def test_cli_note_names_yolo_when_the_detector_is_yolo(run_fake, monkeypatch):
    monkeypatch.setattr(settings, "detector", "yolo")
    monkeypatch.setattr(settings, "detector_conf", 0.25)
    monkeypatch.setattr(settings, "detector_imgsz", 1280)
    out = run_fake(_fake_photo())
    (note,) = {row["count_note"] for row in _csv_rows(out)}
    assert note.startswith("yolo detector")
    assert "conf 0.25" in note and "imgsz 1280" in note
    assert "mock" not in note
    md = _md(out)
    assert note in md
    assert MOCK_WARNING not in md and "mock detector" not in md


def test_cli_markdown_states_date_and_versions(run_fake):
    out = run_fake(_fake_photo())
    md = _md(out)
    assert datetime.date.today().isoformat() in md
    assert f"OpenCV {cv2.__version__}" in md
    assert f"numpy {np.__version__}" in md


def test_cli_markdown_states_the_limits(run_fake):
    limits = _md(run_fake(_fake_photo())).split("## Limits")[1]
    assert "Chrome" in limits
    assert "INTER_AREA" in limits
    assert "WebP" in limits


def test_cli_markdown_marks_the_thresholds_as_assumptions(run_fake):
    line = _line(run_fake(_fake_photo()), "Thresholds")
    assert "assumption" in line
    for value in ("SSIM >= 0.95", "PSNR >= 35 dB", "20%"):
        assert value in line


# plain words, and what the photos can prove

NOT_EVIDENCE = "NOT P5 evidence: needs at least 5 photos, 3 over 2048 px"


def _sized(width, height):
    size = {"source_width": width, "source_height": height}
    return [{**row, **size} for row in _fake_photo()]


def _mix(total, big):
    """`total` photos, `big` of them over 2048 px."""
    return [_sized(3000, 2000)] * big + [_sized(1200, 900)] * (total - big)


def _md_text(out):
    return " ".join(_md(out).split())


def test_cli_markdown_defines_encode_loss_and_total_loss(run_fake):
    lines = _md(run_fake(_fake_photo())).splitlines()
    assert any(line.startswith("Encode loss: the encoded photo against the resized photo") for line in lines)
    assert any(
        line.startswith("Total loss: the encoded photo scaled back up against the original") for line in lines
    )


def test_cli_markdown_says_the_resize_drops_detail(run_fake):
    assert "resize drops detail above 2048 px" in _md_text(run_fake(_fake_photo()))


def test_cli_markdown_says_where_the_thresholds_came_from(run_fake):
    text = _md_text(run_fake(_fake_photo()))
    assert "proposed after seeing the numbers on the synthetic drawings" in text
    assert "real run must not move them" in text


def test_cli_markdown_counts_the_photos_with_a_long_side_over_2048(run_fake):
    # landscape and portrait count; exactly 2048 does not
    out = run_fake(_sized(3000, 2000), _sized(1500, 2049), _sized(2048, 2048), _sized(800, 600))
    assert "Photos with long side > 2048 px: 2 of 4" in _md(out).splitlines()


def test_cli_markdown_does_not_count_a_skipped_file_as_a_photo(tmp_path):
    folder = _fill(tmp_path / "in", {"a.png": _photo_bytes(), "broken.jpg": b"not an image"})
    assert _run(folder, tmp_path / "out", "--no-count") == 0
    assert "Photos with long side > 2048 px: 0 of 1" in _md(tmp_path / "out").splitlines()


@pytest.mark.parametrize(("total", "big"), [(5, 2), (4, 4), (1, 0)], ids=["2_big", "4_photos", "1_small"])
def test_cli_markdown_warns_when_the_photos_cannot_prove_p5(run_fake, total, big):
    lines = _md(run_fake(*_mix(total, big))).splitlines()
    assert lines.count(NOT_EVIDENCE) == 1
    recommendation = next(i for i, line in enumerate(lines) if line.startswith("Recommendation:"))
    assert lines.index(NOT_EVIDENCE) < recommendation


def test_cli_markdown_has_no_warning_when_both_floors_are_met(run_fake):
    md = _md(run_fake(*_mix(5, 3)))
    assert "Photos with long side > 2048 px: 3 of 5" in md.splitlines()
    assert "NOT P5 evidence" not in md


@pytest.mark.parametrize(("total", "big"), [(4, 4), (5, 2)], ids=["4_photos", "2_big"])
def test_cli_markdown_copies_of_a_photo_do_not_help_reach_the_floors(run_fake, total, big):
    out = run_fake(*_mix(total, big), copies=2)
    lines = _md(out).splitlines()
    assert f"Photos with long side > 2048 px: {big} of {total}" in lines
    assert NOT_EVIDENCE in lines


def test_cli_copies_of_a_photo_keep_their_rows_and_numbers(run_fake):
    out = run_fake(*_mix(5, 3), copies=2)
    assert "Photos with long side > 2048 px: 3 of 5" in _md(out).splitlines()
    assert "Photos: 10, skipped files: 0" in _md(out).splitlines()
    assert [row["photo"] for row in _csv_rows(out)[::N]] == [f"photo_{i:02d}" for i in range(1, 11)]


def test_readme_benchmark_example_does_not_claim_real_photos():
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
    section = readme.split("## Compression benchmark")[1].split("\n## ")[0]
    assert "--note" in section
    assert "real photos" not in section


# table per setting


def test_cli_markdown_has_one_table_row_per_setting(run_fake):
    table = _md_table(run_fake(_fake_photo()))
    assert list(table) == SETTINGS
    assert list(table["jpeg-80"]) == MD_COLUMNS


def test_cli_markdown_reports_mean_and_worst_scores(run_fake):
    low = {"encode_ssim": 0.96, "encode_psnr": 36.0, "total_ssim": 0.90, "total_psnr": 30.0}
    high = {"encode_ssim": 0.98, "encode_psnr": 40.0, "total_ssim": 0.92, "total_psnr": 33.0}
    row = _md_table(run_fake(_fake_photo(webp_80=high), _fake_photo(webp_80=low)))["webp-80"]
    assert [row[column] for column in MD_COLUMNS[1:9]] == [
        "0.9700", "0.9600", "38.00", "36.00", "0.9100", "0.9000", "31.50", "30.00",
    ]  # fmt: skip


def test_cli_markdown_reports_mean_bytes_and_ratios_of_the_means(run_fake):
    # mean of the per-photo ratios would be 0.375 and 0.75, the means give 0.300 and 0.600
    small = _fake_photo(
        jpeg_80={"source_bytes": 2000, "encoded_bytes": 1000},
        webp_80={"source_bytes": 2000, "encoded_bytes": 1000},
    )
    large = _fake_photo(
        jpeg_80={"source_bytes": 8000, "encoded_bytes": 4000},
        webp_80={"source_bytes": 8000, "encoded_bytes": 2000},
    )
    row = _md_table(run_fake(small, large))["webp-80"]
    assert (row["Mean bytes"], row["vs source"], row["vs jpeg-80"]) == ("1500", "0.300", "0.600")


def test_cli_markdown_counts_the_photos_whose_count_changed(run_fake):
    changed = {"mock_count": 9, "count_changed": True}
    table = _md_table(run_fake(_fake_photo(webp_80=changed), _fake_photo(), _fake_photo()))
    assert table["webp-80"]["Count changed"] == "1/3"
    assert table["jpeg-80"]["Count changed"] == "0/3"


def test_cli_markdown_shows_resize_only_as_a_reference(run_fake):
    row = _md_table(run_fake(_fake_photo()))["resize-only"]
    assert (row["Encode SSIM worst"], row["Encode PSNR worst"]) == ("1.0000", "inf")
    for column in ("Mean bytes", "vs source", "vs jpeg-80", "Quality"):
        assert row[column] == "-"


# pass/fail per setting


@pytest.mark.parametrize(
    ("worst", "quality"),
    [
        ({"encode_ssim": 0.95, "encode_psnr": 35.0}, "PASS"),
        ({"encode_ssim": 0.94999, "encode_psnr": 40.0}, "FAIL"),
        ({"encode_ssim": 0.98, "encode_psnr": 34.999}, "FAIL"),
        ({"total_ssim": 0.5, "total_psnr": 10.0}, "PASS"),
    ],
    ids=["at_the_thresholds", "ssim_just_below", "psnr_just_below", "total_loss_not_gated"],
)
def test_cli_quality_is_judged_on_the_worst_encode_loss(run_fake, worst, quality):
    # the two other photos are good, so every mean is above the thresholds
    good = {"encode_ssim": 0.99, "encode_psnr": 45.0}
    photos = [_fake_photo(jpeg_80=values) for values in (good, worst, good)]
    assert _md_table(run_fake(*photos))["jpeg-80"]["Quality"] == quality


def test_cli_quality_is_judged_per_setting(run_fake):
    table = _md_table(run_fake(_fake_photo(webp_90={"encode_ssim": 0.5})))
    assert [table[setting]["Quality"] for setting in SETTINGS] == ["-", "PASS", "PASS", "PASS", "FAIL", "PASS", "PASS"]


# recommendation


def _recommendation(out):
    return _line(out, "Recommendation:")


def test_cli_recommends_jpeg_when_no_webp_saves_enough(run_fake):
    out = run_fake(_fake_photo(webp_80={"encoded_bytes": 801}))
    assert _recommendation(out) == "Recommendation: keep jpeg-80"


def test_cli_recommends_webp_at_exactly_twenty_percent_fewer_bytes(run_fake):
    out = run_fake(_fake_photo(webp_80={"encoded_bytes": 800}))
    assert _recommendation(out) == "Recommendation: plan a switch to webp-80"


def test_cli_averages_the_bytes_over_the_photos(run_fake):
    # 1000 -> 1000 and 4000 -> 2000: 40% fewer in total, though one photo saves nothing
    out = run_fake(
        _fake_photo(),
        _fake_photo(
            jpeg_80={"encoded_bytes": 4000},
            webp_80={"encoded_bytes": 2000},
            webp_90={"encoded_bytes": 4000},
            jpeg_80_webp_80={"encoded_bytes": 4000},
            jpeg_80_jpeg_80={"encoded_bytes": 4000},
        ),
    )
    assert _recommendation(out) == "Recommendation: plan a switch to webp-80"


def test_cli_does_not_recommend_a_small_webp_that_fails_on_one_photo(run_fake):
    tiny = {"encoded_bytes": 100}
    out = run_fake(_fake_photo(webp_80=tiny), _fake_photo(webp_80={**tiny, "encode_ssim": 0.9}))
    assert _recommendation(out) == "Recommendation: keep jpeg-80"


def test_cli_lists_every_webp_setting_that_qualifies(run_fake):
    tiny = {"encoded_bytes": 100}
    out = run_fake(_fake_photo(webp_80=tiny, webp_90=tiny, jpeg_80_webp_80=tiny))
    assert _recommendation(out) == "Recommendation: plan a switch to webp-80, webp-90, jpeg-80>webp-80"


def test_cli_never_recommends_another_jpeg(run_fake):
    out = run_fake(_fake_photo(jpeg_90={"encoded_bytes": 100}))
    assert _recommendation(out) == "Recommendation: keep jpeg-80"


def test_cli_never_recommends_the_server_jpeg_re_encode(run_fake):
    out = run_fake(_fake_photo(jpeg_80_jpeg_80={"encoded_bytes": 100}))
    assert _recommendation(out) == "Recommendation: keep jpeg-80"


def test_cli_does_not_list_the_server_jpeg_re_encode_with_the_webp_settings(run_fake):
    tiny = {"encoded_bytes": 100}
    out = run_fake(_fake_photo(webp_80=tiny, webp_90=tiny, jpeg_80_webp_80=tiny, jpeg_80_jpeg_80=tiny))
    assert _recommendation(out) == "Recommendation: plan a switch to webp-80, webp-90, jpeg-80>webp-80"


def test_cli_server_jpeg_re_encode_does_not_rescue_a_failing_jpeg(run_fake):
    out = run_fake(_fake_photo(jpeg_80={"encode_psnr": 30.0}, jpeg_80_jpeg_80={"encoded_bytes": 100}))
    assert _recommendation(out) == "Recommendation: none, jpeg-80 fails and no WebP setting qualifies"


def test_cli_does_not_recommend_a_jpeg_that_fails(run_fake):
    out = run_fake(_fake_photo(jpeg_80={"encode_psnr": 30.0}))
    assert _recommendation(out) == "Recommendation: none, jpeg-80 fails and no WebP setting qualifies"


# --no-count


def test_cli_counts_with_the_mock_detector_by_default(tmp_path):
    folder = _fill(tmp_path / "in", {"a.png": _photo_bytes()})
    assert _run(folder, tmp_path / "out") == 0
    assert all(row["mock_count"].isdigit() for row in _csv_rows(tmp_path / "out"))


def test_cli_no_count_leaves_the_counts_empty(tmp_path):
    folder = _fill(tmp_path / "in", {"a.png": _photo_bytes()})
    assert _run(folder, tmp_path / "out", "--no-count") == 0
    for row in _csv_rows(tmp_path / "out"):
        assert [row[field] for field in ("mock_count_ref", "mock_count", "count_changed")] == [""] * 3
    table = _md_table(tmp_path / "out")
    assert {row["Count changed"] for row in table.values()} == {"-"}


# skipped files and errors


@pytest.mark.parametrize(
    "bad",
    [b"not an image", b"", _png(_flat(100, 10, 32))],
    ids=["garbage", "empty", "under_11_px"],
)
def test_cli_skips_and_lists_an_unusable_file(tmp_path, capsys, bad):
    folder = _fill(tmp_path / "in", {"a.png": _photo_bytes(), "broken.jpg": bad})
    assert _run(folder, tmp_path / "out") == 0
    rows = _csv_rows(tmp_path / "out")
    assert [row["photo"] for row in rows] == ["photo_01"] * N
    terminal = "".join(capsys.readouterr())
    assert "broken.jpg" in terminal
    assert "a.png" not in terminal
    assert _line(tmp_path / "out", "Photos:") == "Photos: 1, skipped files: 1"


def test_cli_skips_a_photo_that_makes_opencv_fail(tmp_path, monkeypatch, capsys):
    def run_photo(data, detect=None):
        if data == b"bad":
            raise cv2.error("boom")
        return _fake_photo()

    monkeypatch.setattr("scripts.compression_benchmark.run_photo", run_photo)
    folder = _fill(tmp_path / "in", {"good.jpg": b"good", "broken.jpg": b"bad"})
    assert _run(folder, tmp_path / "out") == 0
    assert len(_csv_rows(tmp_path / "out")) == N
    assert "broken.jpg" in "".join(capsys.readouterr())


def test_cli_missing_folder_is_exit_1_with_a_message(tmp_path, capsys):
    assert _run(tmp_path / "nowhere", tmp_path / "out") == 1
    err = capsys.readouterr().err
    assert "folder not found" in err
    assert "nowhere" in err
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("files", [{}, {"broken.jpg": b"not an image"}], ids=["empty", "all_broken"])
def test_cli_no_usable_photos_is_exit_1_with_a_message(tmp_path, capsys, files):
    assert _run(_fill(tmp_path / "in", files), tmp_path / "out") == 1
    captured = capsys.readouterr()
    assert "no usable photos" in captured.err
    assert all(name in captured.out + captured.err for name in files)
    assert not (tmp_path / "out").exists()


# the real command


def _command(folder, out):
    return subprocess.run(
        [sys.executable, "-m", "scripts.compression_benchmark"]
        + ["--dir", str(folder), "--note", NOTE, "--out", str(out), "--no-count"],
        cwd=Path(__file__).resolve().parents[1],
        # a piped Windows terminal is often cp1252: a Thai file name must not crash the listing
        env={**os.environ, "PYTHONIOENCODING": "cp1252:strict"},
        capture_output=True,
        check=False,
        timeout=60,
    )


def test_command_writes_both_files(tmp_path):
    folder = _fill(tmp_path / "in", {"a.png": _photo_bytes(), "ท่อ.jpg": b"not an image"})
    result = _command(folder, tmp_path / "out")
    assert result.returncode == 0, result.stderr.decode("cp1252", "replace")
    assert len(_csv_rows(tmp_path / "out")) == N
    assert list(_md_table(tmp_path / "out")) == SETTINGS


def test_command_exits_1_on_a_missing_folder(tmp_path):
    result = _command(tmp_path / "nowhere", tmp_path / "out")
    assert result.returncode == 1
    assert b"folder not found" in result.stderr
    assert b"Traceback" not in result.stderr
