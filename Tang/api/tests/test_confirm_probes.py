"""Tester probes for confirm: retry edge cases, validation-before-write, odd ids (SupabaseRepo on FakeDB + InMemoryRepo)."""

import uuid

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.repo import SupabaseRepo, get_repo
from tests.conftest import files, png_stack
from tests.test_confirm import GOOD
from tests.test_confirm_robust import FakeDB, _forms, _img, _pipes, _seed

CORR1 = [{"image_id": "img_1", "removed": [0, 2], "added": [[1, 1, 5, 5]]}]


@pytest.fixture
def fake():
    db = FakeDB()
    repo = SupabaseRepo("https://x.supabase.co", "sb_secret_test")
    repo.__dict__["_db"] = db  # fills the cached_property, no network
    app.dependency_overrides[get_repo] = lambda: repo
    yield db
    app.dependency_overrides.pop(get_repo, None)


@pytest.fixture
def sclient(fake):
    return TestClient(app)


def FLIP(q):  # the final batches status update
    return q.table == "batches" and q.op == "update"


def _url(bid):
    return f"/api/counts/{bid}/confirm"


def _clean(db, image_id):
    """No model pipe removed and no user_added pipe on this image."""
    return not any(p["removed"] for p in _pipes(db, image_id, "model")) and _pipes(db, image_id, "user_added") == []


# ---- retry after a failed attempt must end in exactly the NEW request's state ----


def test_retry_without_corrections_clears_leftovers_of_failed_attempt(sclient, fake):
    bid = _seed(fake)
    fake.fail = FLIP
    assert sclient.post(_url(bid), json={**GOOD, "corrections": CORR1}).status_code == 503
    fake.fail = None
    assert sclient.post(_url(bid), json=GOOD).status_code == 200  # retry: no corrections at all
    assert _clean(fake, _img(fake, bid, 1)["id"]), "img_1 still carries the failed attempt's corrections"


def test_retry_with_corrections_on_other_image_clears_leftovers(sclient, fake):
    bid = _seed(fake)
    fake.fail = FLIP
    assert sclient.post(_url(bid), json={**GOOD, "corrections": CORR1}).status_code == 503
    fake.fail = None
    second = {**GOOD, "corrections": [{"image_id": "img_2", "removed": [0], "added": []}]}
    assert sclient.post(_url(bid), json=second).status_code == 200
    assert _clean(fake, _img(fake, bid, 1)["id"]), "img_1 still carries the failed attempt's corrections"


def test_retry_dropping_the_corrected_image_clears_its_leftovers(sclient, fake):
    bid = _seed(fake)
    fake.fail = FLIP
    assert sclient.post(_url(bid), json={**GOOD, "corrections": CORR1}).status_code == 503
    fake.fail = None
    assert sclient.post(_url(bid), json={**GOOD, "image_ids": ["img_2"]}).status_code == 200
    assert _img(fake, bid, 1)["excluded"] is True
    assert _clean(fake, _img(fake, bid, 1)["id"]), "excluded img_1 still carries the failed attempt's corrections"


def test_retry_keeping_all_after_failed_drop_unexcludes(sclient, fake):
    bid = _seed(fake)
    fake.fail = FLIP
    assert sclient.post(_url(bid), json={**GOOD, "image_ids": ["img_2"]}).status_code == 503
    assert _img(fake, bid, 1)["excluded"] is True  # child write happened before the failed flip
    fake.fail = None
    r = sclient.post(_url(bid), json=GOOD)
    assert r.status_code == 200 and r.json()["model_total"] == 9
    assert not any(i["excluded"] for i in fake.tables["images"])


def test_first_child_write_fails_nothing_else_written_and_retry_ok(sclient, fake):
    bid = _seed(fake)
    fake.fail = lambda q: q.table == "images" and q.op == "update"  # the very first write
    body = {**GOOD, "image_ids": ["img_1"], "corrections": CORR1}
    assert sclient.post(_url(bid), json=body).status_code == 503
    assert [(op, t) for op, t, _, _ in fake.writes] == [("update", "images")]
    assert fake.tables["batches"][0]["status"] == "draft"
    fake.fail = None
    r = sclient.post(_url(bid), json=body)
    assert r.status_code == 200 and r.json()["model_total"] == 4
    img1 = _img(fake, bid, 1)["id"]
    assert sorted(p["position"] for p in _pipes(fake, img1, "model") if p["removed"]) == [0, 2]
    assert [p["box"] for p in _pipes(fake, img1, "user_added")] == [[1, 1, 5, 5]]


# ---- combined / edge requests ----


