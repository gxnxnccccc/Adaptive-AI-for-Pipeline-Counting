"""Storage adapter: the ONLY file that imports supabase.

Routes get a Repo through the `get_repo` FastAPI dependency. Tests override it
with InMemoryRepo (same behaviour, no network). Rows are plain dicts with the
DB column names (see supabase/migrations/20261104_init.sql) plus image_count.
"""

import base64
import logging
import uuid
from contextlib import suppress
from datetime import UTC, datetime
from functools import cached_property
from typing import Protocol

from app.config import settings
from app.store_codec import encode_for_storage
from app.store_codec import sniff_ext as _ext  # noqa: F401 (re-export: test_image_storage imports it)

BATCH_COLUMNS = (
    "id, created_at, operator_id, do_number, status, model_total, actual_amount, notes, confirmed_at"
)
CONTENT_TYPES = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}  # = bucket allowed_mime_types
# storage3 messages that embed the raw response body (storage3/_sync/file_api.py, storage3/exceptions.py)
UNPARSED_PREFIXES = ("Unable to parse error message", "The request failed, but could not parse error message")

log = logging.getLogger(__name__)


class RepoUnavailable(Exception):
    """Database not configured or not reachable -> HTTP 503 (handler in main.py)."""


class NotFound(Exception):
    pass


class AlreadyConfirmed(Exception):
    pass


class InvalidImages(Exception):
    """image_ids empty or not part of this batch -> HTTP 422."""


class InvalidCorrections(Exception):
    """corrections name a photo that is not kept, or a pipe index that photo does not have -> HTTP 422."""


class NothingCounted(Exception):
    """actual_amount 0 while every kept photo failed: nobody counted anything -> HTTP 422."""


class Repo(Protocol):
    def create_batch(self, operator_id: str, images: list[dict]) -> str: ...
    def confirm_batch(
        self,
        batch_id: str,
        do_number: str,
        actual_amount: int,
        notes: str,
        image_ids: list[str] | None = None,
        corrections: list[dict] | None = None,
    ) -> dict: ...
    def get_batch(self, batch_id: str) -> dict | None: ...
    def image_urls(self, batch_id: str, expires_in: int) -> list[dict]: ...
    def list_batches(self, status: str | None, q: str, limit: int, offset: int) -> tuple[list[dict], int]: ...
    def stats(self, day_start: datetime, day_end: datetime) -> dict: ...
    def daily_rows(self, start: datetime, end: datetime) -> dict: ...


# ---- shared rules (both repos must behave the same) ----


def is_flagged(row: dict) -> bool:
    """Confirmed and the operator's count differs from the model (same as the DB generated column)."""
    return row["status"] == "confirmed" and row["actual_amount"] != row["model_total"]


def clean_q(q: str | None) -> str:
    """Search text: letters, digits, space and '-' only. No PostgREST reserved chars
    (, . : ( ) ") and no ilike wildcards (% _ *), so both repos do a plain
    case-insensitive substring match."""
    return "".join(ch for ch in (q or "") if ch.isalnum() or ch in " -").strip()


def _position(image_id: str) -> int | None:
    """`img_<n>` -> n, anything else -> None."""
    n = image_id[4:] if image_id.startswith("img_") else ""
    return int(n) if n.isdigit() else None


def kept_positions(image_ids: list[str] | None, positions: list[int]) -> set[int]:
    """`img_<n>` ids -> upload positions to keep. None = keep all. Empty or unknown ids -> InvalidImages."""
    if image_ids is None:
        return set(positions)
    kept = set()
    for image_id in image_ids:
        n = _position(image_id)
        if n not in positions:
            raise InvalidImages(image_id)
        kept.add(n)
    if not kept:
        raise InvalidImages("no images kept")
    return kept


def check_counted(actual_amount: int, imgs: list[dict], kept: set[int]) -> None:
    """A 0 cannot be confirmed when every kept photo failed. A hand count is accepted (and flagged)."""
    if actual_amount == 0 and all(i.get("error") for i in imgs if i["position"] in kept):
        raise NothingCounted


