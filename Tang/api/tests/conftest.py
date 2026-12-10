import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app.repo import InMemoryRepo, get_repo


@pytest.fixture(autouse=True)
def mock_detector(monkeypatch):
    """Every test runs on the mock detector, even if DETECTOR=yolo is set in the shell."""
    monkeypatch.setattr(settings, "detector", "mock")


@pytest.fixture(autouse=True)
def original_store_for_image_storage(request, monkeypatch):
    """test_image_storage.py predates server re-encode (m5-close Task 4) and checks stored == uploaded bytes:
    pin STORE_FORMAT=original there so it stays unchanged. Re-encode is covered by test_store_compression.py."""
    if request.module.__name__.endswith("test_image_storage"):
        monkeypatch.setattr(settings, "store_format", "original")


@pytest.fixture
def repo():
    """Every test gets a fresh in-memory DB; nothing talks to Supabase."""
    fake = InMemoryRepo()
    app.dependency_overrides[get_repo] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_repo, None)


@pytest.fixture
def client(repo):
    return TestClient(app)


def png_stack(n=4) -> bytes:
    """n x n light circles on a dark background."""
    img = np.full((300, 300, 3), 60, np.uint8)
    for i in range(n):
        for j in range(n):
            cv2.circle(img, (40 + i * 60, 40 + j * 60), 25, (200, 200, 200), -1)
    ok, buf = cv2.imencode(".png", img)
    assert ok
    return buf.tobytes()


def files(*items):
    return [("images", (name, data, ctype)) for name, data, ctype in items]
