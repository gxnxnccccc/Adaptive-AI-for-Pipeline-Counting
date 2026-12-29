"""Confirm robustness: uuid normalisation + retry-safe write order (SupabaseRepo against a fake PostgREST)."""

import uuid
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.repo import InMemoryRepo, SupabaseRepo, _image_rows, get_repo
from tests.test_confirm import GOOD

UUID_COLS = ("id", "batch_id", "image_id")


class FakeAPIError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message


class FakeQuery:
    def __init__(self, db, table):
        self.db, self.table, self.op, self.filters = db, table, None, []

    def select(self, columns, count=None, head=False):
        self.op, self.columns = "select", columns
        return self

    def update(self, values):
        self.op, self.values = "update", values
        return self

    def insert(self, rows):
        self.op, self.rows = "insert", rows if isinstance(rows, list) else [rows]
        return self

    def delete(self):
        self.op = "delete"
        return self

    def eq(self, col, val):
        self.filters.append((col, "eq", val))
        return self

    def in_(self, col, vals):
        self.filters.append((col, "in", list(vals)))
        return self

    def limit(self, n):
        return self

    def execute(self):
        return self.db.execute(self)


class FakeDB:
    """Tiny PostgREST stand-in. Stricter than Postgres on purpose: any non-canonical uuid in a
    filter raises 22P02, so a passing test proves only canonical ids reach the DB."""

    def __init__(self):
        self.tables = {"batches": [], "images": [], "pipes": []}
        self.writes = []  # (op, table, values/rows, filters) in call order
        self.fail = None  # fail(query) -> True raises an injected error
        self.before = None  # before(query): runs first, e.g. a concurrent confirm

    def table(self, name):
        return FakeQuery(self, name)

    def _match(self, q, row):
        return all(
            row.get(c) == v if k == "eq" else row.get(c) in v for c, k, v in q.filters
        )

    def execute(self, q):
        for col, kind, val in q.filters:
            if kind == "eq" and col in UUID_COLS:
                try:
                    ok = str(uuid.UUID(val)) == val
                except ValueError:
                    ok = False
                if not ok:
                    raise FakeAPIError(
                        "22P02", f'invalid input syntax for type uuid: "{val}"'
                    )
        if self.before:
            self.before(q)
        if q.op != "select":
            self.writes.append(
                (
                    q.op,
                    q.table,
                    getattr(q, "values", None) or getattr(q, "rows", None),
                    q.filters,
                )
            )
        if self.fail and self.fail(q):
            raise FakeAPIError("XX000", "injected failure")
        rows = self.tables[q.table]
        hit = [r for r in rows if self._match(q, r)]
        if q.op == "select":
            out = [dict(r) for r in hit]
            if "images(count)" in q.columns:
                for r in out:
                    r["images"] = [
                        {
                            "count": sum(
                                1
                                for i in self.tables["images"]
                                if i["batch_id"] == r["id"]
                            )
                        }
                    ]
            return SimpleNamespace(data=out, count=len(out))
        if q.op == "update":
            for r in hit:
                r.update(q.values)
            return SimpleNamespace(data=[dict(r) for r in hit], count=None)
        if q.op == "insert":
            rows += [dict(r) for r in q.rows]
            return SimpleNamespace(data=[dict(r) for r in q.rows], count=None)
        self.tables[q.table] = [r for r in rows if r not in hit]  # delete
        return SimpleNamespace(data=hit, count=None)


def _seed(db, counts=(4, 5)):
    bid = str(uuid.uuid4())
    images = [
        {
            "position": n,
            "filename": f"{n}.png",
            "model_count": c,
            "pipes": [{"box": [n, k, 5, 5], "confidence": 0.9} for k in range(c)],
        }
        for n, c in enumerate(counts, start=1)
    ]
    image_rows, pipe_rows = _image_rows(bid, images)
    db.tables["batches"].append(
        {
            "id": bid,
            "created_at": "2026-12-01T08:00:00+00:00",
            "operator_id": "OP-1",
            "do_number": None,
            "status": "draft",
            "model_total": sum(counts),
            "actual_amount": None,
            "notes": None,
            "confirmed_at": None,
        }
    )
    db.tables["images"] += [{**r, "excluded": False} for r in image_rows]
    db.tables["pipes"] += pipe_rows
    return bid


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