def correction_plan(corrections: list[dict] | None, imgs: list[dict], kept: set[int]) -> list[tuple[dict, list, list]]:
    """Check every correction against this batch BEFORE anything is written.
    corrections: [{image_id, added: [[x,y,w,h]], removed: [pipe index]}] (shape already checked by the schema).
    imgs: image rows with position + model_count (= number of model pipes, so the index range).
    -> [(image row, removed indexes, added boxes)]."""
    by_pos = {i["position"]: i for i in imgs}
    plan = []
    for c in corrections or []:
        n = _position(c["image_id"])
        if n not in kept:  # unknown id, or a photo the operator removed
            raise InvalidCorrections(f"{c['image_id']}: not a kept photo of this batch")
        img = by_pos[n]
        out_of_range = [i for i in c["removed"] if i >= img["model_count"]]
        if out_of_range:
            raise InvalidCorrections(f"{c['image_id']}: pipe index {out_of_range[0]} out of range")
        plan.append((img, c["removed"], [list(b) for b in c["added"]]))
    return plan


def _added_rows(image_id: str, boxes: list) -> list[dict]:
    # confidence null: the operator is not a model score (DB comment: null for user_added)
    return [
        {"image_id": image_id, "box": b, "confidence": None, "source": "user_added", "removed": False, "position": None}
        for b in boxes
    ]


def _canonical_uuid(value: str) -> str | None:
    """Any form uuid.UUID accepts (urn:uuid:, {braces}, no dashes, uppercase) -> canonical lowercase; else None.
    Only the canonical form may reach PostgREST or the dict: `urn:uuid:` makes Postgres raise 22P02 (-> 503)."""
    try:
        return str(uuid.UUID(value))
    except ValueError:
        return None


def _files_to_store(image_rows: list[dict], images: list[dict]) -> list[tuple[dict, str, bytes, str]]:
    """-> [(image row, storage path, bytes, content type)] for images that carry storable `data`.
    Bytes = `data` re-encoded per STORE_FORMAT/STORE_QUALITY (store_codec; keep rule, ext None = not stored).
    Path: batches/<batch_id>/<images.id>.<ext of the stored bytes> (migration 20261202_image_storage.sql)."""
    out = []
    for row, img in zip(image_rows, images, strict=True):
        data, ext = img.get("data"), None
        if data:
            data, ext = encode_for_storage(data, settings.store_format, settings.store_quality)
        if ext:
            out.append((row, f"batches/{row['batch_id']}/{row['id']}.{ext}", data, CONTENT_TYPES[ext]))
    return out


def _url_items(rows: list[dict], url_for) -> list[dict]:
    """image rows -> [{position, filename, url}] in upload order; url null when nothing is stored."""
    return [
        {"position": r["position"], "filename": r["filename"], "url": url_for(r["storage_path"]) if r["storage_path"] else None}
        for r in sorted(rows, key=lambda r: r["position"])
    ]


def _image_rows(batch_id: str, images: list[dict]) -> tuple[list[dict], list[dict]]:
    """images: [{position, filename, original_bytes, model_count, mean_confidence,
    crop_box, brightness, error, pipes:[{box, confidence}], data?: bytes}] -> (image rows, pipe rows).
    `data` never becomes a column; storage_path/stored_bytes start null and are set after a stored upload."""
    image_rows, pipe_rows = [], []
    for img in images:
        image_id = str(uuid.uuid4())
        cols = {k: v for k, v in img.items() if k not in ("pipes", "data")}
        image_rows.append(
            {"id": image_id, "batch_id": batch_id, **cols, "storage_path": None, "stored_bytes": None}
        )
        # position = index in the upload response pipes[] (migration 20261109_pipes_position.sql)
        pipe_rows += [
            {
                "image_id": image_id,
                "box": p["box"],
                "confidence": p["confidence"],
                "source": "model",
                "removed": False,
                "position": n,
            }
            for n, p in enumerate(img.get("pipes", []))
        ]
    return image_rows, pipe_rows


# ---- Supabase ----


def is_configured() -> bool:
    """Only a real-looking server key counts: new `sb_secret_...` or a legacy service_role JWT.
    Anything else (empty, `<...>`, `your-key-here`) is treated as a placeholder -> 503."""
    key = settings.supabase_secret_key.strip()
    real_key = (key.startswith("sb_secret_") and len(key) > 20) or (key.startswith("eyJ") and key.count(".") == 2)
    return settings.supabase_url.strip().startswith("https://") and real_key


