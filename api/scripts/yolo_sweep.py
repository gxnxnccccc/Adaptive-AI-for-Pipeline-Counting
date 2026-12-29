"""YOLO confidence sweep on real photos (results: docs/benchmarks/yolo-conf.md).

Run from api/: python -m scripts.yolo_sweep --dir FOLDER --note TEXT --out FOLDER [--hand CSV] [--images FOLDER]

Every count goes through the API adapter (app.detector._detect_yolo): same decode, imgsz, max_det, box
clamp and order as the API. Only conf and agnostic_nms are overridden per call. Photos are named
photo_01.. in name order in every output; real file names and paths are never written or printed.
"""

import argparse
import csv
import datetime
import hashlib
import re
import sys
import time
from collections import Counter
from collections.abc import Callable, Sequence
from pathlib import Path
from statistics import median

import cv2
import numpy as np

from app import detector
from app.config import settings

CONFS = (0.25, 0.50, 0.75, 0.95)
AGNOSTIC_OFF_CONFS = (0.25, 0.95)
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
CAP_SHARE = 0.9  # count at 0.25 >= 90% of max_det -> the cap may have cut boxes
MAX_VIEW = 2000  # long side of the annotated images
WARM_RUNS = 3

HOW_TO_READ = """\
- Counts = pipes the API adapter returns at that confidence cut-off, agnostic NMS on (the API setting).
  Close numbers at 0.25 and 0.50 mean the cut-off barely matters for that photo.
- Agn. off = NMS per class. More boxes than at the same conf with it on = some pipes got two classes
  and would be counted twice without agnostic NMS.
- Max conf = most confident box at 0.25. Below 0.95 means a 0.95 cut-off counts 0 on that photo.
- Hand = Tang's count. The % columns = (model - hand) / hand: + = extra boxes (false positives, doubles),
  - = missed pipes. The annotated images (boxes at 0.25, numbered in the adapter's order) show which.
  Without hand counts nothing here is validated.
- A matching count (Err +0.0) does not prove every box is right: extra boxes and missed pipes can cancel out.
  Only the annotated images show that.
- Training overlap not checked: these photos may or may not be in the model's training data.
- CAP? = count at 0.25 is >= 90% of max_det: boxes past the cap are dropped silently (undercount risk).
- Warm s = median of 3 full adapter calls (decode + predict + boxes) on this PC's CPU, not the API round trip.
"""


def neutral_name(index: int) -> str:
    """1-based photo number -> photo_01, photo_02, ..."""
    return f"photo_{index:02d}"


def list_photos(folder: Path) -> list[Path]:
    """Image files directly in folder (no subfolders), sorted by name (case ignored)."""
    files = [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES]
    return sorted(files, key=lambda p: p.name.casefold())


def parse_hand(text: str, photos: Sequence[str]) -> dict[str, int]:
    """CSV `photo,count` (header optional) -> {photo_NN: count}. Every bad row -> one ValueError listing all.
    A name that is not photo_NN is never echoed (it could be a real file name)."""
    hands: dict[str, int] = {}
    problems = []
    known = set(photos)
    rows = csv.reader(text.lstrip("﻿").splitlines())
    for number, row in enumerate(rows, 1):
        cells = [c.strip() for c in row]
        if not any(cells):
            continue
        if number == 1 and cells[0].lower() == "photo":
            continue
        if len(cells) != 2:
            problems.append(f"row {number}: expected 2 columns photo,count")
            continue
        photo, count = cells
        if photo not in known:
            shown = photo if re.fullmatch(r"photo_\d+", photo) else "(name not shown)"
            problems.append(f"row {number}: unknown photo {shown}, use {photos[0]}..{photos[-1]}")
            continue
        if not count.isdigit():
            problems.append(f"row {number}: count must be a whole number >= 0")
            continue
        if photo in hands:
            problems.append(f"row {number}: {photo} given twice")
            continue
        hands[photo] = int(count)
    if problems:
        raise ValueError("hand counts: " + "; ".join(problems))
    return hands


def error_pct(count: int | None, hand: int | None) -> float | None:
    """(count - hand) / hand in %, None when either is missing or hand is 0 with count > 0."""
    if count is None or hand is None:
        return None
    if hand == 0:
        return 0.0 if count == 0 else None
    return (count - hand) / hand * 100


def cap_flag(count: int | None, max_det: int) -> bool:
    return count is not None and count >= CAP_SHARE * max_det


