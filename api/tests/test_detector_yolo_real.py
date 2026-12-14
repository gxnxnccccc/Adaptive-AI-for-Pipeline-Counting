"""YOLO Task 5: the REAL best.pt through the normal detector.detect() path (DETECTOR=yolo).

Skipped when models/best.pt (config's MODEL_PATH default) is missing or ultralytics is not installed,
so CI / Docker / a teammate without the model stay green. The model is loaded once per module.
No photo name or path is ever printed or asserted (private site photos).
"""

import importlib.util
import sys

import cv2
import numpy as np
import pytest

from app import detector
from app.config import API_DIR, Settings, settings

MODEL = Settings.model_fields["model_path"].default  # models/best.pt, ignores a MODEL_PATH env override
SAMPLES = API_DIR.parent / "samples"  # gitignored
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}


def _has_ultralytics() -> bool:
    try:
        return importlib.util.find_spec("ultralytics") is not None  # no import here: torch is slow
    except (ImportError, ValueError):
        return False


pytestmark = pytest.mark.skipif(
    not (MODEL.is_file() and _has_ultralytics()),
    reason="real-model test: needs models/best.pt and ultralytics (api/requirements-model.txt)",
)


@pytest.fixture(scope="module")
def real_model():
    """Loaded once through the API's own loader; every patch is undone when the module ends."""
    before = set(sys.modules)
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("YOLO_OFFLINE", "1")  # before ultralytics is imported: no online checks / usage events
        mp.setattr(settings, "model_path", MODEL)
        mp.setattr(detector, "_model", None)
        with detector._lock:
            model = detector._get_model()
        yield model
    # Later tests (test_yolo_sweep) check that fake runs never import ultralytics: forget the modules this
    # fixture imported. torch stays loaded (it cannot be re-imported); nothing later imports ultralytics.
    for name in set(sys.modules) - before:
        if name == "ultralytics" or name.startswith("ultralytics."):
            del sys.modules[name]


@pytest.fixture
def yolo_real(real_model, monkeypatch):
    """DETECTOR=yolo for one test (overrides the conftest mock pin), predict calls counted."""
    monkeypatch.setattr(settings, "detector", "yolo")
    monkeypatch.setattr(settings, "model_path", MODEL)
    monkeypatch.setattr(detector, "_model", real_model)
    calls = []
    predict = real_model.predict

    def spy(*args, **kwargs):
        calls.append(kwargs)
        return predict(*args, **kwargs)

    monkeypatch.setattr(real_model, "predict", spy)
    return real_model, calls


def _synthetic_stack(rows=4, cols=6, r=30) -> tuple[bytes, int, int]:
    """Grey pipe ends (ring + dark bore) in rows on a dark background; no private photo needed."""
    h, w = rows * 2 * r + 80, cols * 2 * r + 80
    img = np.full((h, w, 3), 50, np.uint8)
    for i in range(rows):
        for j in range(cols):
            c = (40 + r + j * 2 * r, 40 + r + i * 2 * r)
            cv2.circle(img, c, r - 2, (170, 170, 170), -1)
            cv2.circle(img, c, r - 8, (35, 35, 35), -1)
    ok, buf = cv2.imencode(".png", img)
    assert ok
    return buf.tobytes(), w, h


def _assert_contract(res: dict, w: int, h: int, names: dict) -> None:
    assert set(res) == {"count", "crop_box", "pipes", "quality"}
    assert res["count"] == len(res["pipes"])
    assert res["quality"]["brightness"] in {"dark", "ok", "bright"}
    for p in res["pipes"]:
        assert set(p) == {"box", "confidence", "label"}
        x, y, bw, bh = p["box"]
        assert all(type(v) is int for v in p["box"])
        assert x >= 0 and y >= 0 and bw > 0 and bh > 0 and x + bw <= w and y + bh <= h
        assert 0 <= p["confidence"] <= 1
        assert p["confidence"] >= settings.detector_conf - 0.005  # predict(conf=...) cut-off, 2-dp rounding
        assert p["label"] in names.values()
    if not res["pipes"]:
        assert res["crop_box"] is None
        return
    x0 = min(p["box"][0] for p in res["pipes"])
    y0 = min(p["box"][1] for p in res["pipes"])
    x1 = max(p["box"][0] + p["box"][2] for p in res["pipes"])
    y1 = max(p["box"][1] + p["box"][3] for p in res["pipes"])
    assert res["crop_box"] == [x0, y0, x1 - x0, y1 - y0]
    assert x1 <= w and y1 <= h


def _assert_ran_with_settings(calls: list[dict]) -> None:
    assert len(calls) == 1
    assert calls[0] == {
        "conf": settings.detector_conf,
        "imgsz": settings.detector_imgsz,
        "max_det": settings.detector_max_det,
        "agnostic_nms": True,
        "verbose": False,
    }


def test_real_model_on_a_synthetic_stack(yolo_real):
    model, calls = yolo_real
    data, w, h = _synthetic_stack()
    res = detector.detect(data)
    _assert_ran_with_settings(calls)
    _assert_contract(res, w, h, model.names)  # holds for 0 boxes too (drawn circles are not real pipes)


def _first_sample():
    if not SAMPLES.is_dir():
        return None
    photos = sorted(p for p in SAMPLES.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXT)
    return photos[0] if photos else None


def test_real_model_on_the_first_local_sample(yolo_real):
    """Optional: first top-level image in samples/ (repo root) (gitignored). Name/path never printed or asserted."""
    photo = _first_sample()
    if photo is None:
        pytest.skip("no image in samples/ (repo root)")
    data = photo.read_bytes()
    del photo
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    assert img is not None, "first sample does not decode"
    h, w = img.shape[:2]
    model, calls = yolo_real
    res = detector.detect(data)
    _assert_ran_with_settings(calls)
    _assert_contract(res, w, h, model.names)


def test_mock_is_back_after_the_real_tests():
    """The conftest pin still applies here: nothing above leaks DETECTOR=yolo."""
    assert settings.detector == "mock"