def _reason(e: Exception) -> str:
    """Short, safe error text (no internals), e.g. "Invalid API key". For a reply it cannot parse (say a 502
    HTML page), storage3 puts the whole body in `.message`: then only the exception type name is used."""
    msg = getattr(e, "message", None)
    if not isinstance(msg, str) or not msg or len(msg) > 200 or "\n" in msg or msg.startswith(UNPARSED_PREFIXES):
        return type(e).__name__
    return msg


class SupabaseRepo:
    def __init__(self, url: str, key: str):
        self._url, self._key = url, key

    @cached_property
    def _db(self):
        # lazy import + client: the app imports and /health works without a key
        from supabase import create_client

        return create_client(self._url, self._key)

    def _run(self, query):
        try:
            return query.execute()
        except Exception as e:  # network / PostgREST errors -> 503, never a raw 500 with internals
            raise RepoUnavailable(f"database error: {_reason(e)}") from e

    def create_batch(self, operator_id: str, images: list[dict]) -> str:
        batch_id = str(uuid.uuid4())
        model_total = sum(img["model_count"] for img in images)
        image_rows, pipe_rows = _image_rows(batch_id, images)
        # files first (paths use the image uuids), rows after: a row gets a path only once its upload succeeded.
        # If a child insert fails and the rollback delete fails too, surviving rows can point at removed objects:
        # image_urls then returns url null for them.
        uploaded = self._upload(_files_to_store(image_rows, images))
        try:
            self._run(
                self._db.table("batches").insert({"id": batch_id, "operator_id": operator_id, "model_total": model_total})
            )
        except RepoUnavailable:
            self._remove(uploaded)
            raise
        try:  # PostgREST has no multi-table transaction: undo the batch if a child insert fails
            if image_rows:
                self._run(self._db.table("images").insert(image_rows))
            if pipe_rows:
                self._run(self._db.table("pipes").insert(pipe_rows))
        except RepoUnavailable:
            with suppress(RepoUnavailable):  # best effort; the original error is raised below
                self._run(self._db.table("batches").delete().eq("id", batch_id))  # cascades
            self._remove(uploaded)
            raise
        return batch_id

    def _bucket(self):
        return self._db.storage.from_(settings.supabase_bucket)

    def image_urls(self, batch_id: str, expires_in: int) -> list[dict]:
        """Signed URLs for a batch's stored photos: ONE create_signed_urls call, generated per request."""
        row = self.get_batch(batch_id)  # canonicalises the id; garbage -> None -> 404, never a 503
        if row is None:
            raise NotFound(batch_id)
        rows = self._run(
            self._db.table("images").select("position, filename, storage_path").eq("batch_id", row["id"])
        ).data
        paths = [r["storage_path"] for r in rows if r["storage_path"]]
        signed = self._sign(paths, expires_in) if paths else {}
        return _url_items(rows, signed.get)  # a path missing from the reply -> url null

    def _sign(self, paths: list[str], expires_in: int) -> dict[str, str]:
        try:
            reply = self._bucket().create_signed_urls(paths, expires_in)
        except Exception as e:  # storage / network errors -> 503 like database errors
            raise RepoUnavailable(f"storage error: {_reason(e)}") from e
        out = {}
        for item in reply or []:
            url = item.get("signedURL") or item.get("signedUrl")  # key name differs between storage3 versions
            if item.get("path") and url and not item.get("error"):
                out[item["path"]] = url
        return out

    def _upload(self, files: list[tuple[dict, str, bytes, str]]) -> list[str]:
        """Upload each photo and set storage_path/stored_bytes on its row. A failed upload is logged and
        the row keeps storage_path = null; `error` stays untouched (it means detection failed) and the
        request still succeeds: the count is the product, the photo is secondary (plan image-storage OPEN 2)."""
        done = []
        for row, path, data, content_type in files:
            try:
                self._bucket().upload(path, data, {"content-type": content_type, "upsert": "false"})
            except Exception as e:  # noqa: BLE001 - any storage/network error must not fail the count
                log.warning("image upload failed, row kept without storage_path: %s (%s)", path, _reason(e))
                continue
            row["storage_path"], row["stored_bytes"] = path, len(data)
            done.append(path)
        return done

    def _remove(self, paths: list[str]) -> None:
        """Best effort cleanup after a failed row insert; the original error is raised by the caller."""
        if not paths:
            return
        try:
            self._bucket().remove(paths)
        except Exception as e:  # noqa: BLE001 - cleanup must never hide the original insert error
            log.warning("could not remove %d orphaned upload(s): %s (%s)", len(paths), paths, _reason(e))

    def get_batch(self, batch_id: str) -> dict | None:
        batch_id = _canonical_uuid(batch_id)
        if batch_id is None:
            return None
        res = self._run(self._db.table("batches").select(f"{BATCH_COLUMNS}, images(count)").eq("id", batch_id).limit(1))
        return _flatten(res.data[0]) if res.data else None

    def confirm_batch(
        self,
        batch_id: str,
        do_number: str,
        actual_amount: int,
        notes: str,
        image_ids: list[str] | None = None,
        corrections: list[dict] | None = None,
    ) -> dict:
        raw_id, batch_id = batch_id, _canonical_uuid(batch_id)
        current = self.get_batch(batch_id) if batch_id else None
        if current is None:
            raise NotFound(raw_id)
        if current["status"] != "draft":
            raise AlreadyConfirmed(batch_id)
        # model_total comes from the kept images only (column images.excluded: migration 20261104_images_excluded.sql)
        imgs = self._run(self._db.table("images").select("id, position, model_count, error").eq("batch_id", batch_id)).data
        kept = kept_positions(image_ids, [i["position"] for i in imgs])
        check_counted(actual_amount, imgs, kept)
        plan = correction_plan(corrections, imgs, kept)  # validate everything before the first write
        # Retry-safe order: child writes first, idempotent (every image of the batch is reset to the model's state,
        # then the requested corrections are applied), status flip LAST. A failure part-way leaves the batch draft,
        # so a retry ends in exactly the new request, even if it corrects other images or none.
        # Known residual race: if two confirms of the same draft run concurrently, the guarded flip lets only one
        # succeed (the other gets 409), but the loser can reset/rewrite the children AFTER the winner flipped,
        # leaving a confirmed batch with the loser's corrections and the winner's DO/amount. Identical payloads
        # (double-tap) end the same. Accepted for single-operator use; the web must keep the confirm button
        # disabled while a confirm is pending.
        images, pipes = (lambda: self._db.table("images")), (lambda: self._db.table("pipes"))
        dropped = [i["position"] for i in imgs if i["position"] not in kept]
        self._run(images().update({"excluded": False}).eq("batch_id", batch_id).in_("position", sorted(kept)))
        if dropped:
            self._run(images().update({"excluded": True}).eq("batch_id", batch_id).in_("position", dropped))
        if ids := [i["id"] for i in imgs]:
            self._run(pipes().update({"removed": False}).in_("image_id", ids).eq("source", "model"))
            # a draft never legitimately has user_added pipes: these can only be left over from a failed attempt
            self._run(pipes().delete().in_("image_id", ids).eq("source", "user_added"))
        for img, removed, boxes in plan:
            for start in range(0, len(removed), 500):  # the positions travel in the URL: keep it short
                batch = removed[start : start + 500]
                self._run(
                    pipes().update({"removed": True}).eq("image_id", img["id"]).eq("source", "model").in_("position", batch)
                )
            if boxes:
                self._run(pipes().insert(_added_rows(img["id"], boxes)))
        values = {
            "status": "confirmed",
            "do_number": do_number,
            "actual_amount": actual_amount,
            "notes": notes,
            "confirmed_at": datetime.now(UTC).isoformat(),
            "model_total": sum(i["model_count"] for i in imgs if i["position"] in kept),
        }
        # only a draft can be confirmed: the status filter makes this atomic
        res = self._run(self._db.table("batches").update(values).eq("id", batch_id).eq("status", "draft"))
        if not res.data:
            raise AlreadyConfirmed(batch_id)
        row = self.get_batch(batch_id)
        if row is None:
            raise NotFound(batch_id)
        return row

    def list_batches(self, status: str | None, q: str, limit: int, offset: int) -> tuple[list[dict], int]:
        term = clean_q(q)

        def build(columns: str, **kw):
            query = self._db.table("batches").select(columns, count="exact", **kw)
            if status == "flagged":
                query = query.eq("flagged", True)
            elif status:
                query = query.eq("status", status)
            if term:
                query = query.or_(f"do_number.ilike.*{term}*,operator_id.ilike.*{term}*")
            return query

        query = build(f"{BATCH_COLUMNS}, images(count)").order("created_at", desc=True).order("id", desc=True)
        try:
            res = self._run(query.range(offset, offset + limit - 1))
        except RepoUnavailable as e:
            if getattr(e.__cause__, "code", None) != "PGRST103":  # offset past the end
                raise
            return [], self._run(build("id", head=True)).count or 0
        return [_flatten(r) for r in res.data], res.count or 0

    def stats(self, day_start: datetime, day_end: datetime) -> dict:
        def count(table: str, build) -> int:
            return self._run(build(self._db.table(table).select("id", count="exact", head=True))).count or 0

        start, end = day_start.isoformat(), day_end.isoformat()
        return {
            "detections_today": count("batches", lambda b: b.gte("created_at", start).lt("created_at", end)),
            "confirmed_total": count("batches", lambda b: b.eq("status", "confirmed")),
            "flagged_total": count("batches", lambda b: b.eq("flagged", True)),
            "failed_images_today": count(
                "images", lambda b: b.not_.is_("error", "null").gte("created_at", start).lt("created_at", end)
            ),
        }

    def daily_rows(self, start: datetime, end: datetime) -> dict:
        """{"created": [created_at], "confirmed": [{confirmed_at, model_total, actual_amount}]} in [start, end)."""
        s, e = start.isoformat(), end.isoformat()
        created = self._run(self._db.table("batches").select("created_at").gte("created_at", s).lt("created_at", e))
        confirmed = self._run(
            self._db.table("batches")
            .select("confirmed_at, model_total, actual_amount")
            .eq("status", "confirmed")
            .gte("confirmed_at", s)
            .lt("confirmed_at", e)
        )
        return {
            "created": [datetime.fromisoformat(r["created_at"]) for r in created.data],
            "confirmed": [{**r, "confirmed_at": datetime.fromisoformat(r["confirmed_at"])} for r in confirmed.data],
        }


