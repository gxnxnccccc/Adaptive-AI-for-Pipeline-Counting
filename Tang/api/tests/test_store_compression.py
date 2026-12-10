"""Stored photos are re-encoded by STORE_FORMAT / STORE_QUALITY (plan m5-close, Task 4).

The detector still runs on the RECEIVED bytes; only the stored object changes. SupabaseRepo runs on
FakeDB + FakeStorage (no network), the memory repo on the `repo`/`client` fixtures. Generated images only.
"""

import cv2
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app import detector
from app.config import Settings, settings
from app.main import app
from app.repo import InMemoryRepo, SupabaseRepo, get_repo
from tests.conftest import files, png_stack
from tests.test_confirm_robust import FakeDB
from tests.test_image_storage import FakeStorage
from tests.test_store_codec import _noisy

STORED = {"jpeg": ("jpg", "image/jpeg"), "webp": ("webp", "image/webp")}


@pytest.fixture(scope="module")
def big_jpeg() -> bytes:
    """Noisy 1600x1200 JPEG q95: a JPEG/WebP 80 re-encode is clearly smaller."""
    ok, buf = cv2.imencode(".jpg", _noisy(1600, 1200, seed=3), [cv2.IMWRITE_JPEG_QUALITY, 95])
    assert ok
    return buf.tobytes()


@pytest.fixture(scope="module")
def small_jpeg() -> bytes:
    """JPEG q10: a re-encode at 80 is bigger -> keep rule."""
    ok, buf = cv2.imencode(".jpg", _noisy(300, 300, seed=4), [cv2.IMWRITE_JPEG_QUALITY, 10])
    assert ok
    return buf.tobytes()


@pytest.fixture
def store(monkeypatch):
    """store(fmt, quality=80): pin the storage settings for one test (ignores any STORE_* in .env)."""

    def set_(fmt, quality=80):
        monkeypatch.setattr(settings, "store_format", fmt)
        monkeypatch.setattr(settings, "store_quality", quality)

    return set_


@pytest.fixture
def fake():
    db = FakeDB()
    db.storage = FakeStorage()
    srepo = SupabaseRepo("https://x.supabase.co", "sb_secret_test")
    srepo.__dict__["_db"] = db  # fills the cached_property, no network
    app.dependency_overrides[get_repo] = lambda: srepo
    yield db
    app.dependency_overrides.pop(get_repo, None)


def _post(data: bytes, name="a.jpg", ctype="image/jpeg") -> dict:
    r = TestClient(app).post("/api/counts", files=files((name, data, ctype)))
    assert r.status_code == 200, r.text
    return r.json()


def _supabase_stored(db, data, **kw) -> tuple[dict, bytes, dict, dict]:
    """-> (images row, stored bytes, upload options, response image)."""
    body = _post(data, **kw)
    (row,) = [i for i in db.tables["images"] if i["batch_id"] == body["batch_id"]]
    stored, opts = db.storage.objects[row["storage_path"]]
    return row, stored, opts, body["images"][0]


def _memory_stored(mem: InMemoryRepo, data, **kw) -> tuple[dict, bytes, str, dict]:
    """-> (images row, stored bytes, content type, response image)."""
    body = _post(data, **kw)
    (row,) = [i for i in mem.images if i["batch_id"] == body["batch_id"]]
    stored, ctype = mem.files[row["storage_path"]]
    return row, stored, ctype, body["images"][0]


# ---- config ----


def test_default_is_jpeg_80(monkeypatch):
    monkeypatch.delenv("STORE_FORMAT", raising=False)
    monkeypatch.delenv("STORE_QUALITY", raising=False)
    s = Settings(_env_file=None)
    assert s.store_format == "jpeg" and s.store_quality == 80


def test_store_settings_from_env(monkeypatch):
    monkeypatch.setenv("STORE_FORMAT", "webp")
    monkeypatch.setenv("STORE_QUALITY", "70")
    s = Settings(_env_file=None)
    assert s.store_format == "webp" and s.store_quality == 70


