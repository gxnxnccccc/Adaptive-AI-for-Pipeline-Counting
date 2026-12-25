"""Tests for scripts/yolo_sweep.py (plan yolo-detector Task 4) with a FAKE model: no ultralytics, no .pt."""

import csv
import types

import cv2
import numpy as np
import pytest

from app import detector
from app.config import settings
from scripts import yolo_sweep as ys

NAMES = {0: "c", 1: "circular pipe", 2: "no hole pipe", 3: "rectagular pipe"}


def _jpg(w=300, h=200, value=128) -> bytes:
    ok, buf = cv2.imencode(".jpg", np.full((h, w, 3), value, np.uint8))
    assert ok
    return buf.tobytes()


class FakeModel:
    """predict() returns fixed boxes, filtered by the conf it is called with (like YOLO)."""

    def __init__(self, boxes, confs, classes, names=NAMES):
        self.xyxy = np.array(boxes, np.float32).reshape(-1, 4)
        self.confs = np.array(confs, np.float32)
        self.classes = np.array(classes, np.float32)
        self.names = names
        self.calls = []

    def predict(self, img, **kw):
        self.calls.append(kw)
        keep = self.confs >= kw["conf"]
        boxes = types.SimpleNamespace(xyxy=self.xyxy[keep], conf=self.confs[keep], cls=self.classes[keep])
        return [types.SimpleNamespace(boxes=boxes, names=self.names)]


def _fake_model():
    # 3 pipes: conf 0.3 / 0.6 / 0.96, one "no hole pipe"
    return FakeModel(
        boxes=[[10, 10, 40, 40], [60, 10, 90, 40], [10, 60, 40, 90]],
        confs=[0.3, 0.6, 0.96],
        classes=[1, 1, 2],
    )


# --- photo listing + neutral names ------------------------------------------------


def test_list_photos_top_level_images_only_sorted_by_name(tmp_path):
    (tmp_path / "b.jpg").write_bytes(b"x")
    (tmp_path / "A.PNG").write_bytes(b"x")
    (tmp_path / "c.jpeg").write_bytes(b"x")
    (tmp_path / "notes.txt").write_text("x")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "0.jpg").write_bytes(b"x")
    assert [p.name for p in ys.list_photos(tmp_path)] == ["A.PNG", "b.jpg", "c.jpeg"]


def test_neutral_name():
    assert ys.neutral_name(1) == "photo_01"
    assert ys.neutral_name(12) == "photo_12"


# --- hand counts ----------------------------------------------------------------


PHOTOS = [ys.neutral_name(i) for i in range(1, 6)]


def test_parse_hand_header_bom_blank_lines_whitespace():
    text = "﻿photo,count\n photo_01 , 480 \n\nphoto_03,419\n"
    assert ys.parse_hand(text, PHOTOS) == {"photo_01": 480, "photo_03": 419}


def test_parse_hand_without_header():
    assert ys.parse_hand("photo_02,36\n", PHOTOS) == {"photo_02": 36}


@pytest.mark.parametrize(
    "line, fragment",
    [
        ("photo_01,abc", "row 2"),
        ("photo_01,-3", "row 2"),
        ("photo_01", "row 2"),
        ("photo_09,10", "photo_09"),
        ("photo_01,1,2", "row 2"),
    ],
)
def test_parse_hand_bad_rows_raise(line, fragment):
    with pytest.raises(ValueError, match=fragment):
        ys.parse_hand(f"photo,count\n{line}\n", PHOTOS)


def test_parse_hand_real_file_name_is_not_echoed():
    with pytest.raises(ValueError) as err:
        ys.parse_hand("photo,count\nDO123_secret.jpg,10\n", PHOTOS)
    assert "DO123" not in str(err.value)
    assert "row 2" in str(err.value)


def test_parse_hand_duplicate_photo_raises():
    with pytest.raises(ValueError, match="row 3: photo_01 given twice"):
        ys.parse_hand("photo,count\nphoto_01,10\nphoto_01,11\n", PHOTOS)


def test_parse_hand_lists_every_problem():
    with pytest.raises(ValueError) as err:
        ys.parse_hand("photo_01,x\nphoto_02,y\n", PHOTOS)
    assert "row 1" in str(err.value) and "row 2" in str(err.value)


# --- small pure helpers ------------------------------------------------------------


def test_error_pct():
    assert ys.error_pct(110, 100) == pytest.approx(10.0)
    assert ys.error_pct(90, 100) == pytest.approx(-10.0)
    assert ys.error_pct(0, 0) == 0.0
    assert ys.error_pct(5, 0) is None
    assert ys.error_pct(None, 100) is None
    assert ys.error_pct(5, None) is None