def _forms(bid):
    u = uuid.UUID(bid)
    return [u.urn, "{" + bid + "}", bid.upper(), u.hex, "{" + u.hex.upper() + "}"]


def _img(db, bid, position):
    return next(
        i
        for i in db.tables["images"]
        if i["batch_id"] == bid and i["position"] == position
    )


def _pipes(db, image_id, source):
    return [
        p
        for p in db.tables["pipes"]
        if p["image_id"] == image_id and p["source"] == source
    ]


# ---- 1. uuid normalisation ----


@pytest.mark.parametrize("form", range(5))
def test_supabase_confirm_accepts_any_uuid_form(sclient, fake, form):
    bid = _seed(fake)
    r = sclient.post(f"/api/counts/{_forms(bid)[form]}/confirm", json=GOOD)
    assert r.status_code == 200, r.text
    assert r.json()["batch_id"] == bid and r.json()["status"] == "confirmed"


@pytest.mark.parametrize("form", range(5))
def test_memory_confirm_accepts_any_uuid_form(client, repo, form):
    from tests.conftest import files, png_stack

    bid = client.post(
        "/api/counts", files=files(("a.png", png_stack(), "image/png"))
    ).json()["batch_id"]
    r = client.post(f"/api/counts/{_forms(bid)[form]}/confirm", json=GOOD)
    assert r.status_code == 200, r.text
    assert r.json()["batch_id"] == bid and repo.batches[bid]["status"] == "confirmed"


@pytest.mark.parametrize("form", range(5))
def test_get_batch_normalises_both_repos(fake, form):
    bid = _seed(fake)
    assert (
        app.dependency_overrides[get_repo]().get_batch(_forms(bid)[form])["id"] == bid
    )
    mem = InMemoryRepo()
    mid = mem.create_batch("OP", [])
    assert mem.get_batch(_forms(mid)[form])["id"] == mid


@pytest.mark.parametrize(
    "bad", ["not-a-uuid", "urn:uuid:zzz", "{}", "12345", str(uuid.uuid4())]
)
def test_garbage_or_unknown_id_is_404_never_503(sclient, fake, bad):
    _seed(fake)
    assert sclient.post(f"/api/counts/{bad}/confirm", json=GOOD).status_code == 404


# ---- 2. retry-safe write order ----

CORR = [{"image_id": "img_1", "removed": [0, 2], "added": [[1, 1, 5, 5], [9, 9, 5, 5]]}]


def _final_state_ok(db, bid, removed, added):
    img1, img2 = _img(db, bid, 1), _img(db, bid, 2)
    assert (
        sorted(p["position"] for p in _pipes(db, img1["id"], "model") if p["removed"])
        == removed
    )
    assert [p["box"] for p in _pipes(db, img1["id"], "user_added")] == added
    assert not any(p["removed"] for p in _pipes(db, img2["id"], "model"))
    assert _pipes(db, img2["id"], "user_added") == []


