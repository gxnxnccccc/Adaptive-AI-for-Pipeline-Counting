"""Counting error of a model on one split: what the app actually shows is len(boxes).

Pick the threshold on valid, report once on test:
  ml/.venv/Scripts/python ml/count_eval.py ml/runs/<run>/weights/best.pt datasets/v9-prep valid
  ml/.venv/Scripts/python ml/count_eval.py ml/runs/<run>/weights/best.pt datasets/v9-prep test --conf 0.3

Predicts once at a low conf and filters per threshold. Same predict args as api/app/detector.py.
"""

import argparse
import statistics
from pathlib import Path

import numpy as np
from ultralytics import YOLO

THRESHOLDS = [round(t, 2) for t in np.arange(0.10, 0.65, 0.05)]

ap = argparse.ArgumentParser()
ap.add_argument("weights")
ap.add_argument("data", type=Path)
ap.add_argument("split", choices=["valid", "test"])
ap.add_argument("--conf", type=float, help="report only this threshold")
ap.add_argument("--imgsz", type=int, default=1280)
a = ap.parse_args()

model = YOLO(a.weights)
truth, confs, names = [], [], []
for img in sorted((a.data / a.split / "images").iterdir()):
    label = a.data / a.split / "labels" / (img.stem + ".txt")
    truth.append(sum(1 for r in label.read_text().splitlines() if r.strip()) if label.exists() else 0)
    r = model.predict(img, conf=0.05, imgsz=a.imgsz, max_det=2000, agnostic_nms=True, verbose=False)[0]
    confs.append(r.boxes.conf.cpu().numpy())
    names.append(img.name)


def report(t: float) -> float:
    err = [int((c >= t).sum()) - n for c, n in zip(confs, truth)]
    mae = statistics.mean(abs(e) for e in err)
    pct = statistics.mean(abs(e) / n for e, n in zip(err, truth) if n) * 100
    exact5 = sum(abs(e) <= max(1, 0.05 * n) for e, n in zip(err, truth)) / len(err) * 100
    print(f"conf {t:.2f}  MAE {mae:6.2f}  mean |err| {pct:5.1f}%  within 5%: {exact5:5.1f}%  bias {statistics.mean(err):+.2f}")
    return mae


print(f"{a.split}: {len(truth)} photos, {sum(truth)} pipes, imgsz {a.imgsz}")
if a.conf is not None:
    report(a.conf)
    err = [int((c >= a.conf).sum()) - n for c, n in zip(confs, truth)]
    print("worst:", sorted(zip(map(abs, err), err, truth, names), reverse=True)[:5])
else:
    best = min(THRESHOLDS, key=report)
    print(f"lowest MAE at conf {best}")