def test_cap_flag_at_90_percent_of_max_det():
    assert ys.cap_flag(900, 1000) is True
    assert ys.cap_flag(899, 1000) is False
    assert ys.cap_flag(None, 1000) is False


def test_class_counts():
    pipes = [{"label": "circular pipe"}, {"label": "circular pipe"}, {"label": "no hole pipe"}]
    assert ys.class_counts(pipes) == {"circular pipe": 2, "no hole pipe": 1}


# --- adapter path ---------------------------------------------------------------


def test_adapter_detect_uses_the_adapter_with_conf_and_agnostic(monkeypatch):
    before = settings.detector_conf
    monkeypatch.setattr(settings, "detector_imgsz", 1280)
    monkeypatch.setattr(settings, "detector_max_det", 1000)
    model = _fake_model()
    saved = detector._get_model
    run = ys.adapter_detect(model)

    on = run(_jpg(), 0.5, True)
    off = run(_jpg(), 0.25, False)

    assert on["count"] == 2 and off["count"] == 3
    assert model.calls[0]["conf"] == 0.5 and model.calls[0]["agnostic_nms"] is True
    assert model.calls[1]["conf"] == 0.25 and model.calls[1]["agnostic_nms"] is False
    assert all(c["imgsz"] == 1280 and c["max_det"] == 1000 for c in model.calls)
    assert detector._get_model is saved  # restored
    assert settings.detector_conf == before  # untouched


def test_adapter_detect_restores_on_error():
    saved = detector._get_model
    with pytest.raises(ValueError):
        ys.adapter_detect(_fake_model())(b"", 0.25, True)
    assert detector._get_model is saved


# --- one photo ------------------------------------------------------------------


def test_sweep_photo_counts_classes_max_conf_and_warm_median():
    run = ys.adapter_detect(_fake_model())
    ticks = iter([0.0, 1.0, 10.0, 13.0, 20.0, 22.0])  # durations 1, 3, 2 -> median 2
    calls = []

    def detect_fn(data, conf, agnostic):
        calls.append((conf, agnostic))
        return run(data, conf, agnostic)

    rec = ys.sweep_photo(_jpg(320, 240), detect_fn, clock=lambda: next(ticks))

    assert rec["width"] == 320 and rec["height"] == 240
    assert rec["counts"] == {0.25: 3, 0.5: 2, 0.75: 1, 0.95: 1}
    assert rec["counts_agnostic_off"] == {0.25: 3, 0.95: 1}
    assert rec["classes"] == {"circular pipe": 2, "no hole pipe": 1}
    assert rec["max_conf"] == pytest.approx(0.96)
    assert rec["warm_s"] == pytest.approx(2.0)
    assert len(rec["pipes"]) == 3  # conf 0.25 boxes, adapter order
    assert calls[:3] == [(0.25, True)] * 3
    assert (0.95, False) in calls and (0.25, False) in calls


def test_sweep_photo_no_pipes():
    run = ys.adapter_detect(FakeModel(boxes=[], confs=[], classes=[]))
    rec = ys.sweep_photo(_jpg(), run)
    assert rec["counts"][0.25] == 0
    assert rec["max_conf"] is None
    assert rec["classes"] == {}


# --- markdown -------------------------------------------------------------------


def _rec(name, count, **extra):
    rec = {
        "photo": name,
        "width": 1108,
        "height": 1477,
        "counts": {0.25: count, 0.5: count, 0.75: count - 1, 0.95: 0},
        "counts_agnostic_off": {0.25: count + 2, 0.95: 0},
        "classes": {"circular pipe": count},
        "max_conf": 0.88,
        "warm_s": 0.33,
        "error": None,
    }
    rec.update(extra)
    return rec


META = {"note": "test photos", "date": "2026-12-11", "sha16": "6cca917f693ff9e9", "imgsz": 1280, "max_det": 1000}


def test_markdown_without_hand_counts():
    md = ys.render_md([_rec("photo_01", 481), _rec("photo_02", 36)], {}, {**META, "load_s": 2.5, "first_s": 1.2})
    assert "test photos" in md and "2026-12-11" in md and "6cca917f693ff9e9" in md and "1280" in md
    assert "| photo_01 | 1108x1477 | 481 |" in md
    assert "| photo_02 | 1108x1477 | 36 |" in md
    assert "Err %" not in md  # no error columns without hand counts (How to read says "Err +0.0")
    assert "Mean abs error" not in md
    assert "How to read" in md
    assert "A matching count (Err +0.0) does not prove every box is right" in md
    assert "extra boxes and missed pipes can cancel out" in md and "Only the annotated images show that." in md
    assert "2.50" in md and "1.20" in md  # load + first detect seconds


