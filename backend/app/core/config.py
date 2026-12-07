"""Application settings from environment variables (SPEC §8)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    database_url: str = "postgresql+psycopg://cnc:cnc@localhost:5433/cnc"
    model_dir: Path = Path("/models/current")
    # metrics.json and eda.json of the training (GET /models, /analytics/dataset)
    reports_dir: Path = Path("/reports")
    # Comma-separated list of allowed origins (the Vite dev server by default).
    cors_origins: str = "http://localhost:5173"
    log_level: str = "info"
    # AI assistant on Groq (SPEC §8.2). Empty = not configured (503).
    groq_api_key: str | None = None
    groq_model: str = "openai/gpt-oss-120b"
    groq_base_url: str = "https://api.groq.com/openai/v1"
    assistant_timeout_s: float = 20.0
    # reasoning models only (gpt-oss): low|medium|high; empty = not sent
    assistant_reasoning_effort: str | None = "low"

    @field_validator("assistant_reasoning_effort")
    @classmethod
    def _blank_effort_is_none(cls, v: str | None) -> str | None:
        return (v or "").strip() or None

    @field_validator("groq_api_key")
    @classmethod
    def _blank_key_is_none(cls, v: str | None) -> str | None:
        return (v or "").strip() or None

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
