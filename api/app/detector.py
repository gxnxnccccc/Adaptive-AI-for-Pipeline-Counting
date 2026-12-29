"""Detector adapter: the ONLY place model output enters the API.

detect(image_bytes) -> {count, crop_box, pipes[{box, confidence, label?}], quality}
settings.detector picks the implementation:
- "mock" (default): OpenCV HoughCircles converted to boxes (tests, Docker).
- "yolo": the team's Ultralytics model at settings.model_path, loaded at API startup.
Both return the same shape. ultralytics is imported only inside the YOLO loader.
"""

import logging
import threading
import zlib
from pathlib import Path

import cv2
import numpy as np

from app.config import settings

# TODO(contract): box format - pixels or normalized 0-1? [x,y,w,h] or [x1,y1,x2,y2]? (mock: pixels, [x,y,w,h])
# TODO(contract): confidence - 0-1? which threshold counts as a pipe? (mock: 0-1, all returned)
# TODO(contract): circles vs boxes - Hough gives (cx,cy,r), YOLO gives boxes (mock: circle -> square box)
# TODO(contract): crop_box - does the model give it, or compute from pipe boxes? (mock: union of pipe boxes)

log = logging.getLogger(__name__)

MAX_SIDE = 1280  # Hough runs on a copy whose longest side is <= this (speed)
DARK_MEAN = 50
BRIGHT_MEAN = 205


class BadImage(ValueError):
    """The file is not a usable photo. The text is safe to show to the app."""


def _decode(image_bytes: bytes) -> np.ndarray:
    if not image_bytes:
        raise BadImage("empty image data")
    try:
        img = cv2.imdecode(np.frombuffer(image_bytes, np.uint8), cv2.IMREAD_COLOR)
    except cv2.error:  # OpenCV 5 raises (not None) past OPENCV_IO_MAX_IMAGE_PIXELS; its text holds build paths
        raise BadImage("cannot decode image: too large or corrupt") from None
    if img is None:
        raise BadImage("cannot decode image: not a valid image file")
    return img


def _brightness(gray: np.ndarray) -> str:
    mean = float(gray.mean())
    if mean < DARK_MEAN:
        return "dark"
    if mean > BRIGHT_MEAN:
        return "bright"
    return "ok"


def _confidence(gray: np.ndarray, cx: int, cy: int, r: int) -> float:
    """Mock confidence: edge contrast (inside vs ring outside) scaled by a
    deterministic per-position factor so values vary and a few are low."""
    h, w = gray.shape
    yy, xx = np.ogrid[:h, :w]
    d2 = (xx - cx) ** 2 + (yy - cy) ** 2
    inside = gray[d2 <= (0.8 * r) ** 2]
    ring = gray[(d2 >= (1.15 * r) ** 2) & (d2 <= (1.4 * r) ** 2)]
    if inside.size == 0 or ring.size == 0:
        return 0.3
    contrast = min(abs(float(inside.mean()) - float(ring.mean())) / 80.0, 1.0)
    jitter = 0.35 + 0.65 * ((zlib.crc32(f"{cx},{cy}".encode()) % 1000) / 1000.0)
    return round(max(0.05, min(0.99, contrast * jitter + 0.05)), 2)


def detect(image_bytes: bytes) -> dict:
    if settings.detector == "yolo":
        return _detect_yolo(image_bytes)
    return _detect_mock(image_bytes)