def _flatten(row: dict) -> dict:
    """PostgREST returns images(count) as [{"count": n}]."""
    row = dict(row)
    embedded = row.pop("images", None) or [{"count": 0}]
    row["image_count"] = embedded[0]["count"]
    return row


_supabase_repo: SupabaseRepo | None = None
# Demo-only shared store: single-worker, not thread-safe, data lost on restart.
_demo_repo: "InMemoryRepo | None" = None


def storage_mode() -> str:
    """"supabase" | "memory" (demo, lost on restart) | "none" (-> 503)."""
    if is_configured():
        return "supabase"
    return "memory" if settings.demo_memory else "none"


def get_repo() -> Repo:
    """FastAPI dependency. Tests replace it via app.dependency_overrides."""
    global _supabase_repo, _demo_repo
    mode = storage_mode()
    if mode == "none":
        raise RepoUnavailable("database not configured: set SUPABASE_URL and SUPABASE_SECRET_KEY in api/.env")
    if mode == "memory":  # one shared instance, so data survives between requests
        if _demo_repo is None:
            _demo_repo = InMemoryRepo()
        return _demo_repo
    if _supabase_repo is None:
        _supabase_repo = SupabaseRepo(settings.supabase_url, settings.supabase_secret_key)
    return _supabase_repo


