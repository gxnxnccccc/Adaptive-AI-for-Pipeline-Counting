# ml: training the pipe detector

Produces `models/best.pt` for the API's YOLO path (`DETECTOR=yolo`, see `api/docs/overview.md`).
Datasets (`datasets/`), runs (`ml/runs/`) and weights are git-ignored: never commit them.

## Setup (Windows, from the repo root, NVIDIA GPU)
```
py -3.12 -m venv ml/.venv
ml/.venv/Scripts/pip install torch torchvision --index-url https://download.pytorch.org/whl/cu128
ml/.venv/Scripts/pip install -r ml/requirements.txt
```

## Data
Roboflow export: Resize "Fit within" 1280x1280, Auto-Orient, no augmentation, split 70/15/15, format YOLOv8.
Unzip into `datasets/<version>/`, then:
```
ml/.venv/Scripts/python ml/prep.py datasets/v9          # -> datasets/v9-prep
```

## Train
`imgsz=1280` matches the API default `DETECTOR_IMGSZ`. `max_det=2000`: photos hold up to ~1,600 pipes and the
default 300 would cap validation. `flipud`: a bundle seen from the front has no "up". `batch=2`: 3.4 GB on a 6 GB RTX 4050;
AutoBatch picks 1 there and batch 4 spills into system RAM. `project` must be absolute or Ultralytics nests it under `runs/detect/`.
```
ml/.venv/Scripts/yolo detect train model=ml/pretrained/yolo26s.pt data=datasets/v9-prep/data.yaml imgsz=1280 epochs=150 patience=30 batch=2 flipud=0.5 max_det=2000 workers=4 project="$(pwd -W)/ml/runs" name=yolo26s-1280
```
Baseline: the same with `model=ml/pretrained/yolo11s.pt name=yolo11s-1280`.

## Pick the model by counting error
```
ml/.venv/Scripts/python ml/count_eval.py ml/runs/yolo26s-1280/weights/best.pt datasets/v9-prep valid
ml/.venv/Scripts/python ml/count_eval.py ml/runs/yolo26s-1280/weights/best.pt datasets/v9-prep test --conf <best on valid>
```
Choose the threshold on `valid`, report `test` once. The winner goes to `models/best.pt`, its threshold to `DETECTOR_CONF`.
