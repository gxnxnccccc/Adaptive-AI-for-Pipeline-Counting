from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

API_DIR = Path(__file__).resolve().parents[1]  # Tang/api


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
    detector_conf: float = Field(0.25, ge=0, le=1)
    detector_imgsz: int = 640  # DETECTOR_IMGSZ: YOLO inference size (model trained at 640)
    detector_max_det: int = 1000  # DETECTOR_MAX_DET: max boxes per image (Ultralytics default 300 caps big stacks)


settings = Settings()