def class_counts(pipes: list[dict]) -> dict[str, int]:
    return dict(Counter(p["label"] for p in pipes))


class _Overrides:
    """Model wrapper: predict() with some keyword arguments forced (conf, agnostic_nms)."""

    def __init__(self, model, **forced):
        self._model, self._forced = model, forced

    def predict(self, img, **kw):
        return self._model.predict(img, **{**kw, **self._forced})


def adapter_detect(model) -> Callable[[bytes, float, bool], dict]:
    """(data, conf, agnostic) -> the adapter's detect dict, run on `model` with conf/agnostic_nms forced.
    imgsz and max_det come from settings like in the API. detector._get_model is restored after each call."""

    def run(data: bytes, conf: float, agnostic: bool = True) -> dict:
        wrapped = _Overrides(model, conf=conf, agnostic_nms=agnostic)
        saved = detector._get_model
        detector._get_model = lambda: wrapped
        try:
            return detector._detect_yolo(data)
        finally:
            detector._get_model = saved

    return run


def sweep_photo(data: bytes, detect_fn: Callable, clock: Callable[[], float] = time.perf_counter) -> dict:
    """All numbers for one photo. ValueError when it cannot be decoded."""
    height, width = detector._decode(data).shape[:2]
    times = []
    for _ in range(WARM_RUNS):
        start = clock()
        base = detect_fn(data, CONFS[0], True)
        times.append(clock() - start)
    counts = {CONFS[0]: base["count"]}
    counts.update({conf: detect_fn(data, conf, True)["count"] for conf in CONFS[1:]})
    pipes = base["pipes"]
    return {
        "width": width,
        "height": height,
        "counts": counts,
        "counts_agnostic_off": {conf: detect_fn(data, conf, False)["count"] for conf in AGNOSTIC_OFF_CONFS},
        "classes": class_counts(pipes),
        "max_conf": max((p["confidence"] for p in pipes), default=None),
        "warm_s": median(times),
        "pipes": pipes,
        "error": None,
    }


def annotate(img: np.ndarray, pipes: list[dict], title: str) -> np.ndarray:
    """Copy of img (long side <= MAX_VIEW) with the boxes drawn and numbered 1.. in list order + a legend."""
    h, w = img.shape[:2]
    scale = min(1.0, MAX_VIEW / max(h, w))
    out = cv2.resize(img, (round(w * scale), round(h * scale)), interpolation=cv2.INTER_AREA) if scale < 1 else img.copy()
    font = cv2.FONT_HERSHEY_SIMPLEX
    for number, pipe in enumerate(pipes, 1):
        x, y, bw, bh = (v * scale for v in pipe["box"])
        cv2.rectangle(out, (round(x), round(y)), (round(x + bw), round(y + bh)), (0, 255, 0), 1)
        label = str(number)
        size = min(max(min(bw / (20 * len(label)), bh / 24), 0.25), 1.2)
        (tw, th), _ = cv2.getTextSize(label, font, size, 1)
        org = (round(x + (bw - tw) / 2), round(y + (bh + th) / 2))
        cv2.putText(out, label, org, font, size, (0, 0, 0), 3, cv2.LINE_AA)
        cv2.putText(out, label, org, font, size, (0, 255, 255), 1, cv2.LINE_AA)
    legend = f"{title}  conf >= 0.25  count {len(pipes)}"
    size = max(out.shape[1] / 1400, 0.4)
    thick = max(1, round(size * 2))
    (tw, th), base = cv2.getTextSize(legend, font, size, thick)
    pad = round(th / 2)
    cv2.rectangle(out, (0, 0), (tw + 2 * pad, th + base + 2 * pad), (255, 255, 255), -1)
    cv2.putText(out, legend, (pad, pad + th), font, size, (0, 0, 0), thick, cv2.LINE_AA)
    return out


def _f(value, fmt: str) -> str:
    return "-" if value is None else format(value, fmt)