def test_markdown_with_hand_counts_error_and_totals():
    md = ys.render_md([_rec("photo_01", 110), _rec("photo_02", 45)], {"photo_01": 100}, META)
    row1 = next(line for line in md.splitlines() if line.startswith("| photo_01"))
    row2 = next(line for line in md.splitlines() if line.startswith("| photo_02"))
    assert "| 100 |" in row1 and "+10.0" in row1
    assert row2.count("| - |") >= 1  # no hand count
    assert "| Mean abs error % (1 photos with hand count) |" in md
    total = next(line for line in md.splitlines() if "Total" in line and line.startswith("|"))
    assert "110" in total and "100" in total
    assert total.startswith("| Total (1 photos with hand count) |")


def test_markdown_mean_abs_error_is_a_number():
    # +10 % and -10 % at 0.25/0.50; +9 / -11 at 0.75; -100 / -100 at 0.95 -> MAE 10, 10, 10, 100
    md = ys.render_md([_rec("photo_01", 110), _rec("photo_02", 90)], {"photo_01": 100, "photo_02": 100}, META)
    row = next(line for line in md.splitlines() if line.startswith("| Mean abs error % (2 photos with hand count) |"))
    cells = [c.strip() for c in row.strip("|").split("|")]
    assert cells[-5:-1] == ["10.0", "10.0", "10.0", "100.0"]


def test_markdown_flags_cap_and_errors():
    md = ys.render_md(
        [_rec("photo_01", 950), {"photo": "photo_02", "error": "cannot decode image"}],
        {},
        META,
    )
    assert "photo_01" in md and "max_det" in md
    row1 = next(line for line in md.splitlines() if line.startswith("| photo_01"))
    assert "CAP" in row1
    row2 = next(line for line in md.splitlines() if line.startswith("| photo_02"))
    assert "error" in row2


# --- annotated image ------------------------------------------------------------


def test_annotate_caps_long_side_and_draws():
    img = np.full((3000, 4000, 3), 100, np.uint8)
    pipes = [{"box": [100, 100, 200, 200]}, {"box": [1000, 1000, 200, 200]}]
    out = ys.annotate(img, pipes, "photo_01")
    assert max(out.shape[:2]) == 2000 and out.shape[:2] == (1500, 2000)
    assert not np.all(out == 100)  # boxes / numbers / legend drawn
    assert img.max() == 100  # input untouched


def test_annotate_never_upscales():
    out = ys.annotate(np.full((200, 300, 3), 100, np.uint8), [], "photo_01")
    assert out.shape[:2] == (200, 300)


# --- command --------------------------------------------------------------------


@pytest.fixture
def folder(tmp_path):
    d = tmp_path / "in"
    d.mkdir()
    (d / "DO999_real_b.jpg").write_bytes(_jpg(320, 240))
    (d / "DO999_real_a.jpg").write_bytes(_jpg(300, 200))
    (d / "broken.jpg").write_bytes(b"not an image")
    (d / "sub").mkdir()
    (d / "sub" / "x.jpg").write_bytes(_jpg())
    return d


@pytest.fixture
def fake_load(monkeypatch, tmp_path):
    weights = tmp_path / "w.pt"
    weights.write_bytes(b"weights")
    monkeypatch.setattr(settings, "model_path", weights)
    loaded = []

    def load():
        loaded.append(1)
        return _fake_model(), 0.5

    load.loaded = loaded
    return load


