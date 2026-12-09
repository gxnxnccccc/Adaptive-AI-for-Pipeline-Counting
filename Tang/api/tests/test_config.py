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
    assert s.detector_conf == 0.95
    assert s.detector_imgsz == 640
    assert s.detector_max_det == 1000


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


def test_tests_are_pinned_to_mock():
    from app.config import settings

    assert settings.detector == "mock"
