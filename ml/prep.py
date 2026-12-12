"""Turn a Roboflow YOLOv8 export into a training-ready copy: datasets/<v> -> datasets/<v>-prep.

- polygon rows -> boxes (Roboflow mixes both; Ultralytics would convert silently)
- class names fixed (typo, 'c' -> 'c-channel'); class ids stay the same
- data.yaml with absolute paths
- duplicate uploads dropped (one copy per source photo, test > valid > train); fails if a split is missing

Run from the repo root:  ml/.venv/Scripts/python ml/prep.py datasets/v9
"""

import re
import shutil
import sys
from pathlib import Path

import yaml

RENAME = {"c": "c-channel", "rectagular pipe": "rectangular pipe"}
SPLITS = ("train", "valid", "test")


def to_box(row: str) -> str:
    """'cls x y w h' unchanged; 'cls x1 y1 x2 y2 ...' (polygon) -> 'cls cx cy w h'."""
    p = row.split()
    if len(p) == 5:
        return row.strip()
    xs, ys = [float(v) for v in p[1::2]], [float(v) for v in p[2::2]]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    return f"{p[0]} {(x0 + x1) / 2:.6f} {(y0 + y1) / 2:.6f} {x1 - x0:.6f} {y1 - y0:.6f}"


def source(stem: str) -> str:
    return re.sub(r"\.rf\..*", "", stem)  # Roboflow: <photo>_jpg.rf.<hash>


assert to_box("0 .1 .2 .3 .4") == "0 .1 .2 .3 .4"
assert to_box("2 0.1 0.2 0.5 0.2 0.3 0.6") == "2 0.300000 0.400000 0.400000 0.400000"
assert source("IMG_1_jpg.rf.abc123") == "IMG_1_jpg"

src = Path(sys.argv[1]).resolve()
dst = src.with_name(src.name + "-prep")
if dst.exists():
    shutil.rmtree(dst)

# The Roboflow project holds photos uploaded twice: keep one copy, test first, so evaluation sets stay whole.
seen: set[str] = set()
dropped = 0
for split in ("test", "valid", "train"):
    images = sorted((src / split / "images").glob("*"))
    if not images:
        sys.exit(f"missing or empty split: {src / split}")
    (dst / split / "images").mkdir(parents=True)
    (dst / split / "labels").mkdir()
    for img in images:
        if source(img.stem) in seen:
            dropped += 1
            continue
        seen.add(source(img.stem))
        shutil.copy2(img, dst / split / "images")
        label = src / split / "labels" / (img.stem + ".txt")
        rows = [to_box(r) for r in label.read_text().splitlines() if r.strip()] if label.exists() else []
        (dst / split / "labels" / label.name).write_text("\n".join(rows) + "\n" if rows else "")

names = [RENAME.get(n, n) for n in yaml.safe_load((src / "data.yaml").read_text())["names"]]
cfg = {"path": str(dst), "train": "train/images", "val": "valid/images", "test": "test/images", "names": names}
(dst / "data.yaml").write_text(yaml.safe_dump(cfg, sort_keys=False))
print(f"{dst}: {names}, {len(seen)} photos kept, {dropped} duplicates dropped")
