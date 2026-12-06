"""Simulated failures (ARCH-09, SPEC §6): offline + corrective work order."""

from __future__ import annotations

from fastapi.testclient import TestClient
from support import Fakes, ingest

from app.models import Machine

API = "/api/v1"


def _fail(client: TestClient, machine: Machine, mode: str = "HDF") -> dict:
    r = client.post(f"{API}/machines/{machine.id}/events", json={"mode": mode})
    assert r.status_code == 201, r.text
    return r.json()


def _status(client: TestClient, machine: Machine) -> str:
    return client.get(f"{API}/machines/{machine.id}").json()["status"]


def test_a_failure_takes_the_machine_offline_with_a_corrective_work_order(
    client: TestClient, machine: Machine
) -> None:
    event = _fail(client, machine, "OSF")

    assert (event["type"], event["mode"], event["machine_id"]) == (
        "failure",
        "OSF",
        machine.id,
    )
    assert _status(client, machine) == "offline"
    [wo] = client.get(f"{API}/work-orders?machine_id={machine.id}").json()
    assert (wo["kind"], wo["priority"], wo["action_code"]) == (
        "corrective",
        "P1",
        "EMERGENCY_STOP",
    )
    assert wo["recommendation_id"] is None
    assert "OSF" in wo["notes"]


def test_readings_do_not_bring_an_offline_machine_back(
    client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    _fail(client, machine)

    ingest(client, machine.id)

    assert _status(client, machine) == "offline"


def test_completing_the_corrective_work_order_brings_the_machine_back(
    client: TestClient, machine: Machine
) -> None:
    _fail(client, machine)
    [wo] = client.get(f"{API}/work-orders?machine_id={machine.id}").json()

    client.post(f"{API}/work-orders/{wo['id']}/complete", json={"actual_cost_eur": 900})

    assert _status(client, machine) == "ok"


def test_a_second_failure_of_an_offline_machine_is_409(
    client: TestClient, machine: Machine
) -> None:
    _fail(client, machine)

    r = client.post(f"{API}/machines/{machine.id}/events", json={"mode": "PWF"})

    assert r.status_code == 409
    assert len(client.get(f"{API}/work-orders?machine_id={machine.id}").json()) == 1


def test_a_failure_of_an_unknown_machine_is_404(client: TestClient) -> None:
    r = client.post(f"{API}/machines/999999/events", json={"mode": "HDF"})
    assert r.status_code == 404


def test_another_work_order_does_not_bring_a_failed_machine_back(
    client: TestClient, machine: Machine
) -> None:
    _fail(client, machine)
    other = client.post(
        f"{API}/work-orders",
        json={
            "machine_id": machine.id,
            "action_code": "MONITOR",
            "kind": "inspection",
            "priority": "P4",
        },
    ).json()

    client.post(f"{API}/work-orders/{other['id']}/complete", json={})

    assert _status(client, machine) == "offline"
