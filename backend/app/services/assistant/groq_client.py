"""Minimal client of Groq's OpenAI-compatible chat completions API."""

from __future__ import annotations

from typing import Any

import httpx

from app.core.config import Settings
from app.services.errors import TooManyRequestsError, UnavailableError, UpstreamError

TEMPERATURE = 0.2
MAX_TOKENS = 500


def complete(
    settings: Settings,
    messages: list[dict[str, str]],
    http_client: httpx.Client | None = None,
) -> tuple[str, str, bool]:
    """One chat completion: returns (answer, model id, truncated); no key logging."""
    if not settings.groq_api_key:
        raise UnavailableError("Assistant is not configured")
    url = f"{settings.groq_base_url.rstrip('/')}/chat/completions"
    payload: dict[str, Any] = {
        "model": settings.groq_model,
        "messages": messages,
        "temperature": TEMPERATURE,
        "max_tokens": MAX_TOKENS,
    }
    if settings.assistant_reasoning_effort:
        payload["reasoning_effort"] = settings.assistant_reasoning_effort
    headers = {"Authorization": f"Bearer {settings.groq_api_key}"}
    client = http_client or httpx.Client()
    try:
        response = client.post(
            url, json=payload, headers=headers, timeout=settings.assistant_timeout_s
        )
    except httpx.HTTPError as exc:
        # str(exc) may contain the URL but never the headers
        raise UpstreamError(
            f"The language model is unreachable ({type(exc).__name__})"
        ) from None
    finally:
        if http_client is None:
            client.close()
    if response.status_code == 429:
        raise TooManyRequestsError(
            "The language model is rate limited, try again shortly"
        )
    if response.status_code >= 400:
        raise UpstreamError(f"The language model returned HTTP {response.status_code}")
    try:
        body = response.json()
        answer = body["choices"][0]["message"]["content"]
        model = body.get("model") or settings.groq_model
        truncated = body["choices"][0].get("finish_reason") == "length"
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        raise UpstreamError(
            "The language model returned a malformed response"
        ) from None
    if not isinstance(answer, str) or not answer.strip():
        raise UpstreamError("The language model returned an empty answer")
    return answer.strip(), str(model), truncated
