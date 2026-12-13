"""Counting error of a model on one split: what the app actually shows is len(boxes).

Pick the threshold on valid, report once on test:
  ml/.venv/Scripts/python ml/count_eval.py ml/runs/<run>/weights/best.pt datasets/v9-prep valid
  ml/.venv/Scripts/python ml/count_eval.py ml/runs/<run>/weights/best.pt datasets/v9-prep test --conf 0.3

Predicts once at a low conf and filters per threshold. Same predict args as api/app/detector.py.
"""

import argparse
import statistics
from pathlib import Path

THRESHOLDS = [round(0.10 + 0.05 * i, 2) for i in range(11)]  # 0.10 .. 0.60


def load_split(weights, data: Path, split: str, imgsz: int) -> tuple[list[int], list, list[str]]:
    """-> (labelled pipes, box confidences, photo name), one entry per photo."""
    from ultralytics import YOLO  # heavy (torch): only when a model is really run

    model = YOLO(weights)
    truth, confs, names = [], [], []
    for img in sorted((data / split / "images").iterdir()):
        label = data / split / "labels" / (img.stem + ".txt")
        truth.append(sum(1 for r in label.read_text().splitlines() if r.strip()) if label.exists() else 0)
        r = model.predict(img, conf=0.05, imgsz=imgsz, max_det=2000, agnostic_nms=True, verbose=False)[0]
        confs.append(r.boxes.conf.cpu().numpy())
        names.append(img.name)
    print(f"{split}: {len(truth)} photos, {sum(truth)} pipes, imgsz {imgsz}")
    return truth, confs, names


def errors(truth: list[int], confs: list, t: float) -> list[int]:
    return [int((c >= t).sum()) - n for c, n in zip(confs, truth)]


def report(truth: list[int], confs: list, t: float) -> float:
    err = errors(truth, confs, t)
    mae = statistics.mean(abs(e) for e in err)
    pct = statistics.mean(abs(e) / n for e, n in zip(err, truth) if n) * 100
    exact5 = sum(abs(e) <= max(1, 0.05 * n) for e, n in zip(err, truth)) / len(err) * 100
    print(f"conf {t:.2f}  MAE {mae:6.2f}  mean |err| {pct:5.1f}%  within 5%: {exact5:5.1f}%  bias {statistics.mean(err):+.2f}")
    return mae


def best_threshold(truth: list[int], confs: list) -> tuple[float, float]:
    """-> (threshold with the lowest MAE, that MAE)."""
    mae = {t: report(truth, confs, t) for t in THRESHOLDS}
    best = min(mae, key=mae.get)
    print(f"lowest MAE at conf {best}")
    return best, mae[best]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("weights")
    ap.add_argument("data", type=Path)
    ap.add_argument("split", choices=["valid", "test"])
    ap.add_argument("--conf", type=float, help="report only this threshold")
    ap.add_argument("--imgsz", type=int, default=1280)
    a = ap.parse_args()

    truth, confs, names = load_split(a.weights, a.data, a.split, a.imgsz)
    if a.conf is not None:
        report(truth, confs, a.conf)
        err = errors(truth, confs, a.conf)
        print("worst:", sorted(zip(map(abs, err), err, truth, names), reverse=True)[:5])
    else:
        best_threshold(truth, confs)