@pytest.mark.parametrize("name,value", [("STORE_QUALITY", "0"), ("STORE_QUALITY", "101"), ("STORE_FORMAT", "avif")])
def test_invalid_store_settings_rejected(monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(ValidationError, match=name.lower()):
        Settings(_env_file=None)


# ---- big JPEG gets smaller (both repos) ----


@pytest.mark.parametrize("fmt", ["jpeg", "webp"])
def test_supabase_stores_smaller_object(fake, store, big_jpeg, fmt):
    store(fmt)
    row, stored, opts, img = _supabase_stored(fake, big_jpeg)
    ext, ctype = STORED[fmt]
    assert row["storage_path"].endswith(f"/{row['id']}.{ext}")
    assert opts == {"content-type": ctype, "upsert": "false"}
    assert row["stored_bytes"] == len(stored) < row["original_bytes"] == len(big_jpeg) == img["original_bytes"]


@pytest.mark.parametrize("fmt", ["jpeg", "webp"])
def test_memory_stores_smaller_object(client, repo, store, big_jpeg, fmt):
    store(fmt)
    row, stored, ctype, _ = _memory_stored(repo, big_jpeg)
    ext, want_ctype = STORED[fmt]
    assert row["storage_path"].endswith(f".{ext}") and ctype == want_ctype
    assert row["stored_bytes"] == len(stored) < row["original_bytes"] == len(big_jpeg)


@pytest.mark.parametrize("fmt", ["jpeg", "webp"])
def test_supabase_and_memory_store_identical_bytes(fake, store, big_jpeg, fmt):
    store(fmt)
    _, s_bytes, opts, _ = _supabase_stored(fake, big_jpeg)
    mem = InMemoryRepo()
    app.dependency_overrides[get_repo] = lambda: mem  # `fake` removes the override on teardown
    _, m_bytes, m_ctype, _ = _memory_stored(mem, big_jpeg)
    assert s_bytes == m_bytes and len(s_bytes) < len(big_jpeg)
    assert opts["content-type"] == m_ctype


# ---- keep rule + original ----


def test_keep_rule_stores_upload_unchanged(fake, store, small_jpeg):
    store("jpeg")
    row, stored, opts, _ = _supabase_stored(fake, small_jpeg)
    assert stored == small_jpeg and row["stored_bytes"] == row["original_bytes"] == len(small_jpeg)
    assert row["storage_path"].endswith(".jpg") and opts["content-type"] == "image/jpeg"


@pytest.mark.parametrize(
    "make,name,ext,ctype",
    [(png_stack, "a.png", "png", "image/png"), (None, "a.jpg", "jpg", "image/jpeg")],
    ids=["png", "big-jpeg"],
)
def test_original_stores_upload_unchanged(fake, store, big_jpeg, make, name, ext, ctype):
    store("original")
    data = make() if make else big_jpeg
    row, stored, opts, _ = _supabase_stored(fake, data, name=name, ctype=ctype)
    assert stored == data and row["stored_bytes"] == row["original_bytes"] == len(data)
    assert row["storage_path"].endswith(f".{ext}") and opts["content-type"] == ctype


# ---- detector sees the received bytes, count unchanged ----


@pytest.mark.parametrize("fmt", ["jpeg", "webp"])
def test_detector_gets_received_bytes_and_count_unchanged(fake, store, monkeypatch, big_jpeg, fmt):
    real, seen = detector.detect, []
    monkeypatch.setattr(detector, "detect", lambda data: seen.append(data) or real(data))
    expected = real(big_jpeg)["count"]

    store(fmt)
    row, stored, _, img = _supabase_stored(fake, big_jpeg)
    assert seen == [big_jpeg] and stored != big_jpeg
    assert img["count"] == row["model_count"] == expected

    store("original")
    row2, _, _, img2 = _supabase_stored(fake, big_jpeg)
    assert img2["count"] == row2["model_count"] == expected


# ---- reviewer note (c): undecodable bytes with image magic ----

JUNK = {"jpg": b"\xff\xd8\xff" + b"not really a jpeg" * 20, "png": b"\x89PNG\r\n\x1a\n" + b"broken" * 20}


def _junk_images(data: bytes) -> list[dict]:
    """Repo-level image dict (the route never passes bytes the detector rejected)."""
    return [{"data": data, "position": 1, "filename": "x", "original_bytes": len(data), "model_count": 0,
             "mean_confidence": None, "crop_box": None, "brightness": None, "error": None, "pipes": []}]


@pytest.mark.parametrize("kind", ["jpg", "png"])
@pytest.mark.parametrize("fmt", ["jpeg", "webp"])
def test_undecodable_with_magic_not_stored_when_reencoding(fake, store, kind, fmt):
    store(fmt)
    mem = InMemoryRepo()
    mem.create_batch("op", _junk_images(JUNK[kind]))
    assert mem.files == {} and mem.images[0]["storage_path"] is None and mem.images[0]["stored_bytes"] is None
    srepo = app.dependency_overrides[get_repo]()
    srepo.create_batch("op", _junk_images(JUNK[kind]))
    assert fake.storage.objects == {} and fake.tables["images"][0]["storage_path"] is None


@pytest.mark.parametrize("kind", ["jpg", "png"])
def test_undecodable_with_magic_stored_under_original(store, kind):
    store("original")
    mem = InMemoryRepo()
    mem.create_batch("op", _junk_images(JUNK[kind]))
    (row,) = mem.images
    assert row["storage_path"].endswith(f".{kind}") and mem.files[row["storage_path"]][0] == JUNK[kind]