def test_drop_and_correct_together(sclient, fake):
    bid = _seed(fake)
    body = {**GOOD, "image_ids": ["img_2"], "corrections": [{"image_id": "img_2", "removed": [4], "added": [[2, 2, 3, 3]]}]}
    r = sclient.post(_url(bid), json=body)
    assert r.status_code == 200 and r.json()["model_total"] == 5
    assert {i["position"]: i["excluded"] for i in fake.tables["images"]} == {1: True, 2: False}
    img2 = _img(fake, bid, 2)["id"]
    assert [p["position"] for p in _pipes(fake, img2, "model") if p["removed"]] == [4]
    assert [p["box"] for p in _pipes(fake, img2, "user_added")] == [[2, 2, 3, 3]]
    assert _clean(fake, _img(fake, bid, 1)["id"])


@pytest.mark.parametrize(
    "body",
    [
        {"image_ids": ["img_2"], "corrections": [{"image_id": "img_1", "removed": [0], "added": []}]},
        {"corrections": [{"image_id": "img_1", "removed": [4], "added": []}]},  # img_1 has 4 pipes: 0..3
        {"corrections": [{"image_id": "img_9", "removed": [], "added": []}]},
        {"image_ids": ["img_3"]},
    ],
    ids=["correct-excluded", "index-out-of-range", "unknown-image", "unknown-keep"],
)
def test_invalid_request_is_422_and_writes_nothing(sclient, fake, body):
    _seed(fake)
    bid = fake.tables["batches"][0]["id"]
    assert sclient.post(_url(bid), json={**GOOD, **body}).status_code == 422
    assert fake.writes == []
    assert fake.tables["batches"][0]["status"] == "draft"


def test_empty_added_list_inserts_nothing(sclient, fake):
    bid = _seed(fake)
    body = {**GOOD, "corrections": [{"image_id": "img_1", "removed": [1], "added": []}]}
    assert sclient.post(_url(bid), json=body).status_code == 200
    assert not any(op == "insert" for op, _, _, _ in fake.writes)
    img1 = _img(fake, bid, 1)["id"]
    assert [p["position"] for p in _pipes(fake, img1, "model") if p["removed"]] == [1]
    assert _pipes(fake, img1, "user_added") == []


def test_empty_correction_entry_is_ok(sclient, fake):
    bid = _seed(fake)
    body = {**GOOD, "corrections": [{"image_id": "img_1", "removed": [], "added": []}]}
    assert sclient.post(_url(bid), json=body).status_code == 200
    assert _clean(fake, _img(fake, bid, 1)["id"])


# ---- ids ----


@pytest.mark.parametrize("form", range(5))
def test_confirmed_batch_any_uuid_form_is_409_supabase(sclient, fake, form):
    bid = _seed(fake)
    assert sclient.post(_url(bid), json=GOOD).status_code == 200
    n = len(fake.writes)
    r = sclient.post(_url(_forms(bid)[form]), json=GOOD)
    assert r.status_code == 409, r.text
    assert len(fake.writes) == n  # the 409 wrote nothing


@pytest.mark.parametrize("form", range(5))
def test_confirmed_batch_any_uuid_form_is_409_memory(client, repo, form):
    bid = client.post("/api/counts", files=files(("a.png", png_stack(), "image/png"))).json()["batch_id"]
    assert client.post(_url(bid), json=GOOD).status_code == 200
    assert client.post(_url(_forms(bid)[form]), json=GOOD).status_code == 409


GARBAGE = [
    " ",
    "%20",
    "null",
    "None",
    "undefined",
    "0",
    "x" * 5000,
    "a" * 32 + "b",
    "urn:uuid:",
    "{" * 40,
    "' or 1=1 --",
    "ก" * 36,
    "%00",
]


@pytest.mark.parametrize("bad", GARBAGE, ids=range(len(GARBAGE)))
def test_garbage_id_is_404_never_503_supabase(sclient, fake, bad):
    _seed(fake)
    assert sclient.post(_url(bad), json=GOOD).status_code == 404
    assert fake.writes == []


@pytest.mark.parametrize("bad", GARBAGE, ids=range(len(GARBAGE)))
def test_garbage_id_is_404_memory(client, bad):
    assert client.post(_url(bad), json=GOOD).status_code == 404


def test_empty_id_is_not_routed_to_confirm(sclient, fake):
    _seed(fake)
    assert sclient.post("/api/counts//confirm", json=GOOD).status_code in (404, 405)
    assert fake.writes == []


def test_int_parsable_oddities_reach_db_only_canonical(fake):
    """uuid.UUID accepts '_' and '+' via int(); whatever it accepts must leave as canonical (FakeDB raises otherwise)."""
    repo = app.dependency_overrides[get_repo]()
    for odd in ["1111111_1111111_1111111_11111111", "+" + "1" * 31, "๑" * 32, str(uuid.uuid4()).upper().replace("-", "")]:
        assert repo.get_batch(odd) is None  # unknown, but no 22P02 -> no RepoUnavailable
