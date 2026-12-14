"""YOLO adapter (plan yolo-detector Task 2) with a FAKE model: no ultralytics/torch, no .pt is ever loaded."""

import sys
import threading
import time
import types
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app import detector
from app.config import settings
from app.main import app
from tests.conftest import png_stack

W, H = 200, 100
NAMES = {0: "c", 1: "circular pipe", 2: "no hole pipe", 3: "rectagular pipe"}


def _png(w=W, h=H, value=128) -> bytes:
    ok, buf = cv2.imencode(".png", np.full((h, w, 3), value, np.uint8))
    assert ok
    return buf.tobytes()


class _Tensor:
    """Looks like a torch tensor: only .cpu().numpy() gives the values."""

    def __init__(self, a):
        self._a = np.asarray(a)

    def cpu(self):
        return self

    def numpy(self):
        return self._a


class FakeModel:
    def __init__(self, boxes, confs=None, classes=None, names=NAMES, tensor=False, delay=0.0):
        n = len(boxes)
        wrap = _Tensor if tensor else np.asarray
        self.boxes = types.SimpleNamespace(
            xyxy=wrap(np.array(boxes, np.float32).reshape(n, 4)),
            conf=wrap(np.array(confs if confs is not None else [0.97] * n, np.float32)),
            cls=wrap(np.array(classes if classes is not None else [1] * n, np.float32)),
        )
        self.names = names
        self.delay = delay
        self.calls = []
        self.active = 0
        self.max_active = 0
        self._count_lock = threading.Lock()

    def predict(self, img, **kw):
        with self._count_lock:
            self.active += 1
            self.max_active = max(self.max_active, self.active)
        self.calls.append((img, kw))
        time.sleep(self.delay)
        with self._count_lock:
            self.active -= 1
        return [types.SimpleNamespace(boxes=self.boxes, names=self.names)]


@pytest.fixture
def yolo(monkeypatch):
    """DETECTOR=yolo with an injectable fake model (overrides the conftest mock pin)."""
    monkeypatch.setattr(settings, "detector", "yolo")

    def use(model):
        monkeypatch.setattr(detector, "_get_model", lambda: model)
        return model

    return use


def test_xyxy_floats_become_xywh_ints(yolo):
    yolo(FakeModel([[10.4, 20.6, 50.2, 60.7]], confs=[0.97]))
    res = detector.detect(_png())
    assert res["pipes"][0]["box"] == [10, 21, 40, 40]
    assert all(type(v) is int for v in res["pipes"][0]["box"])
    assert res["pipes"][0]["confidence"] == pytest.approx(0.97)


def test_boxes_clamped_to_the_image(yolo):
    yolo(FakeModel([[-5, -3, 30, 40], [180, 80, 230, 120]]))
    boxes = [p["box"] for p in detector.detect(_png())["pipes"]]
    assert boxes == [[0, 0, 30, 40], [180, 80, 20, 20]]


def test_zero_or_negative_size_dropped(yolo):
    yolo(
        FakeModel(
            [
                [50, 50, 50, 60],  # w = 0
                [60, 10, 40, 30],  # x1 < x0
                [250, 10, 300, 20],  # fully right of the image -> w = 0 after clamp
                [10.2, 10, 10.4, 20],  # rounds to w = 0
                [5, 5, 15, 15],  # kept
            ]
        )
    )
    res = detector.detect(_png())
    assert [p["box"] for p in res["pipes"]] == [[5, 5, 10, 10]]
    assert res["count"] == 1


def test_sorted_by_centre_y_then_x(yolo):
    yolo(FakeModel([[100, 50, 120, 70], [10, 50, 30, 70], [150, 0, 170, 20], [50, 0, 70, 20]]))
    boxes = [p["box"] for p in detector.detect(_png())["pipes"]]
    assert boxes == [[50, 0, 20, 20], [150, 0, 20, 20], [10, 50, 20, 20], [100, 50, 20, 20]]


def test_count_and_crop_box_union(yolo):
    yolo(FakeModel([[10, 20, 30, 40], [100, 5, 150, 90], [60, 60, 70, 95]]))
    res = detector.detect(_png())
    assert res["count"] == len(res["pipes"]) == 3
    assert res["crop_box"] == [10, 5, 140, 90]


def test_no_boxes(yolo):
    yolo(FakeModel([]))
    res = detector.detect(_png())
    assert res["count"] == 0
    assert res["pipes"] == []
    assert res["crop_box"] is None


