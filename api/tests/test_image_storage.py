"""Image storage (plan image-storage, tasks 3-4): photos go to the private bucket, rows keep the path,
GET /api/counts/{id}/images returns short-lived URLs.

SupabaseRepo runs against FakeDB (PostgREST stand-in from test_confirm_robust) with a FakeStorage
attached as `.storage`, so nothing touches the network.
"""

import base64
import uuid
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app import repo as repo_mod
from app.config import settings
from app.main import app
from app.repo import InMemoryRepo, SupabaseRepo, _ext, _reason, get_repo
from tests.conftest import files, png_stack
from tests.test_confirm_robust import FakeDB


class FakeStorageError(Exception):
    def __init__(self, message):
        super().__init__(message)
        self.message = message


class FakeBucket:
    def __init__(self, storage, name):
        self.storage, self.name = storage, name

    def upload(self, path, file, file_options=None):
        opts = dict(file_options or {})
        self.storage.calls.append(("upload", self.name, path))
        if self.storage.fail(path):
            raise FakeStorageError("injected upload failure")
        if path in self.storage.objects and opts.get("upsert") != "true":
            raise FakeStorageError("The resource already exists")
        self.storage.objects[path] = (file, opts)
        return SimpleNamespace(path=path, full_path=f"{self.name}/{path}")

    def remove(self, paths):
        self.storage.calls.append(("remove", self.name, list(paths)))
        if self.storage.fail_remove:
            raise FakeStorageError("injected remove failure")
        return [{"name": p} for p in paths if self.storage.objects.pop(p, None) is not None]

    def create_signed_urls(self, paths, expires_in, options=None):
        self.storage.calls.append(("sign", self.name, list(paths), expires_in))
        if self.storage.fail_sign:
            raise FakeStorageError("injected sign failure")
        items = []
        for p in paths:
            ok = p in self.storage.objects
            url = f"https://fake.storage/{self.name}/{p}?token=t&expires={expires_in}" if ok else None
            items.append({"path": p, self.storage.sign_key: url, "error": None if ok else "Object not found"})
        return self.storage.sign_reply(items)


class FakeStorage:
    """Stand-in for `client.storage`: `from_(bucket)` -> FakeBucket.
    fail(path) -> True makes that upload raise; fail_remove / fail_sign make remove() / create_signed_urls() raise.
    sign_key = the signed URL key name (storage3 versions differ); sign_reply(items) can edit the reply."""

    def __init__(self):
        self.objects: dict[str, tuple[bytes, dict]] = {}
        self.calls: list[tuple] = []
        self.fail = lambda path: False
        self.fail_remove = False
        self.fail_sign = False
        self.sign_key = "signedURL"
        self.sign_reply = lambda items: items

    def from_(self, bucket):
        return FakeBucket(self, bucket)


@pytest.fixture
def fake():
    db = FakeDB()
    db.storage = FakeStorage()
    repo = SupabaseRepo("https://x.supabase.co", "sb_secret_test")
    repo.__dict__["_db"] = db  # fills the cached_property, no network
    app.dependency_overrides[get_repo] = lambda: repo
    yield db
    app.dependency_overrides.pop(get_repo, None)


@pytest.fixture
def sclient(fake):
    return TestClient(app)


def jpg_stack() -> bytes:
    img = np.full((300, 300, 3), 60, np.uint8)
    for i in range(4):
        for j in range(4):
            cv2.circle(img, (40 + i * 60, 40 + j * 60), 25, (200, 200, 200), -1)
    ok, buf = cv2.imencode(".jpg", img)
    assert ok
    return buf.tobytes()


def _rows(db, batch_id):
    return sorted((i for i in db.tables["images"] if i["batch_id"] == batch_id), key=lambda i: i["position"])


def _uploads(db):
    return [c for c in db.storage.calls if c[0] == "upload"]


# ---- magic bytes ----


@pytest.mark.parametrize(
    "data,expected",
    [
        (png_stack(), "png"),
        (jpg_stack(), "jpg"),
        (b"RIFF\x24\x00\x00\x00WEBPVP8 ", "webp"),
        (b"GIF89a....", None),
        (b"hello", None),
        (b"", None),
    ],
    ids=["png", "jpg", "webp", "gif", "text", "empty"],
)
def test_ext_from_magic_bytes(data, expected):
    assert _ext(data) == expected


# ---- (a) a good photo is stored at batches/<batch_id>/<images.id>.<ext> ----


