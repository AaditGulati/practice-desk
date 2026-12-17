"""Application settings loaded from environment / .env."""

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_SESSION_SECRET = "change-me-in-production-use-long-random-string"


def normalize_database_url(url: str) -> str:
    """Hosted Postgres providers hand out postgres:// or postgresql:// URLs; the app uses psycopg 3."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    ENV: str = "development"
    DATABASE_URL: str = "postgresql+psycopg://postgres:postgres@localhost:5432/practicedesk"
    SESSION_SECRET: str = DEFAULT_SESSION_SECRET
    STORAGE_DIR: str = str(Path(__file__).resolve().parents[2] / "storage")
    # "local" writes under STORAGE_DIR; "database" keeps file bytes in Postgres for hosts with ephemeral disks
    STORAGE_BACKEND: str = "local"

    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Session
    SESSION_COOKIE_NAME: str = "pd_session"
    SESSION_TTL_HOURS: int = 72

    # Limits
    MAX_FILE_BYTES: int = 25 * 1024 * 1024
    MAX_PAGES: int = 50
    MAX_PDFS_PER_WORKSPACE: int = 50
    MAX_IMAGE_LONG_EDGE: int = 8000
    OCR_DPI: int = 200
    JOB_MAX_ATTEMPTS: int = 3
    JOB_LEASE_SECONDS: int = 600

    # Retrieval cache
    RETRIEVAL_CACHE_SIZE: int = 256
    RETRIEVAL_CACHE_TTL_SECONDS: int = 3600
    RETRIEVER_VERSION: str = "v1"

    # OCR / Tesseract
    TESSERACT_CMD: str | None = None
    TESSDATA_PREFIX: str | None = None

    # Optional LLM
    OPENAI_API_KEY: str | None = None
    OPENAI_BASE_URL: str = "https://api.openai.com/v1"
    OPENAI_MODEL: str = "gpt-4o-mini"

    # Test-only failure injection
    FAIL_INJECT_TOKEN: str | None = None
    # Operator access to platform-wide /api/metrics outside development
    METRICS_TOKEN: str | None = None

    # Worker
    WORKER_POLL_SECONDS: float = 1.0
    WORKER_ID: str | None = None
    # Run the job worker as a thread inside the API process (single-service hosting tiers)
    EMBEDDED_WORKER: bool = False

    @field_validator("DATABASE_URL", mode="after")
    @classmethod
    def _normalize_database_url(cls, v: str) -> str:
        return normalize_database_url(v)

    @field_validator("STORAGE_BACKEND", mode="after")
    @classmethod
    def _check_storage_backend(cls, v: str) -> str:
        v = v.lower()
        if v not in {"local", "database"}:
            raise ValueError("STORAGE_BACKEND must be 'local' or 'database'")
        return v

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def _strip_origins(cls, v: object) -> object:
        return v

    @model_validator(mode="after")
    def _require_real_secret_outside_development(self) -> "Settings":
        if not self.is_development and (self.SESSION_SECRET == DEFAULT_SESSION_SECRET or len(self.SESSION_SECRET) < 32):
            raise ValueError("SESSION_SECRET must be set to a random value of at least 32 characters outside development")
        return self

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def is_development(self) -> bool:
        return self.ENV.lower() in {"development", "dev", "test", "local"}


@lru_cache
def get_settings() -> Settings:
    return Settings()