def test_same_shape_as_mock(yolo):
    yolo(FakeModel([[10, 20, 30, 40]], confs=[0.96], classes=[3]))
    res = detector.detect(_png())
    assert set(res) == {"count", "crop_box", "pipes", "quality"}
    assert res["pipes"][0] == {"box": [10, 20, 20, 20], "confidence": pytest.approx(0.96), "label": "rectagular pipe"}
    assert res["quality"] == {"brightness": "ok"}


def test_dark_quality_flag(yolo):
    yolo(FakeModel([]))
    assert detector.detect(_png(value=10))["quality"]["brightness"] == "dark"


def test_predict_gets_settings_and_full_image(yolo, monkeypatch):
    monkeypatch.setattr(settings, "detector_conf", 0.5)
    monkeypatch.setattr(settings, "detector_imgsz", 320)
    monkeypatch.setattr(settings, "detector_max_det", 7)
    model = yolo(FakeModel([]))
    detector.detect(_png(w=640, h=480))
    (img, kw), = model.calls
    assert kw == {"conf": 0.5, "imgsz": 320, "max_det": 7, "agnostic_nms": True, "verbose": False}
    assert isinstance(img, np.ndarray) and img.shape == (480, 640, 3)  # full decoded BGR, no pre-resize


def test_label_from_names(yolo):
    yolo(FakeModel([[0, 0, 10, 10], [20, 0, 30, 10], [40, 0, 50, 10], [60, 0, 70, 10]], classes=[0, 1, 2, 3]))
    labels = [p["label"] for p in detector.detect(_png())["pipes"]]
    assert labels == ["c", "circular pipe", "no hole pipe", "rectagular pipe"]


def test_tensor_like_outputs(yolo):
    yolo(FakeModel([[10, 20, 30, 40]], confs=[0.99], classes=[2], tensor=True))
    res = detector.detect(_png())
    assert res["pipes"] == [{"box": [10, 20, 20, 20], "confidence": pytest.approx(0.99), "label": "no hole pipe"}]


def test_bad_bytes_value_error_before_the_model(yolo):
    model = yolo(FakeModel([]))
    with pytest.raises(ValueError):
        detector.detect(b"not an image")
    with pytest.raises(ValueError):
        detector.detect(b"")
    assert model.calls == []


def test_two_threads_at_once(yolo):
    model = yolo(FakeModel([[10, 20, 30, 40], [100, 5, 150, 90]], delay=0.05))
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(detector.detect, [_png(), _png()]))
    for res in results:
        assert res["count"] == 2
        assert [p["box"] for p in res["pipes"]] == [[10, 20, 20, 20], [100, 5, 50, 85]]
    assert len(model.calls) == 2
    assert model.max_active == 1  # predict runs under the lock


def test_model_loaded_once_lazily(monkeypatch, tmp_path):
    """Real _get_model with a fake `ultralytics` module: built once, from MODEL_PATH, on first use."""
    weights = tmp_path / "fake.pt"
    weights.write_bytes(b"")  # never opened: the fake YOLO class below ignores it
    built = []

    class FakeYOLO:
        def __init__(self, path):
            built.append(path)
            self._m = FakeModel([[10, 20, 30, 40]])

        def predict(self, img, **kw):
            return self._m.predict(img, **kw)

    monkeypatch.setitem(sys.modules, "ultralytics", types.SimpleNamespace(YOLO=FakeYOLO))
    monkeypatch.setattr(detector, "_model", None)
    monkeypatch.setattr(settings, "detector", "yolo")
    monkeypatch.setattr(settings, "model_path", weights)
    assert built == []
    assert detector.detect(_png())["count"] == 1
    assert detector.detect(_png())["count"] == 1
    assert built == [str(weights)]


def test_detect_yolo_missing_model_raises(monkeypatch, tmp_path):
    """No silent fallback to the mock when the weights are missing."""
    monkeypatch.setattr(detector, "_model", None)
    monkeypatch.setattr(settings, "detector", "yolo")
    monkeypatch.setattr(settings, "model_path", tmp_path / "missing.pt")
    with pytest.raises(RuntimeError, match="missing.pt"):
        detector.detect(_png())


def test_check_missing_model_file(monkeypatch, tmp_path):
    missing = tmp_path / "nope" / "best.pt"
    monkeypatch.setattr(settings, "detector", "yolo")
    monkeypatch.setattr(settings, "model_path", missing)
    with pytest.raises(RuntimeError) as e:
        detector.check_detector()
    assert str(missing) in str(e.value)