@pytest.mark.parametrize(
    "name,make,ext,ctype",
    [("a.png", png_stack, "png", "image/png"), ("a.jpg", jpg_stack, "jpg", "image/jpeg")],
    ids=["png", "jpeg"],
)
def test_good_image_is_stored_at_its_row_path(sclient, fake, name, make, ext, ctype):
    data = make()
    r = sclient.post("/api/counts", files=files((name, data, ctype)))
    assert r.status_code == 200, r.text
    bid = r.json()["batch_id"]
    (row,) = _rows(fake, bid)
    path = f"batches/{bid}/{row['id']}.{ext}"
    assert row["storage_path"] == path and row["stored_bytes"] == len(data)
    assert list(fake.storage.objects) == [path]
    stored, opts = fake.storage.objects[path]
    assert stored == data
    assert opts == {"content-type": ctype, "upsert": "false"}
    assert {c[1] for c in fake.storage.calls} == {settings.supabase_bucket}  # always the private bucket


# ---- (b) unreadable or oversize photos are never uploaded ----


def test_error_images_are_not_uploaded(sclient, fake, monkeypatch):
    good = png_stack()
    big = png_stack(5)
    assert len(big) > len(good)
    monkeypatch.setattr(settings, "max_file_bytes", len(good))  # `big` is now oversize
    r = sclient.post(
        "/api/counts",
        files=files(("ok.png", good, "image/png"), ("x.txt", b"not an image", "text/plain"), ("big.png", big, "image/png")),
    )
    assert r.status_code == 200, r.text
    ok, junk, oversize = _rows(fake, r.json()["batch_id"])
    assert ok["storage_path"] is not None and ok["error"] is None
    for row in (junk, oversize):
        assert row["error"] and row["storage_path"] is None and row["stored_bytes"] is None
    assert [c[2] for c in _uploads(fake)] == [ok["storage_path"]]  # only one upload was even attempted


# ---- (c) a failed upload keeps the row and the count, still 200 ----


def test_one_failed_upload_keeps_row_and_count(sclient, fake):
    attempts = []
    fake.storage.fail = lambda path: attempts.append(path) or len(attempts) == 2  # the 2nd upload fails
    r = sclient.post("/api/counts", files=files(*[(f"{n}.png", png_stack(), "image/png") for n in (1, 2, 3)]))
    assert r.status_code == 200, r.text
    body = r.json()
    rows = _rows(fake, body["batch_id"])
    assert len(rows) == 3
    assert rows[1]["storage_path"] is None and rows[1]["stored_bytes"] is None
    assert rows[1]["error"] is None  # error = detection failed; this photo was counted fine
    assert rows[0]["storage_path"] in fake.storage.objects and rows[2]["storage_path"] in fake.storage.objects
    assert len(fake.storage.objects) == 2
    counts = [i["count"] for i in body["images"]]
    assert all(i["error"] is None for i in body["images"]) and counts[0] == counts[1] == counts[2] > 0
    assert [row["model_count"] for row in rows] == counts
    assert fake.tables["batches"][0]["model_total"] == sum(counts)


# ---- (d) a failed row insert removes the uploads and rolls back the batch ----


@pytest.mark.parametrize(
    "fail_on",
    [
        lambda q: q.table == "batches" and q.op == "insert",
        lambda q: q.table == "images" and q.op == "insert",
        lambda q: q.table == "pipes" and q.op == "insert",
    ],
    ids=["batches-insert", "images-insert", "pipes-insert"],
)
def test_insert_failure_removes_uploads_and_rolls_back(sclient, fake, fail_on):
    fake.fail = fail_on
    r = sclient.post("/api/counts", files=files(("a.png", png_stack(), "image/png"), ("b.jpg", jpg_stack(), "image/jpeg")))
    assert r.status_code == 503
    uploaded = [c[2] for c in _uploads(fake)]
    assert len(uploaded) == 2
    assert fake.storage.objects == {}
    assert ("remove", settings.supabase_bucket, uploaded) in fake.storage.calls
    assert fake.tables["batches"] == []


def test_remove_failure_still_returns_the_original_503(sclient, fake):
    fake.fail = lambda q: q.table == "images" and q.op == "insert"
    fake.storage.fail_remove = True
    r = sclient.post("/api/counts", files=files(("a.png", png_stack(), "image/png")))
    assert r.status_code == 503
    assert r.json()["detail"].startswith("database error")
    assert fake.tables["batches"] == []


# ---- (e) memory mode keeps the bytes in RAM ----