# ---- in-memory (tests, mirrors SupabaseRepo) ----


class InMemoryRepo:
    def __init__(self):
        self.batches: dict[str, dict] = {}
        self.images: list[dict] = []
        self.pipes: list[dict] = []
        self.files: dict[str, tuple[bytes, str]] = {}  # storage path -> (bytes, content type); demo: RAM only
        self.now = lambda: datetime.now(UTC)  # tests replace this to place rows on other days

    def create_batch(self, operator_id: str, images: list[dict]) -> str:
        batch_id = str(uuid.uuid4())
        created = self.now()
        image_rows, pipe_rows = _image_rows(batch_id, images)
        for row, path, data, content_type in _files_to_store(image_rows, images):
            self.files[path] = (data, content_type)
            row["storage_path"], row["stored_bytes"] = path, len(data)
        self.batches[batch_id] = {
            "id": batch_id,
            "created_at": created,
            "operator_id": operator_id,
            "do_number": None,
            "status": "draft",
            "model_total": sum(img["model_count"] for img in images),
            "actual_amount": None,
            "notes": None,
            "confirmed_at": None,
        }
        self.images += [{**r, "created_at": created, "excluded": False} for r in image_rows]
        self.pipes += pipe_rows
        return batch_id

    def get_batch(self, batch_id: str) -> dict | None:
        batch_id = _canonical_uuid(batch_id)
        row = self.batches.get(batch_id) if batch_id else None
        if row is None:
            return None
        return {**row, "image_count": sum(1 for i in self.images if i["batch_id"] == batch_id)}

    def image_urls(self, batch_id: str, expires_in: int) -> list[dict]:
        """Demo: data: URLs from RAM (same shape as signed URLs; they do not really expire)."""
        row = self.get_batch(batch_id)
        if row is None:
            raise NotFound(batch_id)

        def data_url(path: str) -> str | None:
            if path not in self.files:
                return None
            data, content_type = self.files[path]
            return f"data:{content_type};base64,{base64.b64encode(data).decode('ascii')}"

        return _url_items([i for i in self.images if i["batch_id"] == row["id"]], data_url)

    def confirm_batch(
        self,
        batch_id: str,
        do_number: str,
        actual_amount: int,
        notes: str,
        image_ids: list[str] | None = None,
        corrections: list[dict] | None = None,
    ) -> dict:
        raw_id, batch_id = batch_id, _canonical_uuid(batch_id)
        row = self.batches.get(batch_id) if batch_id else None
        if row is None:
            raise NotFound(raw_id)
        if row["status"] != "draft":
            raise AlreadyConfirmed(batch_id)
        imgs = [i for i in self.images if i["batch_id"] == batch_id]
        kept = kept_positions(image_ids, [i["position"] for i in imgs])
        check_counted(actual_amount, imgs, kept)
        plan = correction_plan(corrections, imgs, kept)
        for i in imgs:
            i["excluded"] = i["position"] not in kept
        for img, removed, boxes in plan:
            for p in self.pipes:
                if p["image_id"] == img["id"] and p["source"] == "model" and p["position"] in removed:
                    p["removed"] = True
            self.pipes += _added_rows(img["id"], boxes)
        row.update(
            status="confirmed",
            do_number=do_number,
            actual_amount=actual_amount,
            notes=notes,
            confirmed_at=self.now(),
            model_total=sum(i["model_count"] for i in imgs if i["position"] in kept),
        )
        return self.get_batch(batch_id)

    def list_batches(self, status: str | None, q: str, limit: int, offset: int) -> tuple[list[dict], int]:
        rows = list(self.batches.values())
        if status == "flagged":
            rows = [r for r in rows if is_flagged(r)]
        elif status:
            rows = [r for r in rows if r["status"] == status]
        if q := clean_q(q).lower():
            rows = [r for r in rows if q in (r["do_number"] or "").lower() or q in r["operator_id"].lower()]
        rows.sort(key=lambda r: (r["created_at"], r["id"]), reverse=True)
        return [self.get_batch(r["id"]) for r in rows[offset : offset + limit]], len(rows)

    def stats(self, day_start: datetime, day_end: datetime) -> dict:
        def today(row):
            return day_start <= row["created_at"] < day_end

        rows = self.batches.values()
        return {
            "detections_today": sum(1 for r in rows if today(r)),
            "confirmed_total": sum(1 for r in rows if r["status"] == "confirmed"),
            "flagged_total": sum(1 for r in rows if is_flagged(r)),
            "failed_images_today": sum(1 for i in self.images if i["error"] is not None and today(i)),
        }

    def daily_rows(self, start: datetime, end: datetime) -> dict:
        rows = self.batches.values()
        return {
            "created": [r["created_at"] for r in rows if start <= r["created_at"] < end],
            "confirmed": [
                {k: r[k] for k in ("confirmed_at", "model_total", "actual_amount")}
                for r in rows
                if r["status"] == "confirmed" and start <= r["confirmed_at"] < end
            ],
        }