def test_check_ultralytics_not_importable(monkeypatch, tmp_path):
    weights = tmp_path / "fake.pt"
    weights.write_bytes(b"")  # exists, never loaded
    monkeypatch.setitem(sys.modules, "ultralytics", None)  # makes `import ultralytics` raise ImportError
    monkeypatch.setattr(settings, "detector", "yolo")
    monkeypatch.setattr(settings, "model_path", weights)
    with pytest.raises(RuntimeError) as e:
        detector.check_detector()
    assert "requirements-model.txt" in str(e.value)
    assert str(weights) in str(e.value)


def test_check_mock_does_nothing(monkeypatch, tmp_path):
    monkeypatch.setitem(sys.modules, "ultralytics", None)
    monkeypatch.setattr(settings, "model_path", tmp_path / "missing.pt")
    assert detector.check_detector() is None  # settings.detector is "mock" (conftest)


def test_api_refuses_to_start_without_model(monkeypatch, tmp_path, repo):
    missing = tmp_path / "best.pt"
    monkeypatch.setattr(settings, "detector", "yolo")
    monkeypatch.setattr(settings, "model_path", missing)
    with pytest.raises(RuntimeError, match="best.pt"), TestClient(app):
        pass


def test_api_starts_in_mock_mode(repo):
    with TestClient(app) as c:
        assert c.get("/health").json()["detector"] == "mock"


def test_startup_loads_the_model_and_health_reports_it(yolo, monkeypatch, repo):
    monkeypatch.setattr(settings, "model_name", "yolo-test")
    monkeypatch.setattr(detector, "_model_error", None)
    model = yolo(FakeModel([[10, 20, 30, 40]]))
    monkeypatch.setattr(detector, "_model", model)  # what the real _get_model() leaves behind
    up = {"name": "yolo-test", "status": "up", "error": None, "conf": 0.45, "imgsz": 1280}
    with TestClient(app, raise_server_exceptions=False) as c:
        h = c.get("/health").json()
        assert (h["status"], h["models_total"], h["models_up"], h["models"]) == ("ok", 1, 1, [up])

        works = model.predict

        def broken(img, **kw):
            raise MemoryError("secret path C:/x")

        model.predict = broken
        assert _upload(c, _png())["images"][0]["error"]  # the only photo failed: still 200
        r = c.get("/health")
        h = r.json()
        assert (r.status_code, h["status"], h["models_total"], h["models_up"]) == (200, "degraded", 1, 0)
        assert h["models"] == [{**up, "status": "down", "error": "MemoryError"}]
        assert "secret" not in r.text

        model.predict = works
        assert _upload(c, _png())["images"][0]["count"] == 1
        assert c.get("/health").json()["status"] == "ok"  # one good detection brings it back


def test_startup_fails_on_a_broken_model_file(monkeypatch, tmp_path, repo):
    weights = tmp_path / "broken.pt"
    weights.write_bytes(b"not a model")

    def broken_yolo(path):
        raise ValueError("bad magic number")

    monkeypatch.setitem(sys.modules, "ultralytics", types.SimpleNamespace(YOLO=broken_yolo))
    monkeypatch.setattr(detector, "_model", None)
    monkeypatch.setattr(settings, "detector", "yolo")
    monkeypatch.setattr(settings, "model_path", weights)
    with pytest.raises(ValueError, match="bad magic"), TestClient(app):
        pass


# --- through the API (tester): label in the response, never stored ---------------------------


def _upload(client, data: bytes):
    r = client.post("/api/counts", files=[("images", ("a.png", data, "image/png"))])
    assert r.status_code == 200, r.text
    return r.json()


def test_upload_yolo_response_has_label_and_repo_drops_it(yolo, client, repo):
    yolo(FakeModel([[100, 5, 150, 90], [10, 20, 30, 40]], confs=[0.96, 0.98], classes=[3, 1]))
    img = _upload(client, _png())["images"][0]
    assert img["error"] is None
    assert img["count"] == len(img["pipes"]) == 2
    assert img["pipes"] == [
        {"box": [10, 20, 20, 20], "confidence": pytest.approx(0.98), "label": "circular pipe"},
        {"box": [100, 5, 50, 85], "confidence": pytest.approx(0.96), "label": "rectagular pipe"},
    ]
    assert img["crop_box"] == [10, 5, 140, 85]
    (row,) = repo.images
    assert row["model_count"] == 2
    assert [p["position"] for p in repo.pipes] == [0, 1]
    assert [p["box"] for p in repo.pipes] == [[10, 20, 20, 20], [100, 5, 50, 85]]
    assert all("label" not in p for p in repo.pipes)  # additive response field only, no migration