def test_memory_repo_stores_bytes(client, repo):
    data = png_stack()
    r = client.post("/api/counts", files=files(("a.png", data, "image/png"), ("x.txt", b"hello", "text/plain")))
    assert r.status_code == 200, r.text
    bid = r.json()["batch_id"]
    good, junk = sorted((i for i in repo.images if i["batch_id"] == bid), key=lambda i: i["position"])
    assert good["storage_path"] == f"batches/{bid}/{good['id']}.png" and good["stored_bytes"] == len(data)
    assert repo.files == {good["storage_path"]: (data, "image/png")}
    assert junk["storage_path"] is None and junk["stored_bytes"] is None


def test_demo_memory_mode_stores_bytes(monkeypatch):
    monkeypatch.setattr(settings, "supabase_url", "")
    monkeypatch.setattr(settings, "supabase_secret_key", "")
    monkeypatch.setattr(settings, "demo_memory", True)
    monkeypatch.setattr(repo_mod, "_demo_repo", None)
    data = jpg_stack()
    r = TestClient(app).post("/api/counts", files=files(("a.jpg", data, "image/jpeg")))
    assert r.status_code == 200, r.text
    demo = repo_mod._demo_repo
    (row,) = demo.images
    assert row["storage_path"] == f"batches/{r.json()['batch_id']}/{row['id']}.jpg"
    assert demo.files[row["storage_path"]] == (data, "image/jpeg")


# ---- (f) the bytes never reach a DB column or the response ----


def test_no_data_key_in_any_row_or_response(sclient, fake):
    up = files(("a.png", png_stack(), "image/png"), ("x.txt", b"hello", "text/plain"))
    r = sclient.post("/api/counts", files=up)
    assert r.status_code == 200, r.text
    inserted = [row for op, table, rows, _ in fake.writes if op == "insert" and table == "images" for row in rows]
    assert len(inserted) == 2
    for row in inserted + fake.tables["images"]:
        assert "data" not in row and "pipes" not in row
        assert {"storage_path", "stored_bytes"} <= row.keys()  # same keys on every row (PostgREST bulk insert)
    for img in r.json()["images"]:  # upload response shape unchanged
        assert set(img) == {"image_id", "filename", "count", "crop_box", "pipes", "quality", "original_bytes", "error"}

    repo = InMemoryRepo()  # same upload against the memory repo (the `fake` fixture removes the override)
    app.dependency_overrides[get_repo] = lambda: repo
    assert TestClient(app).post("/api/counts", files=up).status_code == 200
    assert repo.images and all("data" not in i for i in repo.images)


def test_two_batches_never_share_a_path(sclient, fake):
    ids = [sclient.post("/api/counts", files=files(("a.png", png_stack(), "image/png"))).json()["batch_id"] for _ in range(2)]
    paths = list(fake.storage.objects)
    assert len(paths) == 2 and all(uuid.UUID(b) for b in ids)
    assert {p.split("/")[1] for p in paths} == set(ids)


# ---- task 4: GET /api/counts/{batch_id}/images ----

MIXED = (("a.png", png_stack(), "image/png"), ("x.txt", b"hello", "text/plain"), ("b.jpg", jpg_stack(), "image/jpeg"))


def _signs(db):
    return [c for c in db.storage.calls if c[0] == "sign"]


def test_image_urls_signed_in_upload_order(sclient, fake, monkeypatch):
    monkeypatch.setattr(settings, "signed_url_seconds", 123)
    bid = sclient.post("/api/counts", files=files(*MIXED)).json()["batch_id"]
    r = sclient.get(f"/api/counts/{bid}/images")
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    assert [i["image_id"] for i in items] == ["img_1", "img_2", "img_3"]
    assert [i["filename"] for i in items] == ["a.png", "x.txt", "b.jpg"]
    assert all(i["expires_in"] == 123 for i in items)
    rows = _rows(fake, bid)
    assert items[0]["url"].startswith(f"https://fake.storage/pipe-images/{rows[0]['storage_path']}")
    assert items[2]["url"].startswith(f"https://fake.storage/pipe-images/{rows[2]['storage_path']}")
    assert items[1]["url"] is None  # error image: nothing stored
    # ONE call, only stored paths, expiry = config value
    assert _signs(fake) == [("sign", "pipe-images", [rows[0]["storage_path"], rows[2]["storage_path"]], 123)]


