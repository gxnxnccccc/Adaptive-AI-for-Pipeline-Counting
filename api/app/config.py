from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

API_DIR = Path(__file__).resolve().parents[1]  # api/


class Settings(BaseSettings):
    # protected_namespaces=(): future-proofing for the `model_path` field (pydantic 2.14 does not warn without it)
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", protected_namespaces=())

    cors_origins: list[str] = ["http://localhost:5173"]
    supabase_url: str = ""
    supabase_secret_key: str = ""
    supabase_bucket: str = "pipe-images"
    demo_memory: bool = False  # DEMO_MEMORY=true: keep data in RAM when no Supabase keys (Docker demo)
    max_files_per_request: int = 10
    max_file_bytes: int = 15 * 1024 * 1024
    signed_url_seconds: int = 600  # SIGNED_URL_SECONDS: lifetime of photo URLs from GET /api/counts/{id}/images
    # Stored photo (m5-close C5): re-encode before storing; the detector still gets the received bytes.
    store_format: Literal["jpeg", "webp", "original"] = "jpeg"  # STORE_FORMAT: D4 jpeg (provisional); original = as received
    store_quality: int = Field(80, ge=1, le=100)  # STORE_QUALITY: 1-100 checked here, OpenCV would clamp silently

    # Detector: set by the launcher env, never in api/.env (pytest reads that file too).
    detector: Literal["mock", "yolo"] = "mock"  # DETECTOR: mock (OpenCV, default) or yolo (needs best.pt + ultralytics)
    model_path: Path = (API_DIR / ".." / "models" / "best.pt").resolve()  # MODEL_PATH: YOLO weights (gitignored)
    # DETECTOR_CONF: YOLO confidence cut-off 0-1. 0.25 = Ultralytics default, provisional, Tang 2026-12-10
    # (0.95 gave count 0 on real photos); final value from YOLO Task 4.
    detector_conf: float = Field(0.45, ge=0, le=1)  # lowest counting error on valid, YOLO26s run 2026-12-12 (ml/count_eval.py)
    # DETECTOR_IMGSZ: YOLO inference size, multiple of 32. 1280 (Tang 2026-12-11, model trained at 640): on the
    # 5 samples 640 found ~200 fewer boxes on the biggest load (538 vs 746) with lower conf; at 1280 v8 and v6
    # agree within ~1% and conf 0.25 vs 0.5 barely moves the count. Cost: ~0.33-0.50 s/photo warm on CPU
    # end-to-end (1108x1477 / 3060x4080 photos) vs ~0.09 s predict-only at 640.
    detector_imgsz: int = Field(1280, ge=320, le=2048)
    detector_max_det: int = 2000  # DETECTOR_MAX_DET: max boxes per image; the dataset has photos with ~1,560 pipes

    @field_validator("detector_imgsz")
    @classmethod
    def _imgsz_stride(cls, v: int) -> int:
        if v % 32:
            raise ValueError("must be a multiple of 32 (YOLO stride)")
        return v


settings = Settings()
