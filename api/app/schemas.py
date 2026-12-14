from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, FiniteFloat, StringConstraints, field_validator

from app.repo import is_flagged


class ModelStatus(BaseModel):
    name: str  # from the model's settings file; "unknown" = no file
    status: Literal["up", "down"]  # down = the last detection failed
    error: str | None  # error type of that detection; details are in the API log
    conf: float  # confidence threshold in use
    imgsz: int


class Health(BaseModel):
    status: Literal["ok", "degraded"]  # degraded = at least one model is down
    storage: Literal["supabase", "memory", "none"]
    detector: Literal["mock", "yolo"]  # mock = stand-in for demos, counts are not from a real model
    models_total: int  # real models in use; 0 with the mock
    models_up: int
    models: list[ModelStatus]


class Pipe(BaseModel):
    box: list[int]  # TODO(contract): format/units still OPEN (mock: pixels, [x,y,w,h])
    confidence: float
    label: str | None = None  # YOLO class name (not stored); mock gives none. TODO(contract): which classes are pipes?


class Quality(BaseModel):
    brightness: str  # "dark" | "ok" | "bright"


class ImageResult(BaseModel):
    image_id: str
    filename: str
    count: int | None = None
    crop_box: list[int] | None = None
    pipes: list[Pipe] = []  # list index = pipe index used by confirm `corrections[].removed`
    quality: Quality | None = None
    original_bytes: int
    # stored_bytes is not in the upload response: it lives on the images row (api-contract "Image storage")
    error: str | None = None


class CountsResponse(BaseModel):
    batch_id: str  # DB uuid of the saved draft batch
    images: list[ImageResult]


class ImageUrl(BaseModel):
    image_id: str  # `img_<n>`, same ids as the upload response
    filename: str
    url: str | None  # short-lived signed URL (memory demo: data: URL); null = photo not stored
    expires_in: int  # seconds the url stays valid (settings.signed_url_seconds)


class ImageUrlsResponse(BaseModel):
    items: list[ImageUrl]  # upload order


Text64 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]

# TODO(contract): box format still OPEN; added boxes use the same [x, y, w, h] as model boxes
Box = tuple[FiniteFloat, FiniteFloat, FiniteFloat, FiniteFloat]


class ImageCorrection(BaseModel):
    image_id: str  # `img_<n>` from the upload response; must be a kept photo
    # Boxes the operator added -> pipes with source "user_added", confidence null.
    added: Annotated[list[Box], Field(max_length=500)] = []
    # Indexes into that image's `pipes[]` from the upload response (0-based) -> removed = true.
    removed: Annotated[list[Annotated[int, Field(ge=0)]], Field(max_length=3000)] = []  # = DETECTOR_MAX_DET

    @field_validator("added")
    @classmethod
    def _positive_size(cls, boxes: list[Box]) -> list[Box]:
        if any(w <= 0 or h <= 0 for _, _, w, h in boxes):
            raise ValueError("box width and height must be > 0")
        return boxes

    @field_validator("removed")
    @classmethod
    def _unique(cls, idx: list[int]) -> list[int]:
        if len(set(idx)) != len(idx):
            raise ValueError("duplicate pipe index")
        return idx


class ConfirmRequest(BaseModel):
    do_number: Text64  # TODO(contract): DO number format still OPEN, any non-empty text for now
    actual_amount: int = Field(ge=0, le=100_000)  # a huge typo blanks the dashboard
    notes: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    # Kept photos (`img_<n>` ids from the upload response). Omitted = keep all; the rest are marked excluded.
    image_ids: Annotated[list[str], Field(min_length=1, max_length=10)] | None = None
    # Per-box corrections (training data). Omitted = none. Does not change actual_amount or model_total.
    corrections: Annotated[list[ImageCorrection], Field(max_length=10)] | None = None

    @field_validator("corrections")
    @classmethod
    def _one_entry_per_image(cls, items: list[ImageCorrection] | None) -> list[ImageCorrection] | None:
        ids = [c.image_id for c in items or []]
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate image_id in corrections")
        return items


class BatchRecord(BaseModel):
    batch_id: str
    created_at: datetime
    operator_id: str
    do_number: str | None
    image_count: int
    model_total: int
    actual_amount: int | None
    variance: int | None  # actual_amount - model_total, null until confirmed
    status: Literal["draft", "confirmed"]
    flagged: bool  # confirmed and actual_amount != model_total
    notes: str | None
    confirmed_at: datetime | None

    @classmethod
    def from_row(cls, row: dict) -> "BatchRecord":
        confirmed = row["status"] == "confirmed"
        return cls(
            batch_id=str(row["id"]),
            variance=row["actual_amount"] - row["model_total"] if confirmed else None,
            flagged=is_flagged(row),
            **{k: row[k] for k in cls.model_fields if k in row and k not in ("variance", "flagged")},
        )