@pytest.mark.parametrize(
    "fail_on",
    [
        lambda q: q.table == "pipes" and q.op == "insert",  # last child write
        lambda q: q.table == "pipes" and q.op == "update",  # first child pipe write
        lambda q: (
            q.table == "batches" and q.op == "update"
        ),  # the flip itself, after all children
    ],
    ids=["pipes-insert", "pipes-update", "flip"],
)
def test_child_failure_leaves_draft_and_retry_succeeds(sclient, fake, fail_on):
    bid = _seed(fake)
    fake.fail = fail_on
    r = sclient.post(
        f"/api/counts/{bid}/confirm",
        json={**GOOD, "image_ids": ["img_1"], "corrections": CORR},
    )
    assert r.status_code == 503
    assert fake.tables["batches"][0]["status"] == "draft"
    fake.fail = None
    r = sclient.post(
        f"/api/counts/{bid}/confirm",
        json={**GOOD, "image_ids": ["img_1"], "corrections": CORR},
    )
    assert r.status_code == 200, r.text
    assert r.json()["model_total"] == 4
    _final_state_ok(
        fake, bid, [0, 2], [[1, 1, 5, 5], [9, 9, 5, 5]]
    )  # no duplicate user_added rows
    assert {i["position"]: i["excluded"] for i in fake.tables["images"]} == {
        1: False,
        2: True,
    }


def test_retry_with_different_request_ends_in_exactly_the_new_state(sclient, fake):
    bid = _seed(fake)
    fake.fail = lambda q: q.table == "batches" and q.op == "update"
    first = {**GOOD, "image_ids": ["img_1"], "corrections": CORR}
    assert sclient.post(f"/api/counts/{bid}/confirm", json=first).status_code == 503
    fake.fail = None
    second = {
        **GOOD,
        "corrections": [{"image_id": "img_1", "removed": [1], "added": [[7, 7, 5, 5]]}],
    }
    assert sclient.post(f"/api/counts/{bid}/confirm", json=second).status_code == 200
    _final_state_ok(fake, bid, [1], [[7, 7, 5, 5]])
    assert not any(i["excluded"] for i in fake.tables["images"])
    assert fake.tables["batches"][0]["model_total"] == 9


def test_flip_matching_no_row_is_409(sclient, fake):
    bid = _seed(fake)

    def concurrent_confirm(
        q,
    ):  # another request confirms the batch just before our flip
        if q.table == "batches" and q.op == "update":
            fake.tables["batches"][0]["status"] = "confirmed"

    fake.before = concurrent_confirm
    r = sclient.post(f"/api/counts/{bid}/confirm", json=GOOD)
    assert r.status_code == 409 and r.json()["detail"] == "batch already confirmed"


def test_flip_is_the_last_write_and_guarded(sclient, fake):
    bid = _seed(fake)
    assert (
        sclient.post(
            f"/api/counts/{bid}/confirm",
            json={
                **GOOD,
                "image_ids": ["img_2"],
                "corrections": [
                    {"image_id": "img_2", "removed": [0], "added": [[1, 1, 5, 5]]}
                ],
            },
        ).status_code
        == 200
    )
    op, table, values, filters = fake.writes[-1]
    assert (op, table) == ("update", "batches") and values["status"] == "confirmed"
    assert ("status", "eq", "draft") in filters and ("id", "eq", bid) in filters
    assert all(t != "batches" for _, t, _, _ in fake.writes[:-1])
    assert sum(1 for _, t, _, _ in fake.writes if t == "batches") == 1


def test_supabase_zero_is_refused_when_every_photo_failed(sclient, fake):
    bid = _seed(fake)
    for i in fake.tables["images"]:
        i["error"] = "cannot decode image"
    r = sclient.post(f"/api/counts/{bid}/confirm", json={**GOOD, "actual_amount": 0})
    assert r.status_code == 422, r.text
    assert fake.writes == []


def test_supabase_removes_many_boxes_in_batches(sclient, fake):
    """PostgREST puts the positions in the URL: thousands at once are too long for the server."""
    bid = _seed(fake, counts=(1200,))
    body = {**GOOD, "corrections": [{"image_id": "img_1", "removed": list(range(1200))}]}
    assert sclient.post(f"/api/counts/{bid}/confirm", json=body).status_code == 200
    sizes = [len(v) for _, table, _, filters in fake.writes if table == "pipes" for c, k, v in filters if c == "position"]
    assert sizes == [500, 500, 200]
    assert all(p["removed"] for p in fake.tables["pipes"])