def render_md(records: list[dict], hands: dict[str, int], meta: dict) -> str:
    max_det = meta["max_det"]
    with_hand = bool(hands)
    head = ["Photo", "Size", *(f"@{c:.2f}" for c in CONFS), *(f"Agn. off @{c:.2f}" for c in AGNOSTIC_OFF_CONFS)]
    head += ["Max conf", "Classes @0.25", "Warm s", "Hand"]
    if with_hand:
        head += [f"Err % @{c:.2f}" for c in CONFS]
    head.append("Flag")

    rows, capped = [], []
    for rec in records:
        photo = rec["photo"]
        if rec.get("error"):
            rows.append([photo, *["-"] * (len(head) - 2), f"error: {rec['error']}"])
            continue
        hand = hands.get(photo)
        flag = ""
        if cap_flag(rec["counts"][CONFS[0]], max_det):
            flag = "CAP?"
            capped.append(photo)
        row = [photo, f"{rec['width']}x{rec['height']}", *(str(rec["counts"][c]) for c in CONFS)]
        row += [str(rec["counts_agnostic_off"][c]) for c in AGNOSTIC_OFF_CONFS]
        classes = "; ".join(f"{k} {v}" for k, v in sorted(rec["classes"].items())) or "-"
        row += [_f(rec["max_conf"], ".2f"), classes, _f(rec["warm_s"], ".2f"), _f(hand, "d")]
        if with_hand:
            row += [_f(error_pct(rec["counts"][c], hand), "+.1f") for c in CONFS]
        rows.append([*row, flag])

    if with_hand:
        done = [r for r in records if not r.get("error") and r["photo"] in hands]
        hand_total = sum(hands[r["photo"]] for r in done)
        totals = [sum(r["counts"][c] for r in done) for c in CONFS]
        blank = ["-"] * (len(head) - 2 - len(CONFS) - 1 - len(CONFS) - 1)
        rows.append(
            [f"Total ({len(done)} photos with hand count)", "-", *map(str, totals), *blank, str(hand_total)]
            + [_f(error_pct(t, hand_total), "+.1f") for t in totals]
            + [""]
        )
        mae = []
        for c in CONFS:
            errors = [error_pct(r["counts"][c], hands[r["photo"]]) for r in done]
            errors = [abs(e) for e in errors if e is not None]
            mae.append(_f(sum(errors) / len(errors) if errors else None, ".1f"))
        rows.append([f"Mean abs error % ({len(done)} photos with hand count)", *["-"] * (len(head) - 2 - len(CONFS)), *mae, ""])

    table = [head, ["---"] * len(head), *rows]
    ok = sum(not r.get("error") for r in records)
    paragraphs = [
        "# YOLO confidence sweep",
        f"Note: {meta['note']}",
        (
            f"Date: {meta['date']}, model sha256 {meta['sha16']}..., ultralytics {meta.get('ultralytics', '-')}, "
            f"imgsz {meta['imgsz']}, max_det {max_det}, CPU"
        ),
        (
            f"Photos: {len(records)} ({ok} measured), hand counts: {len(hands)}. "
            f"Model load {_f(meta.get('load_s'), '.2f')} s, first detect {_f(meta.get('first_s'), '.2f')} s "
            "(includes predictor setup), then warm s per photo in the table."
        ),
        "\n".join(f"| {' | '.join(cells)} |" for cells in table),
        (
            f"Possible cap undercount (count at 0.25 >= {CAP_SHARE:.0%} of max_det {max_det}): "
            f"{', '.join(capped) if capped else 'none'}"
        ),
        "## How to read",
        HOW_TO_READ,
    ]
    return "\n\n".join(paragraphs)


def _csv_rows(records: list[dict], hands: dict[str, int], class_names: list[str], note: str) -> list[dict]:
    rows = []
    for rec in records:
        hand = hands.get(rec["photo"])
        row = {"note": note, "photo": rec["photo"], "error": rec.get("error") or ""}
        ok = not rec.get("error")
        row["width"] = rec["width"] if ok else ""
        row["height"] = rec["height"] if ok else ""
        for c in CONFS:
            row[f"count_conf{round(c * 100):03d}"] = rec["counts"][c] if ok else ""
        for c in AGNOSTIC_OFF_CONFS:
            row[f"count_conf{round(c * 100):03d}_agnostic_off"] = rec["counts_agnostic_off"][c] if ok else ""
        for name in class_names:
            row[f"class_{name.replace(' ', '_')}"] = rec["classes"].get(name, 0) if ok else ""
        row["max_conf"] = "" if not ok or rec["max_conf"] is None else rec["max_conf"]
        row["warm_s"] = round(rec["warm_s"], 3) if ok else ""
        row["hand"] = "" if hand is None else hand
        for c in CONFS:
            err = error_pct(rec["counts"][c], hand) if ok else None
            row[f"err_pct_conf{round(c * 100):03d}"] = "" if err is None else round(err, 1)
        row["cap_flag"] = ok and cap_flag(rec["counts"][CONFS[0]], settings.detector_max_det)
        rows.append(row)
    return rows


