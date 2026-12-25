"""Entry test for the model slot: a new model replaces models/best.pt only if it counts better on valid.

  ml/.venv/Scripts/python ml/promote.py ml/runs/<run>/weights/best.pt datasets/v9-prep --name <run>

1. Picks the new model's threshold on valid (lowest counting error).
2. Measures the current model on the same photos, with the threshold in its own settings file.
3. Better: the current pair goes to models/old/, the new one becomes best.pt + best.json. Restart the API after.
   Not better: nothing changes, exit code 1.
Roll back: copy a pair from models/old/ to models/best.pt and models/best.json, then restart the API.
"""

import argparse
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

from count_eval import best_threshold, load_split, report

MODELS = Path(__file__).resolve().parents[1] / "models"


def install(new: Path, meta: dict, models: Path) -> None:
    """Back up the current best.pt + best.json, then put the new pair in place."""
    pt, js = models / "best.pt", models / "best.json"
    models.mkdir(exist_ok=True)
    if pt.exists():
        old = models / "old"
        old.mkdir(exist_ok=True)
        name = json.loads(js.read_text(encoding="utf-8-sig"))["name"]
        stem = f"{datetime.now():%Y%m%d-%H%M%S}-{name}"
        shutil.copy2(pt, old / f"{stem}.pt")
        shutil.copy2(js, old / f"{stem}.json")
    # both written next to the target first, so a full disk cannot leave a half-copied model in the slot
    shutil.copy2(new, models / "new.pt")
    (models / "new.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    (models / "new.pt").replace(pt)
    (models / "new.json").replace(js)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("weights", type=Path)
    ap.add_argument("data", type=Path)
    ap.add_argument("--name", required=True, help="shown in /health, e.g. yolo11s-1280 (letters, digits, . _ -)")
    ap.add_argument("--imgsz", type=int, default=1280)
    ap.add_argument("--dry-run", action="store_true", help="compare only, install nothing")
    a = ap.parse_args()
    if not a.name.replace("-", "").replace("_", "").replace(".", "").isalnum():
        ap.error("--name: letters, digits, . _ - only")  # it becomes a file name in models/old/

    current = MODELS / "best.pt"
    if current.exists() and not current.with_suffix(".json").exists():
        ap.error(f"{current.with_suffix('.json')} is missing: write name, conf and imgsz of the current model first")

    print(f"== new: {a.name}")
    truth, confs, _ = load_split(a.weights, a.data, "valid", a.imgsz)
    conf, new_mae = best_threshold(truth, confs)

    if current.exists():
        meta = json.loads(current.with_suffix(".json").read_text(encoding="utf-8-sig"))
        print(f"== current: {meta['name']}")
        truth, confs, _ = load_split(current, a.data, "valid", meta["imgsz"])
        old_mae = report(truth, confs, meta["conf"])
        if new_mae >= old_mae:
            print(f"NOT better: {new_mae:.2f} against {old_mae:.2f} pipes off per photo. {meta['name']} stays.")
            return 1
        print(f"Better: {new_mae:.2f} against {old_mae:.2f} pipes off per photo.")
    if a.dry_run:
        print("Dry run: nothing installed.")
        return 0
    install(a.weights, {"name": a.name, "conf": conf, "imgsz": a.imgsz}, MODELS)
    print(f"{a.name} installed with conf {conf}. Restart the API.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