@pytest.mark.parametrize("key", ["signedURL", "signedUrl"])
def test_image_urls_accepts_both_storage3_keys(sclient, fake, key):
    fake.storage.sign_key = key
    bid = sclient.post("/api/counts", files=files(MIXED[0])).json()["batch_id"]
    (item,) = sclient.get(f"/api/counts/{bid}/images").json()["items"]
    assert item["url"] and item["url"].startswith("https://fake.storage/")


def test_image_urls_missing_or_failed_paths_are_null(sclient, fake):
    attempts = []
    fake.storage.fail = lambda path: attempts.append(path) or len(attempts) == 1  # upload of img_1 fails
    up = files(*[(f"{n}.png", png_stack(), "image/png") for n in (1, 2, 3)])
    bid = sclient.post("/api/counts", files=up).json()["batch_id"]
    rows = _rows(fake, bid)
    fake.storage.sign_reply = lambda items: [i for i in items if i["path"] != rows[2]["storage_path"]]
    items = sclient.get(f"/api/counts/{bid}/images").json()["items"]
    assert [i["url"] is None for i in items] == [True, False, True]  # not stored / signed / missing from reply
    assert _signs(fake)[0][2] == [rows[1]["storage_path"], rows[2]["storage_path"]]


def test_image_urls_object_gone_from_bucket_is_null(sclient, fake):
    bid = sclient.post("/api/counts", files=files(MIXED[0])).json()["batch_id"]
    fake.storage.objects.clear()  # e.g. deleted by hand in the dashboard: reply item has an error
    (item,) = sclient.get(f"/api/counts/{bid}/images").json()["items"]
    assert item["url"] is None


def test_image_urls_no_stored_photos_makes_no_storage_call(sclient, fake):
    bid = sclient.post("/api/counts", files=files(MIXED[1])).json()["batch_id"]
    items = sclient.get(f"/api/counts/{bid}/images").json()["items"]
    assert [i["url"] for i in items] == [None]
    assert _signs(fake) == []


def test_image_urls_storage_error_is_503(sclient, fake):
    bid = sclient.post("/api/counts", files=files(MIXED[0])).json()["batch_id"]
    fake.storage.fail_sign = True
    r = sclient.get(f"/api/counts/{bid}/images")
    assert r.status_code == 503 and r.json()["detail"].startswith("storage error")


def test_image_urls_database_error_is_503(sclient, fake):
    bid = sclient.post("/api/counts", files=files(MIXED[0])).json()["batch_id"]
    fake.fail = lambda q: q.table == "images" and q.op == "select"
    assert sclient.get(f"/api/counts/{bid}/images").status_code == 503


@pytest.mark.parametrize(
    "bad",
    ["not-a-uuid", "urn:uuid:zzz", "12345", str(uuid.uuid4()), uuid.uuid4().urn],
    ids=["garbage", "bad-urn", "digits", "unknown", "unknown-urn"],
)
def test_image_urls_unknown_or_garbage_id_is_404(sclient, fake, bad):
    sclient.post("/api/counts", files=files(MIXED[0]))
    r = sclient.get(f"/api/counts/{bad}/images")
    assert r.status_code == 404 and r.json()["detail"] == "batch not found"
    assert _signs(fake) == []


def test_image_urls_accepts_other_uuid_forms_of_a_real_id(sclient, fake):
    bid = sclient.post("/api/counts", files=files(MIXED[0])).json()["batch_id"]
    for form in (uuid.UUID(bid).urn, bid.upper(), uuid.UUID(bid).hex):
        r = sclient.get(f"/api/counts/{form}/images")
        assert r.status_code == 200 and r.json()["items"][0]["url"], form


def test_image_urls_memory_mode_returns_data_urls(client):
    data = png_stack()
    bid = client.post("/api/counts", files=files(("a.png", data, "image/png"), MIXED[1])).json()["batch_id"]
    good, junk = client.get(f"/api/counts/{bid}/images").json()["items"]
    prefix = "data:image/png;base64,"
    assert good["url"].startswith(prefix) and base64.b64decode(good["url"][len(prefix) :]) == data
    assert junk["url"] is None and good["expires_in"] == settings.signed_url_seconds == 600
    assert client.get(f"/api/counts/{uuid.uuid4()}/images").status_code == 404
    assert client.get("/api/counts/garbage/images").status_code == 404


