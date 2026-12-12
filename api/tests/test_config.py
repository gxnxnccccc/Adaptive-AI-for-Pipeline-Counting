import pytest
from pydantic import ValidationError

from app.config import API_DIR, Settings

DETECTOR_ENV = ("DETECTOR", "MODEL_PATH", "DETECTOR_CONF", "DETECTOR_IMGSZ", "DETECTOR_MAX_DET")


@pytest.fixture
def clean_env(monkeypatch):
    for name in DETECTOR_ENV:
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_detector_defaults(clean_env):
    s = Settings(_env_file=None)
    assert s.detector == "mock"
    assert s.model_path == (API_DIR / ".." / "models" / "best.pt").resolve()
    assert s.detector_conf == 0.25  # provisional (Tang 2026-12-10): 0.95 gave count 0 on real photos
    assert s.detector_imgsz == 1280  # Tang 2026-12-11: 640 missed ~200 pipes on the biggest sample
    assert s.detector_max_det == 2000


def test_detector_from_env(clean_env):
    clean_env.setenv("DETECTOR", "yolo")
    clean_env.setenv("MODEL_PATH", "C:/somewhere/best.pt")
    s = Settings(_env_file=None)
    assert s.detector == "yolo"
    assert s.model_path.name == "best.pt"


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
