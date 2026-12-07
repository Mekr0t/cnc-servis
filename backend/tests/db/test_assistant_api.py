"""POST /assistant/chat (SPEC §8.2): Groq is replaced by httpx.MockTransport."""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from support import Fakes, ingest

from app.api.v1.assistant import get_http_client
from app.core.config import Settings, get_settings
from app.main import app
from app.models import ActionCatalog, Machine, Prediction, Recommendation, WorkOrder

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


def _answer_handler(content: str, finish_reason: str = "stop") -> Any:
    def handler(request: httpx.Request) -> httpx.Response:
        choice = {"message": {"content": content}, "finish_reason": finish_reason}
        return httpx.Response(200, json={"model": "fake-llm", "choices": [choice]})

    return handler


def _post_with(
    client: TestClient, tmp_path: Any, handler: Any, body: dict[str, Any]
) -> httpx.Response:
    http = httpx.Client(transport=httpx.MockTransport(handler))
    app.dependency_overrides[get_settings] = lambda: Settings(
        groq_api_key="test-key", reports_dir=tmp_path
    )
    app.dependency_overrides[get_http_client] = lambda: http
    try:
        return client.post(URL, json=body)
    finally:
        app.dependency_overrides.pop(get_settings, None)
        app.dependency_overrides.pop(get_http_client, None)
        http.close()


def test_long_answer_fits_back_as_history(
    client: TestClient, machine: Machine, tmp_path: Any
) -> None:
    long_answer = "word " * 320  # 1,600 characters, more than a user may write
    first = _post_with(client, tmp_path, _answer_handler(long_answer), ask())
    assert first.status_code == 200, first.text
    answer = first.json()["answer"]
    assert len(answer) > 1000

    history = [
        {"role": "user", "content": "Which machine is at risk?"},
        {"role": "assistant", "content": answer},
        {"role": "user", "content": "And the next one?"},
    ]
    second = _post_with(client, tmp_path, _answer_handler("B"), {"messages": history})

    assert second.status_code == 200, second.text
    assert second.json()["answer"] == "B"


def test_422_user_message_over_1000_characters(
    client: TestClient, groq: list[dict[str, Any]]
) -> None:
    assert client.post(URL, json=ask("x" * 1001)).status_code == 422
    assert client.post(URL, json=ask("x" * 1000)).status_code == 200
    msgs = [
        {"role": "assistant", "content": "y" * 4001},
        {"role": "user", "content": "x"},
    ]
    assert client.post(URL, json={"messages": msgs}).status_code == 422


def test_truncated_flag(client: TestClient, machine: Machine, tmp_path: Any) -> None:
    cut = _post_with(client, tmp_path, _answer_handler("Half a", "length"), ask())
    full = _post_with(client, tmp_path, _answer_handler("Whole."), ask())

    assert cut.json()["truncated"] is True
    assert full.json()["truncated"] is False


def test_db_is_released_before_groq_is_called(
    client: TestClient, db: Session, machine: Machine, tmp_path: Any
) -> None:
    states: list[bool] = []

    def handler(request: httpx.Request) -> httpx.Response:
        states.append(db.in_transaction())
        return _answer_handler("A")(request)

    r = _post_with(client, tmp_path, handler, ask())

    assert r.status_code == 200, r.text
    assert states == [False]


def _system_snapshot(received: list[dict[str, Any]]) -> dict[str, Any]:
    system = received[-1]["messages"][0]["content"]
    open_tag = "\n<snapshot>\n"
    start = system.rindex(open_tag) + len(open_tag)
    return json.loads(system[start : system.rindex("\n</snapshot>")])


def test_old_open_work_order_is_counted_among_many_closed(
    client: TestClient,
    db: Session,
    fakes: Fakes,
    machine: Machine,
    groq: list[dict[str, Any]],
) -> None:
    ingest(client, machine.id)
    reco = db.scalars(select(Recommendation)).first()
    assert reco is not None
    base = dict(
        machine_id=machine.id,
        action_code=reco.action_code,
        kind="inspection",
        priority="P3",
    )
    old = WorkOrder(**base, status="new", notes="old open")
    db.add(old)
    db.flush()
    db.add_all(WorkOrder(**base, status="done") for _ in range(50))
    db.flush()

    r = client.post(URL, json=ask())

    assert r.status_code == 200, r.text
    work_orders = _system_snapshot(groq)["work_orders"]
    assert work_orders["open_total"] == 1
    columns = work_orders["columns"]
    ids = [row[columns.index("id")] for row in work_orders["rows"]]
    assert old.id in ids


def test_old_p1_recommendation_survives_many_newer_ones(
    client: TestClient,
    db: Session,
    fakes: Fakes,
    machine: Machine,
    groq: list[dict[str, Any]],
) -> None:
    ingest(client, machine.id)
    template = db.scalars(select(Recommendation)).first()
    assert template is not None
    prediction = db.get(Prediction, template.prediction_id)
    assert prediction is not None
    for r in db.scalars(select(Recommendation)):
        r.status = "rejected"
    db.flush()

    def reco(priority: str, pair: tuple[int, str]) -> Recommendation:
        r = Recommendation(
            prediction_id=prediction.id,
            machine_id=pair[0],
            action_code=pair[1],
            priority=priority,
            risk_eur=100,
            action_cost_eur=10,
            net_benefit_eur=90,
            deadline_at=template.deadline_at,
            rationale="r",
            factors=template.factors,
            is_primary=False,
            status="proposed",
        )
        db.add(r)
        db.flush()
        return r

    # one open recommendation per (machine, action) pair: 6 x 8 are available
    pairs = iter(
        (m.id, a)
        for m in db.scalars(select(Machine))
        for a in db.scalars(select(ActionCatalog.code))
    )
    p1 = reco("P1", next(pairs))
    for _ in range(35):
        reco("P3", next(pairs))

    r = client.post(URL, json=ask())

    assert r.status_code == 200, r.text
    recos = _system_snapshot(groq)["recommendations"]
    columns = recos["columns"]
    ids = [row[columns.index("id")] for row in recos["rows"]]
    assert recos["total"] == 36
    assert ids[0] == p1.id