def test_images_route_does_not_clash_with_other_count_routes(client):
    bid = client.post("/api/counts", files=files(MIXED[0])).json()["batch_id"]
    assert client.get(f"/api/counts/{bid}/images").status_code == 200
    # wrong method: 405, or 404 when the bundled-site catch-all (GET /{path}) exists and refuses api/ paths
    assert client.post(f"/api/counts/{bid}/images").status_code in (404, 405)  # GET only
    assert client.get(f"/api/counts/{bid}/confirm").status_code in (404, 405)  # confirm stays POST only
    assert client.get("/api/counts").json()["total"] == 1
    ok = client.post(f"/api/counts/{bid}/confirm", json={"do_number": "DO-1", "actual_amount": 5, "notes": "ok"})
    assert ok.status_code == 200
    assert client.get(f"/api/counts/{bid}/images").status_code == 200  # still readable after confirm


# ---- tester gap probes ----


def _stack(ext: str) -> bytes:
    img = np.full((300, 300, 3), 60, np.uint8)
    for i in range(4):
        for j in range(4):
            cv2.circle(img, (40 + i * 60, 40 + j * 60), 25, (200, 200, 200), -1)
    ok, buf = cv2.imencode(ext, img)
    assert ok
    return buf.tobytes()


def test_webp_is_stored_as_webp(sclient, fake):
    data = _stack(".webp")
    r = sclient.post("/api/counts", files=files(("a.webp", data, "image/webp")))
    assert r.status_code == 200, r.text
    bid = r.json()["batch_id"]
    (row,) = _rows(fake, bid)
    assert row["error"] is None and row["storage_path"] == f"batches/{bid}/{row['id']}.webp"
    assert fake.storage.objects[row["storage_path"]] == (data, {"content-type": "image/webp", "upsert": "false"})


def test_content_type_follows_magic_bytes_not_the_client_header(sclient, fake):
    data = png_stack()
    r = sclient.post("/api/counts", files=files(("lies.jpg", data, "image/jpeg")))
    (row,) = _rows(fake, r.json()["batch_id"])
    assert row["storage_path"].endswith(".png")
    assert fake.storage.objects[row["storage_path"]][1]["content-type"] == "image/png"


def test_decodable_but_unsupported_format_is_counted_not_stored(sclient, fake):
    """BMP decodes (detector ok) but is not in the bucket's allowed_mime_types: never sent, url null."""
    r = sclient.post("/api/counts", files=files(("a.bmp", _stack(".bmp"), "image/bmp")))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["images"][0]["error"] is None and body["images"][0]["count"] > 0
    (row,) = _rows(fake, body["batch_id"])
    assert row["storage_path"] is None and row["stored_bytes"] is None
    assert _uploads(fake) == []
    (item,) = sclient.get(f"/api/counts/{body['batch_id']}/images").json()["items"]
    assert item["url"] is None


def test_ten_files_identical_bytes_and_names_get_unique_paths(sclient, fake):
    makers = [png_stack, jpg_stack, lambda: _stack(".webp")]
    up = [("same.img", makers[n % 3](), "application/octet-stream") for n in range(10)]  # max per request
    r = sclient.post("/api/counts", files=files(*up))
    assert r.status_code == 200, r.text
    bid = r.json()["batch_id"]
    rows = _rows(fake, bid)
    assert len(rows) == 10 and len({row["id"] for row in rows}) == 10
    exts = ["png", "jpg", "webp"]
    for n, row in enumerate(rows):
        assert row["storage_path"] == f"batches/{bid}/{row['id']}.{exts[n % 3]}"
        assert row["stored_bytes"] == len(up[n][1])
    assert sorted(fake.storage.objects) == sorted(row["storage_path"] for row in rows)
    assert len(_uploads(fake)) == 10
    items = sclient.get(f"/api/counts/{bid}/images").json()["items"]
    assert [i["image_id"] for i in items] == [f"img_{n}" for n in range(1, 11)]
    assert all(i["url"] for i in items)
    assert len(_signs(fake)) == 1 and len(_signs(fake)[0][2]) == 10  # still ONE sign call


def test_too_many_files_uploads_nothing(sclient, fake):
    up = [(f"{n}.png", png_stack(), "image/png") for n in range(settings.max_files_per_request + 1)]
    assert sclient.post("/api/counts", files=files(*up)).status_code == 413
    assert fake.storage.calls == [] and fake.tables["batches"] == []


def test_signed_reply_in_other_order_maps_by_path(sclient, fake):
    up = files(*[(f"{n}.png", png_stack(), "image/png") for n in (1, 2, 3)])
    bid = sclient.post("/api/counts", files=up).json()["batch_id"]
    rows = _rows(fake, bid)
    fake.storage.sign_reply = lambda items: list(reversed(items))
    items = sclient.get(f"/api/counts/{bid}/images").json()["items"]
    for item, row in zip(items, rows, strict=True):
        assert item["url"].startswith(f"https://fake.storage/pipe-images/{row['storage_path']}?")