def test_upload_mock_pipes_keep_the_web_shape(client, repo):
    img = _upload(client, png_stack())["images"][0]
    assert img["count"] == len(img["pipes"]) > 0
    for p in img["pipes"]:
        assert set(p) == {"box", "confidence", "label"}
        assert p["label"] is None  # mock: null, web reads only box + confidence
        assert len(p["box"]) == 4 and 0 <= p["confidence"] <= 1
    assert all("label" not in p for p in repo.pipes)


def test_upload_yolo_bad_image_is_a_per_image_error(yolo, client, repo):
    model = yolo(FakeModel([[10, 20, 30, 40]]))
    r = client.post(
        "/api/counts",
        files=[("images", ("bad.png", b"not an image", "image/png")), ("images", ("ok.png", _png(), "image/png"))],
    )
    assert r.status_code == 200
    bad, ok = r.json()["images"]
    assert bad["error"] and bad["pipes"] == []
    assert ok["error"] is None and ok["count"] == 1
    assert len(model.calls) == 1


@pytest.mark.parametrize("error", [RuntimeError, ValueError])  # a ValueError from the MODEL is not a bad file
def test_model_error_on_one_photo_keeps_the_others(yolo, client, repo, error):
    model = yolo(FakeModel([[10, 20, 30, 40]]))
    works = model.predict

    def fails_on_the_second(img, **kw):
        if img[0, 0, 0] == 20:
            raise error("secret path C:/x")
        return works(img, **kw)

    model.predict = fails_on_the_second
    r = client.post("/api/counts", files=[("images", (f"{v}.png", _png(value=v), "image/png")) for v in (10, 20, 30)])
    assert r.status_code == 200, r.text
    first, failed, last = r.json()["images"]
    assert first["count"] == last["count"] == 1 and first["error"] is None and last["error"] is None
    assert failed["error"] == "detection failed: the model could not process this photo"
    assert failed["count"] is None and failed["pipes"] == []
    assert "secret" not in r.text
    assert [(i["model_count"], i["storage_path"] is not None) for i in repo.images] == [(1, True), (0, False), (1, True)]


# --- max_det cap warning (Task 5): the response schema is unchanged, only a log line -----------


def _row_of_boxes(n):
    return [[i * 2, 0, i * 2 + 2, 2] for i in range(n)]


def test_warns_when_the_model_hits_max_det(yolo, monkeypatch, caplog):
    monkeypatch.setattr(settings, "detector_max_det", 3)
    yolo(FakeModel(_row_of_boxes(3)))
    with caplog.at_level("WARNING", logger="app.detector"):
        res = detector.detect(_png())
    assert res["count"] == 3
    assert set(res) == {"count", "crop_box", "pipes", "quality"}  # schema unchanged
    (rec,) = [r for r in caplog.records if r.name == "app.detector"]
    assert rec.levelname == "WARNING"
    msg = rec.getMessage()
    assert "DETECTOR_MAX_DET" in msg and "3" in msg and "capped" in msg
    assert str(settings.model_path) not in msg and ".png" not in msg  # no path, no photo name


def test_warns_on_raw_boxes_even_if_some_are_dropped(yolo, monkeypatch, caplog):
    """The cap applies to what predict returned: 3 raw boxes = cap, 1 dropped as zero-size -> still capped."""
    monkeypatch.setattr(settings, "detector_max_det", 3)
    yolo(FakeModel([[0, 0, 2, 2], [4, 0, 6, 2], [50, 50, 50, 60]]))
    with caplog.at_level("WARNING", logger="app.detector"):
        assert detector.detect(_png())["count"] == 2
    assert [r.levelname for r in caplog.records if r.name == "app.detector"] == ["WARNING"]


def test_no_warning_below_max_det(yolo, monkeypatch, caplog):
    monkeypatch.setattr(settings, "detector_max_det", 3)
    yolo(FakeModel(_row_of_boxes(2)))
    with caplog.at_level("WARNING", logger="app.detector"):
        assert detector.detect(_png())["count"] == 2
    assert [r for r in caplog.records if r.name == "app.detector"] == []


def test_mock_never_warns_about_max_det(monkeypatch, caplog):
    monkeypatch.setattr(settings, "detector_max_det", 1)
    with caplog.at_level("WARNING", logger="app.detector"):
        assert detector.detect(png_stack())["count"] > 1  # mock: no max_det at all
    assert [r for r in caplog.records if r.name == "app.detector"] == []
