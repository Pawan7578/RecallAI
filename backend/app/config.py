"""Environment-based configuration (python-dotenv)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[1]
# Real environment variables always win over .env files.
load_dotenv(BASE_DIR.parent / ".env")
load_dotenv(BASE_DIR / ".env")
os.environ.setdefault("ANONYMIZED_TELEMETRY", "False")  # silence Chroma telemetry
import logging  # noqa: E402

logging.getLogger("chromadb.telemetry.product.posthog").setLevel(logging.CRITICAL)


def _path(name: str, default: str) -> Path:
    p = Path(os.getenv(name, default))
    return p if p.is_absolute() else (BASE_DIR / p).resolve()


def _normalize_db_url(url: str) -> str:
    # Cloud providers (Render, Railway, Heroku, etc.) often inject postgres:// or postgresql://
    if url.startswith("postgres://"):
        return "postgresql+psycopg2://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg2://" + url[len("postgresql://") :]
    return url


@dataclass(frozen=True)
class Settings:
    database_url: str
    gemini_api_key: str
    gemini_model: str
    transcription_model: str
    gemini_timeout_s: int
    embedding_model: str
    embedding_device: str
    chroma_dir: Path
    upload_dir: Path
    eval_dir: Path
    max_upload_mb: int
    chunk_target_tokens: int
    chunk_max_tokens: int
    chunk_overlap_ratio: float
    retrieval_top_k: int
    relevance_threshold: float
    cors_origins: tuple[str, ...]
    cors_origin_regex: str
    yt_cookies: str
    log_level: str

    @classmethod
    def from_env(cls) -> "Settings":
        g = os.getenv
        raw_cors = g("CORS_ORIGINS", "*")
        origins = tuple(o.strip().rstrip("/") for o in raw_cors.split(",") if o.strip()) or ("*",)
        return cls(
            database_url=_normalize_db_url(g("DATABASE_URL", "postgresql+psycopg2://recallai:recallai@localhost:5432/recallai").strip()),
            gemini_api_key=g("GEMINI_API_KEY", "").strip(),
            gemini_model=g("GEMINI_MODEL", "gemini-3.5-flash-lite").strip(),
            transcription_model=g("TRANSCRIPTION_MODEL", "gemini-3-flash-preview").strip(),
            gemini_timeout_s=int(g("GEMINI_TIMEOUT_SECONDS", "600")),
            embedding_model=g("EMBEDDING_MODEL", "intfloat/multilingual-e5-base").strip(),
            embedding_device=g("EMBEDDING_DEVICE", "cpu").strip(),
            chroma_dir=_path("CHROMA_DIR", "data/chroma"),
            upload_dir=_path("UPLOAD_DIR", "data/uploads"),
            eval_dir=_path("EVAL_DIR", "evaluation/data"),
            max_upload_mb=int(g("MAX_UPLOAD_MB", "100")),
            chunk_target_tokens=int(g("CHUNK_TARGET_TOKENS", "400")),
            chunk_max_tokens=int(g("CHUNK_MAX_TOKENS", "500")),
            chunk_overlap_ratio=float(g("CHUNK_OVERLAP_RATIO", "0.12")),
            retrieval_top_k=int(g("RETRIEVAL_TOP_K", "5")),
            relevance_threshold=float(g("RELEVANCE_THRESHOLD", "0.68")),
            cors_origins=origins,
            cors_origin_regex=g("CORS_ORIGIN_REGEX", "").strip(),
            yt_cookies=g("YT_COOKIES", "").strip(),
            log_level=g("LOG_LEVEL", "INFO").strip(),
        )


@lru_cache
def get_settings() -> Settings:
    return Settings.from_env()