def test_rollback_removes_exactly_the_successful_uploads(sclient, fake):
    attempts = []
    fake.storage.fail = lambda path: attempts.append(path) or len(attempts) == 2  # 2nd upload fails
    fake.fail = lambda q: q.table == "images" and q.op == "insert"
    up = files(*[(f"{n}.png", png_stack(), "image/png") for n in (1, 2, 3)])
    assert sclient.post("/api/counts", files=up).status_code == 503
    removes = [c for c in fake.storage.calls if c[0] == "remove"]
    assert removes == [("remove", settings.supabase_bucket, [attempts[0], attempts[2]])]  # one call, never the failed one
    assert fake.storage.objects == {} and fake.tables["batches"] == []


def test_no_remove_call_when_nothing_was_uploaded(sclient, fake):
    fake.fail = lambda q: q.table == "batches" and q.op == "insert"
    assert sclient.post("/api/counts", files=files(("x.txt", b"hello", "text/plain"))).status_code == 503
    assert fake.storage.calls == []


def test_upload_response_identical_with_or_without_storage_failure(sclient, fake):
    up = files(*[(f"{n}.png", png_stack(n + 2), "image/png") for n in (1, 2)], ("x.txt", b"hello", "text/plain"))
    ok = sclient.post("/api/counts", files=up).json()
    fake.storage.fail = lambda path: True  # every upload fails
    failed = sclient.post("/api/counts", files=up).json()
    assert ok.pop("batch_id") != failed.pop("batch_id")
    assert ok == failed
    mem = InMemoryRepo()
    app.dependency_overrides[get_repo] = lambda: mem
    in_memory = TestClient(app).post("/api/counts", files=up).json()
    in_memory.pop("batch_id")
    assert in_memory == ok  # Supabase and memory mode answer the same


def test_storage_errors_without_message_attr(sclient, fake, monkeypatch):
    """Plain exceptions (no `.message`, e.g. httpx errors) are handled the same way."""

    def boom(*a, **k):
        raise RuntimeError("socket closed")

    bid = sclient.post("/api/counts", files=files(MIXED[0])).json()["batch_id"]
    monkeypatch.setattr(FakeBucket, "create_signed_urls", boom)
    r = sclient.get(f"/api/counts/{bid}/images")
    assert r.status_code == 503 and r.json()["detail"] == "storage error: RuntimeError"
    monkeypatch.setattr(FakeBucket, "upload", boom)
    r = sclient.post("/api/counts", files=files(MIXED[0]))
    assert r.status_code == 200
    (row,) = _rows(fake, r.json()["batch_id"])
    assert row["storage_path"] is None and row["error"] is None


# ---- error text stays safe (503 detail + warning log) ----

UNPARSED = [  # what storage3 puts in `.message` when the error response is not the JSON it expects
    "Unable to parse error message: <html>\n<h1>502 Bad Gateway</h1>\nnginx internal-host-42\n</html>",
    "Unable to parse error message: upstream internal-host-42 down",  # short, one line
    "The request failed, but could not parse error message response:'internal-host-42'",
    "<html>\ninternal-host-42\n</html>",  # a bare body
    "internal-host-42 " * 50,  # one very long line
]
UNPARSED_IDS = ["html", "short-text", "other-prefix", "bare-multiline", "long-line"]


@pytest.mark.parametrize("message", UNPARSED, ids=UNPARSED_IDS)
def test_unparsed_storage_body_never_reaches_the_client_or_log(sclient, fake, monkeypatch, caplog, message):
    def boom(*a, **k):
        raise FakeStorageError(message)

    bid = sclient.post("/api/counts", files=files(MIXED[0])).json()["batch_id"]
    monkeypatch.setattr(FakeBucket, "create_signed_urls", boom)
    r = sclient.get(f"/api/counts/{bid}/images")
    assert r.status_code == 503 and r.json()["detail"] == "storage error: FakeStorageError"

    monkeypatch.setattr(FakeBucket, "upload", boom)
    assert sclient.post("/api/counts", files=files(MIXED[0])).status_code == 200
    assert "image upload failed" in caplog.text and "(FakeStorageError)" in caplog.text
    assert "internal-host-42" not in caplog.text


@pytest.mark.parametrize("message", ["Unregistered API key", "Invalid API key", "The resource already exists"])
def test_short_error_messages_are_kept(message):
    assert _reason(FakeStorageError(message)) == message
