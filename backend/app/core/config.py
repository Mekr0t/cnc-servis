"""Application settings from environment variables (SPEC §8)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        extra="ignore",
        hide_input_in_errors=True,  # keeps the secrets out of the logs
    )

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

    # Sign-in (SPEC §3). On unless it is switched off, e.g. by docker-compose.yml
    # for local development, so that a forgotten variable cannot open the API.
    auth_enabled: bool = True
    # The web pages that may send changes: comma-separated origins.
    trusted_origins: str = "http://localhost:8080,http://localhost:5173"
    session_cookie_secure: bool = True  # only over HTTPS
    # Bearer token of the simulator; empty = the simulator cannot sign in.
    simulator_token: str = ""

    @field_validator("simulator_token")
    @classmethod
    def _not_guessable(cls, value: str) -> str:
        if value and len(value) < 32:
            raise ValueError("SIMULATOR_TOKEN needs at least 32 characters")
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return _split(self.cors_origins)

    @property
    def trusted_origin_list(self) -> list[str]:
        return _split(self.trusted_origins)


def _split(value: str) -> list[str]:
    return [o.strip() for o in value.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
