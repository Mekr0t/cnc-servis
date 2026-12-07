"""Read-only AI assistant (SPEC §8.2)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Any

import httpx
from fastapi import APIRouter, Depends, status

from app.api.v1.common import NOT_FOUND, AppSettings, Db
from app.schemas.assistant import ChatRequest, ChatResponse
from app.schemas.common import ErrorResponse
from app.services.assistant import service

router = APIRouter()

CHAT_ERRORS: dict[int | str, dict[str, Any]] = {
    **NOT_FOUND,
    status.HTTP_429_TOO_MANY_REQUESTS: {
        "model": ErrorResponse,
        "description": "The language model is rate limited",
    },
    status.HTTP_502_BAD_GATEWAY: {
        "model": ErrorResponse,
        "description": "The language model failed, timed out or answered nonsense",
    },
    status.HTTP_503_SERVICE_UNAVAILABLE: {
        "model": ErrorResponse,
        "description": "The assistant is not configured (no GROQ_API_KEY)",
    },
}


def get_http_client() -> httpx.Client | None:
    """The HTTP client for Groq; None = a short-lived default one. Tests override."""
    return None


HttpClient = Annotated[httpx.Client | None, Depends(get_http_client)]


@router.post(
    "/assistant/chat",
    response_model=ChatResponse,
    responses=CHAT_ERRORS,
    tags=["assistant"],
)
def chat(
    body: ChatRequest, db: Db, settings: AppSettings, http_client: HttpClient
) -> Any:
    """Answers a question about the live state of the system. Read-only: it cannot
    change anything. One LLM call with a snapshot of the data; nothing is stored."""
    return service.chat(db, settings, body, datetime.now(UTC), http_client)
