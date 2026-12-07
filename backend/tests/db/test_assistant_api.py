"""POST /assistant/chat (SPEC §8.2): Groq is replaced by httpx.MockTransport."""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from support import Fakes, ingest

from app.api.v1.assistant import get_http_client
from app.core.config import Settings, get_settings
from app.main import app
from app.models import Machine

URL = "/api/v1/assistant/chat"


def ask(text: str = "Which machine is at risk?", **extra: Any) -> dict[str, Any]:
    return {"messages": [{"role": "user", "content": text}], **extra}


@pytest.fixture
def groq(tmp_path: Any) -> Iterator[list[dict[str, Any]]]:
    """A configured key and a fake Groq; yields the request bodies it received."""
    received: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        received.append(json.loads(request.content))
        return httpx.Response(
            200, json={"model": "fake-llm", "choices": [{"message": {"content": "A"}}]}
        )

    http = httpx.Client(transport=httpx.MockTransport(handler))
    app.dependency_overrides[get_settings] = lambda: Settings(
        groq_api_key="test-key", reports_dir=tmp_path
    )
    app.dependency_overrides[get_http_client] = lambda: http
    yield received
    app.dependency_overrides.pop(get_settings, None)
    app.dependency_overrides.pop(get_http_client, None)


def test_503_without_a_key(client: TestClient) -> None:
    app.dependency_overrides[get_settings] = lambda: Settings(groq_api_key="")
    try:
        r = client.post(URL, json=ask())
    finally:
        app.dependency_overrides.pop(get_settings, None)

    assert r.status_code == 503
    assert r.json() == {"detail": "Assistant is not configured"}


def test_answer_with_the_live_snapshot(
    client: TestClient, fakes: Fakes, machine: Machine, groq: list[dict[str, Any]]
) -> None:
    ingest(client, machine.id)

    r = client.post(URL, json=ask(machine_id=machine.id))

    assert r.status_code == 200, r.text
    body = r.json()
    assert body["answer"] == "A"
    assert "language" not in body
    assert body["model"] == "fake-llm"
    assert body["context_at"]
    assert "fleet KPIs" in body["sources"]
    assert f"machine {machine.code}" in body["sources"]
    assert any(s.startswith("recommendation ") for s in body["sources"])
    [sent] = groq
    system, user = sent["messages"]
    assert system["role"] == "system" and machine.code in system["content"]
    assert "Reply in Slovak if the user" in system["content"]
    assert user == {"role": "user", "content": "Which machine is at risk?"}


def test_answer_is_normalized(
    client: TestClient, machine: Machine, tmp_path: Any
) -> None:
    """chat() applies normalize_answer: a non-breaking hyphen becomes '-'."""
    content = "CNC‑02 is at risk."

    def handler(request: httpx.Request) -> httpx.Response:
        message = {"message": {"content": content}}
        return httpx.Response(200, json={"model": "fake-llm", "choices": [message]})

    http = httpx.Client(transport=httpx.MockTransport(handler))
    app.dependency_overrides[get_settings] = lambda: Settings(
        groq_api_key="test-key", reports_dir=tmp_path
    )
    app.dependency_overrides[get_http_client] = lambda: http
    try:
        r = client.post(URL, json=ask())
    finally:
        app.dependency_overrides.pop(get_settings, None)
        app.dependency_overrides.pop(get_http_client, None)
        http.close()

    assert "‑" in content
    assert r.status_code == 200, r.text
    assert r.json()["answer"] == "CNC-02 is at risk."


def test_history_is_forwarded(
    client: TestClient, machine: Machine, groq: list[dict[str, Any]]
) -> None:
    messages = [
        {"role": "user", "content": "Hi"},
        {"role": "assistant", "content": "Hello"},
        {"role": "user", "content": "Status?"},
    ]
    r = client.post(URL, json={"messages": messages})

    assert r.status_code == 200, r.text
    assert groq[0]["messages"][1:] == messages


def test_422_too_many_messages(client: TestClient, groq: list[dict[str, Any]]) -> None:
    msgs = [{"role": "user", "content": "x"}] * 11
    assert client.post(URL, json={"messages": msgs}).status_code == 422
    assert groq == []


def test_422_last_message_from_the_assistant(
    client: TestClient, groq: list[dict[str, Any]]
) -> None:
    msgs = [
        {"role": "user", "content": "x"},
        {"role": "assistant", "content": "y"},
    ]
    assert client.post(URL, json={"messages": msgs}).status_code == 422


def test_404_unknown_machine(
    client: TestClient, machine: Machine, groq: list[dict[str, Any]]
) -> None:
    r = client.post(URL, json=ask(machine_id=999_999))

    assert r.status_code == 404
    assert "detail" in r.json()
    assert groq == []


SECRET_KEY = "gsk-secret-test-key"


def _post_with_failing_groq(
    client: TestClient, tmp_path: Any, handler: Any
) -> httpx.Response:
    """POST a question while Groq is replaced by `handler`."""
    http = httpx.Client(transport=httpx.MockTransport(handler))
    app.dependency_overrides[get_settings] = lambda: Settings(
        groq_api_key=SECRET_KEY, reports_dir=tmp_path
    )
    app.dependency_overrides[get_http_client] = lambda: http
    try:
        return client.post(URL, json=ask())
    finally:
        app.dependency_overrides.pop(get_settings, None)
        app.dependency_overrides.pop(get_http_client, None)
        http.close()


def test_429_when_groq_is_rate_limited(
    client: TestClient, machine: Machine, tmp_path: Any
) -> None:
    r = _post_with_failing_groq(
        client, tmp_path, lambda request: httpx.Response(429, json={"error": "slow"})
    )

    assert r.status_code == 429
    body = r.json()
    assert set(body) == {"detail"} and body["detail"]
    assert SECRET_KEY not in r.text


def test_502_when_groq_fails(
    client: TestClient, machine: Machine, tmp_path: Any
) -> None:
    r = _post_with_failing_groq(
        client, tmp_path, lambda request: httpx.Response(500, text="boom")
    )

    assert r.status_code == 502
    body = r.json()
    assert set(body) == {"detail"} and body["detail"]
    assert SECRET_KEY not in r.text


def test_502_when_groq_times_out(
    client: TestClient, machine: Machine, tmp_path: Any
) -> None:
    def timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    r = _post_with_failing_groq(client, tmp_path, timeout)

    assert r.status_code == 502
    body = r.json()
    assert set(body) == {"detail"} and body["detail"]
    assert SECRET_KEY not in r.text
