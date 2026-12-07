"""Groq client against httpx.MockTransport."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from app.core.config import Settings
from app.services.assistant.groq_client import complete
from app.services.errors import TooManyRequestsError, UnavailableError, UpstreamError

SETTINGS = Settings(groq_api_key="secret-key", groq_model="m-1", assistant_timeout_s=3)
MESSAGES = [{"role": "system", "content": "sys"}, {"role": "user", "content": "hi"}]


def client(handler: Any) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_request_and_answer() -> None:
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["authorization"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200, json={"model": "m-1-x", "choices": [{"message": {"content": " ok "}}]}
        )

    assert complete(SETTINGS, MESSAGES, client(handler)) == ("ok", "m-1-x", False)
    assert seen["url"] == "https://api.groq.com/openai/v1/chat/completions"
    assert seen["auth"] == "Bearer secret-key"
    assert seen["body"] == {
        "model": "m-1",
        "messages": MESSAGES,
        "temperature": 0.2,
        "max_tokens": 500,
        "reasoning_effort": "low",
    }


def test_reasoning_effort_can_be_switched_off() -> None:
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

    settings = Settings(groq_api_key="k", assistant_reasoning_effort="")
    assert settings.assistant_reasoning_effort is None
    complete(settings, MESSAGES, client(handler))
    assert "reasoning_effort" not in seen["body"]


def test_not_configured() -> None:
    with pytest.raises(UnavailableError, match="not configured"):
        complete(Settings(groq_api_key=""), MESSAGES, client(lambda r: None))  # type: ignore[arg-type,return-value]


def test_rate_limit() -> None:
    with pytest.raises(TooManyRequestsError):
        complete(SETTINGS, MESSAGES, client(lambda r: httpx.Response(429)))


def test_http_error_does_not_leak_the_key() -> None:
    with pytest.raises(UpstreamError) as e:
        complete(
            SETTINGS, MESSAGES, client(lambda r: httpx.Response(500, text="secret-key"))
        )
    assert "secret-key" not in str(e.value)


def test_timeout() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(UpstreamError):
        complete(SETTINGS, MESSAGES, client(handler))


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, text="not json"),
        httpx.Response(200, json={"choices": []}),
        httpx.Response(200, json={"choices": [{"message": {"content": "  "}}]}),
        httpx.Response(200, json={"choices": [{"message": {"content": ""}}]}),
        httpx.Response(200, json={"choices": [{"message": {"content": None}}]}),
    ],
)
def test_malformed(response: httpx.Response) -> None:
    with pytest.raises(UpstreamError):
        complete(SETTINGS, MESSAGES, client(lambda r: response))


def test_finish_reason_length_means_truncated() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        choice = {"message": {"content": "cut"}, "finish_reason": "length"}
        return httpx.Response(200, json={"choices": [choice]})

    assert complete(SETTINGS, MESSAGES, client(handler)) == ("cut", "m-1", True)