def test_main_writes_csv_md_images_with_neutral_names(folder, tmp_path, fake_load):
    out, images = tmp_path / "out", tmp_path / "img"
    code = ys.main(
        ["--dir", str(folder), "--note", "n1", "--out", str(out), "--images", str(images)], load=fake_load
    )
    assert code == 0
    md = (out / "yolo-conf.md").read_text(encoding="utf-8")
    text = md + (out / "yolo-conf.csv").read_text(encoding="utf-8")
    assert "DO999" not in text and "broken" not in text and str(folder) not in text
    # sorted by name: broken.jpg = photo_01 (error), real_a = photo_02, real_b = photo_03
    assert "| photo_02 | 300x200 | 3 |" in md
    assert "| photo_03 | 320x240 | 3 |" in md
    assert "error" in next(line for line in md.splitlines() if line.startswith("| photo_01"))
    with open(out / "yolo-conf.csv", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert [r["photo"] for r in rows] == ["photo_01", "photo_02", "photo_03"]
    assert rows[1]["count_conf025"] == "3" and rows[1]["count_conf075"] == "1"
    assert rows[1]["count_conf025_agnostic_off"] == "3"
    assert rows[1]["class_circular_pipe"] == "2" and rows[1]["class_no_hole_pipe"] == "1"
    assert rows[1]["note"] == "n1"
    assert sorted(p.name for p in images.iterdir()) == ["photo_02_conf025.jpg", "photo_03_conf025.jpg"]
    assert hashlib_prefix(settings.model_path) in md


def hashlib_prefix(path):
    import hashlib

    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def test_main_with_hand_counts(folder, tmp_path, fake_load):
    hand = tmp_path / "hand.csv"
    hand.write_text("photo,count\nphoto_02,4\n", encoding="utf-8")
    out = tmp_path / "out"
    assert ys.main(["--dir", str(folder), "--note", "n", "--out", str(out), "--hand", str(hand)], load=fake_load) == 0
    md = (out / "yolo-conf.md").read_text(encoding="utf-8")
    assert "-25.0" in next(line for line in md.splitlines() if line.startswith("| photo_02"))
    assert "Mean abs error" in md


def test_main_bad_hand_csv_stops_before_loading_the_model(folder, tmp_path, fake_load):
    hand = tmp_path / "hand.csv"
    hand.write_text("photo,count\nphoto_07,4\n", encoding="utf-8")
    out = tmp_path / "out"
    assert ys.main(["--dir", str(folder), "--note", "n", "--out", str(out), "--hand", str(hand)], load=fake_load) == 1
    assert not fake_load.loaded and not out.exists()


def test_main_missing_or_empty_folder(tmp_path, fake_load):
    out = tmp_path / "out"
    assert ys.main(["--dir", str(tmp_path / "nope"), "--note", "n", "--out", str(out)], load=fake_load) == 1
    empty = tmp_path / "empty"
    empty.mkdir()
    assert ys.main(["--dir", str(empty), "--note", "n", "--out", str(out)], load=fake_load) == 1
    assert not fake_load.loaded and not out.exists()


def test_main_unreadable_photo_gets_error_row_and_no_path(folder, tmp_path, fake_load, monkeypatch, capsys):
    real_read = ys.Path.read_bytes

    def read_bytes(self):
        if self.name == "DO999_real_a.jpg":
            raise PermissionError(13, "Permission denied", str(self))
        return real_read(self)

    monkeypatch.setattr(ys.Path, "read_bytes", read_bytes)
    out = tmp_path / "out"
    assert ys.main(["--dir", str(folder), "--note", "n", "--out", str(out)], load=fake_load) == 0
    md = (out / "yolo-conf.md").read_text(encoding="utf-8")
    text = md + (out / "yolo-conf.csv").read_text(encoding="utf-8")
    printed = capsys.readouterr()
    for blob in (text, printed.out + printed.err):
        assert "DO999" not in blob and str(folder) not in blob and "Traceback" not in blob
    assert "error" in next(line for line in md.splitlines() if line.startswith("| photo_02"))
    assert "| photo_03 | 320x240 | 3 |" in md


@pytest.mark.parametrize("use_real_loader", [True, False])
def test_main_model_not_loadable_exits_short_without_path(folder, tmp_path, monkeypatch, capsys, use_real_loader):
    secret = tmp_path / "DO999_secret_weights.pt"  # does not exist
    monkeypatch.setattr(settings, "model_path", secret)
    monkeypatch.setattr(detector, "_model", None)

    def broken_load():
        raise RuntimeError(f"cannot open {secret}")

    load = ys.load_model if use_real_loader else broken_load
    out = tmp_path / "out"
    assert ys.main(["--dir", str(folder), "--note", "n", "--out", str(out)], load=load) != 0
    printed = capsys.readouterr()
    blob = printed.out + printed.err
    assert "model file not found or not loadable, check MODEL_PATH and api/requirements-model.txt" in printed.err
    assert "DO999" not in blob and str(tmp_path) not in blob and "Traceback" not in blob
    assert not out.exists()


def test_main_requires_dir_note_out():
    with pytest.raises(SystemExit) as err:
        ys.main(["--dir", "x"])
    assert err.value.code == 2


def test_module_does_not_import_ultralytics():
    import sys

    assert "ultralytics" not in sys.modules  # nothing above (imports + fake runs) pulled it in
