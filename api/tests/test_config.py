import pytest
from pydantic import ValidationError

from app.config import API_DIR, Settings

DETECTOR_ENV = ("DETECTOR", "MODEL_PATH", "MODEL_NAME", "DETECTOR_CONF", "DETECTOR_IMGSZ", "DETECTOR_MAX_DET")


@pytest.fixture
def clean_env(monkeypatch):
    for name in DETECTOR_ENV:
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_detector_defaults(clean_env):
    s = Settings(_env_file=None)
    assert s.detector == "mock"
    assert s.model_path == (API_DIR / ".." / "models" / "best.pt").resolve()
    assert s.detector_conf == 0.45  # ml/count_eval.py on valid, YOLO26s 2026-12-12
    assert s.detector_imgsz == 1280  # Tang 2026-12-11: 640 missed ~200 pipes on the biggest sample
    assert s.detector_max_det == 2000


def test_detector_from_env(clean_env):
    clean_env.setenv("DETECTOR", "yolo")
    clean_env.setenv("MODEL_PATH", "C:/somewhere/best.pt")
    s = Settings(_env_file=None)
    assert s.detector == "yolo"
    assert s.model_path.name == "best.pt"


def _slot(clean_env, tmp_path, text: str):
    (tmp_path / "best.json").write_bytes(text.encode("utf-8"))
    clean_env.setenv("DETECTOR", "yolo")
    clean_env.setenv("MODEL_PATH", str(tmp_path / "best.pt"))


def test_model_settings_file_is_used(clean_env, tmp_path):
    _slot(clean_env, tmp_path, '\ufeff{"name": "yolo11s-1280", "conf": 0.3, "imgsz": 960}')  # with a Windows BOM
    s = Settings(_env_file=None)
    assert (s.model_name, s.detector_conf, s.detector_imgsz) == ("yolo11s-1280", 0.3, 960)


def test_env_wins_over_the_model_settings_file(clean_env, tmp_path):
    _slot(clean_env, tmp_path, '{"name": "a", "conf": 0.3, "imgsz": 960}')
    clean_env.setenv("DETECTOR_CONF", "0.6")
    s = Settings(_env_file=None)
    assert (s.detector_conf, s.detector_imgsz) == (0.6, 960)


def test_mock_ignores_the_model_settings_file(clean_env, tmp_path):
    _slot(clean_env, tmp_path, "not json")
    clean_env.setenv("DETECTOR", "mock")
    assert Settings(_env_file=None).detector_conf == 0.45


@pytest.mark.parametrize(
    "text", ["not json", "[]", '{"name": "a", "imgsz": 960}', '{"name": "a", "conf": 30, "imgsz": 960}']
)
def test_bad_model_settings_file_rejected(clean_env, tmp_path, text):
    _slot(clean_env, tmp_path, text)
    with pytest.raises(ValidationError, match="best.json|detector_conf"):
        Settings(_env_file=None)


def test_invalid_detector_rejected(clean_env):
    clean_env.setenv("DETECTOR", "gpu")
    with pytest.raises(ValidationError, match="detector"):
        Settings(_env_file=None)


@pytest.mark.parametrize("value", ["-0.01", "1.01", "95"])
def test_detector_conf_outside_0_1_rejected(clean_env, value):
    clean_env.setenv("DETECTOR_CONF", value)
    with pytest.raises(ValidationError, match="detector_conf"):
        Settings(_env_file=None)


@pytest.mark.parametrize(("value", "expected"), [("0", 0.0), ("0.5", 0.5), ("1", 1.0)])
def test_detector_conf_from_env(clean_env, value, expected):
    clean_env.setenv("DETECTOR_CONF", value)
    assert Settings(_env_file=None).detector_conf == expected


@pytest.mark.parametrize("value", ["640", "1280"])
def test_detector_imgsz_from_env(clean_env, value):
    clean_env.setenv("DETECTOR_IMGSZ", value)
    assert Settings(_env_file=None).detector_imgsz == int(value)


@pytest.mark.parametrize(
    ("value", "match"),
    [("100", "detector_imgsz"), ("4096", "detector_imgsz"), ("1000", "multiple of 32")],  # small, big, stride
)
def test_detector_imgsz_invalid_rejected(clean_env, value, match):
    clean_env.setenv("DETECTOR_IMGSZ", value)
    with pytest.raises(ValidationError, match=match):
        Settings(_env_file=None)


def test_tests_are_pinned_to_mock():
    from app.config import settings

    assert settings.detector == "mock"