def load_model():
    """The real model, loaded through the adapter (MODEL_PATH, fail-fast checks). -> (model, seconds)."""
    start = time.perf_counter()
    with detector._lock:
        model = detector._get_model()
    return model, time.perf_counter() - start


def _sha16(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16] if path.is_file() else "missing"


def main(argv: Sequence[str] | None = None, load: Callable = load_model) -> int:
    parser = argparse.ArgumentParser(description="YOLO counts per confidence cut-off for a folder of photos.")
    parser.add_argument("--dir", type=Path, required=True, help="folder of photos (top-level image files only)")
    parser.add_argument(
        "--note",
        required=True,
        help="what the photos are, written into both files (committed: no DO numbers, names or plates)",
    )
    parser.add_argument("--out", type=Path, required=True, help="folder for yolo-conf.csv and yolo-conf.md")
    parser.add_argument("--hand", type=Path, help="CSV photo,count with neutral names photo_01..")
    parser.add_argument("--images", type=Path, help="folder for annotated photo_NN_conf025.jpg (keep it gitignored)")
    args = parser.parse_args(argv)

    # Never print real names or paths: only neutral photo names leave this function.
    if not args.dir.is_dir():
        print("--dir: folder not found", file=sys.stderr)
        return 1
    paths = list_photos(args.dir)
    if not paths:
        print("--dir: no image files at the top level", file=sys.stderr)
        return 1
    names = [neutral_name(i) for i in range(1, len(paths) + 1)]
    hands: dict[str, int] = {}
    if args.hand:
        try:
            hands = parse_hand(args.hand.read_text(encoding="utf-8-sig"), names)
        except (OSError, ValueError) as error:
            print(f"--hand: {error}", file=sys.stderr)
            return 1

    try:
        model, load_s = load()
    except Exception:  # noqa: BLE001 - a bad .pt raises many types; message/traceback hold the path: print neither
        print(
            "model file not found or not loadable, check MODEL_PATH and api/requirements-model.txt", file=sys.stderr
        )
        return 1
    run = adapter_detect(model)
    records: list[dict] = []
    first_s = None
    for name, path in zip(names, paths):
        try:
            data = path.read_bytes()
        except OSError:  # str(error) holds the real path
            print(f"{name}: cannot read file", file=sys.stderr)
            records.append({"photo": name, "error": "cannot read file"})
            continue
        try:
            if first_s is None:
                start = time.perf_counter()
                run(data, CONFS[0], True)
                first_s = time.perf_counter() - start
            rec = sweep_photo(data, run)
        except ValueError as error:
            print(f"{name}: {error}", file=sys.stderr)
            records.append({"photo": name, "error": str(error)})
            continue
        rec["photo"] = name
        records.append(rec)
        print(f"{name}: {rec['width']}x{rec['height']} counts {list(rec['counts'].values())} warm {rec['warm_s']:.2f} s")
        if args.images:
            args.images.mkdir(parents=True, exist_ok=True)
            ok, buf = cv2.imencode(".jpg", annotate(detector._decode(data), rec["pipes"], name), [cv2.IMWRITE_JPEG_QUALITY, 90])
            if ok:  # imencode + write_bytes: cv2.imwrite fails on non-ASCII Windows paths
                (args.images / f"{name}_conf025.jpg").write_bytes(buf.tobytes())
    if not any(not r.get("error") for r in records):
        print("no usable photos", file=sys.stderr)
        return 1

    names_by_id = getattr(model, "names", {}) or {}
    class_names = [names_by_id[k] for k in sorted(names_by_id)] if isinstance(names_by_id, dict) else list(names_by_id)
    for rec in records:
        for label in rec.get("classes", {}):
            if label not in class_names:
                class_names.append(label)
    meta = {
        "note": args.note,
        "date": datetime.date.today().isoformat(),
        "sha16": _sha16(Path(settings.model_path)),
        "ultralytics": getattr(sys.modules.get("ultralytics"), "__version__", "-"),
        "imgsz": settings.detector_imgsz,
        "max_det": settings.detector_max_det,
        "load_s": load_s,
        "first_s": first_s,
    }
    rows = _csv_rows(records, hands, class_names, args.note)
    args.out.mkdir(parents=True, exist_ok=True)
    with open(args.out / "yolo-conf.csv", "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (args.out / "yolo-conf.md").write_text(render_md(records, hands, meta), encoding="utf-8")
    print(f"photos: {len(records)}, hand counts: {len(hands)}, written: yolo-conf.csv, yolo-conf.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