def _detect_mock(image_bytes: bytes) -> dict:
    img = _decode(image_bytes)
    oh, ow = img.shape[:2]
    scale = min(1.0, MAX_SIDE / max(oh, ow))
    if scale < 1.0:
        img = cv2.resize(img, (round(ow * scale), round(oh * scale)), interpolation=cv2.INTER_AREA)
    h, w = img.shape[:2]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    quality = {"brightness": _brightness(gray)}

    blur = cv2.medianBlur(gray, 5)
    min_r = max(5, min(h, w) // 60)
    max_r = max(min_r + 1, min(h, w) // 4)
    circles = cv2.HoughCircles(
        blur,
        cv2.HOUGH_GRADIENT,
        dp=1.2,
        minDist=min_r * 1.6,
        param1=100,
        param2=30,
        minRadius=min_r,
        maxRadius=max_r,
    )

    found = np.round(circles[0]).astype(int) if circles is not None else np.empty((0, 3), int)
    if len(found):
        # Pipes in one photo are similar in size and do not overlap: drop circles
        # far from the typical radius, then suppress overlaps (Hough returns
        # strongest first, so the first one kept wins).
        # Hough lists strongest first and spurious big circles are weak, so the
        # typical radius comes from the strongest few only.
        med = float(np.median(found[:20, 2]))
        found = found[(found[:, 2] >= 0.75 * med) & (found[:, 2] <= 1.3 * med)]
        kept = []
        for c in found:
            if all(np.hypot(c[0] - k[0], c[1] - k[1]) >= 1.2 * med for k in kept):
                kept.append(c)
        found = np.array(kept, int).reshape(-1, 3)

    pipes = []
    if len(found):
        for cx, cy, r in found:
            conf = _confidence(gray, int(cx), int(cy), int(r))
            # back to ORIGINAL pixel coordinates
            x0, y0 = max(round((cx - r) / scale), 0), max(round((cy - r) / scale), 0)
            x1, y1 = min(round((cx + r) / scale), ow), min(round((cy + r) / scale), oh)
            if x1 <= x0 or y1 <= y0:
                continue
            pipes.append(
                {
                    "box": [int(x0), int(y0), int(x1 - x0), int(y1 - y0)],
                    "confidence": conf,
                }
            )

    crop_box = None
    if pipes:
        x0 = min(p["box"][0] for p in pipes)
        y0 = min(p["box"][1] for p in pipes)
        x1 = max(p["box"][0] + p["box"][2] for p in pipes)
        y1 = max(p["box"][1] + p["box"][3] for p in pipes)
        crop_box = [x0, y0, x1 - x0, y1 - y0]

    return {"count": len(pipes), "crop_box": crop_box, "pipes": pipes, "quality": quality}


# --- YOLO (DETECTOR=yolo) ---------------------------------------------------

_model = None  # loaded once by _get_model()
_model_error: str | None = None  # type of the error in the last detection, None = it worked (models_status)
# One shared Ultralytics model is not documented as thread-safe and sync routes run in a
# threadpool: loading AND predict both happen under this lock (serialises inference).
_lock = threading.Lock()


def _yolo_class():
    """Fail fast: model file present and ultralytics importable; returns ultralytics.YOLO."""
    path = Path(settings.model_path)
    if not path.is_file():
        raise RuntimeError(f"DETECTOR=yolo but the model file is missing: {path} (set MODEL_PATH)")
    try:
        from ultralytics import YOLO  # heavy (torch): only ever imported here
    except ImportError as e:
        raise RuntimeError(
            f"DETECTOR=yolo but ultralytics cannot be imported ({e}); "
            f"install api/requirements-model.txt to use the model {path}"
        ) from e
    return YOLO


def check_detector() -> None:
    """Called at API startup: loads the model, so a missing or broken one stops the API here, not at the first upload.
    Kept out of module import so DETECTOR=yolo in the shell cannot break pytest collection."""
    if settings.detector == "yolo":
        if not settings.model_name:
            log.warning(
                "no settings file next to the model: using conf %s, imgsz %s, which may not fit it (ml/README.md)",
                settings.detector_conf,
                settings.detector_imgsz,
            )
        with _lock:
            _get_model()


def models_status() -> list[dict]:
    """For /health: one entry per model in use (none with the mock). "down" = the last detection failed; the next
    one that works sets it back to "up". Only the error type: /health is open and messages can hold paths."""
    if settings.detector != "yolo":
        return []
    error = _model_error or (None if _model is not None else "NotLoaded")
    return [
        {
            "name": settings.model_name or "unknown",
            "status": "down" if error else "up",
            "error": error,
            "conf": settings.detector_conf,
            "imgsz": settings.detector_imgsz,
        }
    ]


def _get_model():
    """Caller holds _lock."""
    global _model
    if _model is None:
        _model = _yolo_class()(str(Path(settings.model_path)))
    return _model


def _np(a) -> np.ndarray:
    """numpy array from numpy input or a torch tensor (.cpu().numpy())."""
    return a.cpu().numpy() if hasattr(a, "cpu") else np.asarray(a)


def _union_box(pipes: list[dict]) -> list[int] | None:
    """crop_box = union of the pipe boxes ([x, y, w, h]), None when there are none (same as the mock)."""
    if not pipes:
        return None
    x0 = min(p["box"][0] for p in pipes)
    y0 = min(p["box"][1] for p in pipes)
    x1 = max(p["box"][0] + p["box"][2] for p in pipes)
    y1 = max(p["box"][1] + p["box"][3] for p in pipes)
    return [x0, y0, x1 - x0, y1 - y0]


def _detect_yolo(image_bytes: bytes) -> dict:
    global _model_error
    img = _decode(image_bytes)  # bad bytes -> ValueError before the model is touched
    h, w = img.shape[:2]
    quality = {"brightness": _brightness(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))}

    # Full-size image: Ultralytics letterboxes to imgsz and returns xyxy in THIS image's pixels.
    # agnostic_nms: one pipe tagged as two classes is counted once. Inference errors are recorded and raised.
    with _lock:
        try:
            results = _get_model().predict(
                img,
                conf=settings.detector_conf,
                imgsz=settings.detector_imgsz,
                max_det=settings.detector_max_det,
                agnostic_nms=True,
                verbose=False,
            )
        except Exception as e:
            _model_error = type(e).__name__
            raise
        _model_error = None

    pipes = []
    raw = 0  # boxes predict returned, before the zero-size drop: max_det caps THIS number
    for r in results:
        xyxy = _np(r.boxes.xyxy).reshape(-1, 4)
        raw += len(xyxy)
        confs = _np(r.boxes.conf).reshape(-1)
        classes = _np(r.boxes.cls).reshape(-1)
        for (fx0, fy0, fx1, fy1), conf, cls in zip(xyxy, confs, classes):
            x0, x1 = (round(min(max(float(v), 0.0), w)) for v in (fx0, fx1))
            y0, y1 = (round(min(max(float(v), 0.0), h)) for v in (fy0, fy1))
            if x1 <= x0 or y1 <= y0:
                continue
            pipes.append(
                {
                    "box": [int(x0), int(y0), int(x1 - x0), int(y1 - y0)],
                    "confidence": round(float(conf), 2),
                    "label": str(r.names[int(cls)]),
                }
            )

    if raw >= settings.detector_max_det:
        # Log only (no path, no photo name); the response shape stays the same.
        log.warning(
            "YOLO returned %d boxes = DETECTOR_MAX_DET %d: the count may be capped (undercount); "
            "raise DETECTOR_MAX_DET",
            raw,
            settings.detector_max_det,
        )

    pipes.sort(key=lambda p: (p["box"][1] + p["box"][3] / 2, p["box"][0] + p["box"][2] / 2))
    return {"count": len(pipes), "crop_box": _union_box(pipes), "pipes": pipes, "quality": quality}
