"""Machine records: register, edit, archive (SPEC §3, "Machine records")."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from support import OVERHEAT, Fakes, ingest, recos

from app.models import Customer, Machine
from app.schemas.recommendations import RecommendationStatus

API = "/api/v1"


def _input(customer: Customer, **changes: Any) -> dict[str, Any]:
    return {
        "customer_id": customer.id,
        "code": "CNC-07",
        "name": "Mill 7",
        "model": "VF-2",
        "criticality": "C",
        "quality_variant": "L",
        "installed_at": "2025-02-01",
    } | changes


@pytest.fixture
def customer(machine: Machine) -> Customer:
    return machine.customer


def _register(client: TestClient, customer: Customer, **changes: Any) -> dict[str, Any]:
    r = client.post(f"{API}/machines", json=_input(customer, **changes))
    assert r.status_code == 201, r.text
    return r.json()


def _open_work_order(client: TestClient, machine_id: int) -> dict[str, Any]:
    r = client.post(
        f"{API}/work-orders",
        json={
            "machine_id": machine_id,
            "action_code": "MONITOR",
            "kind": "inspection",
            "priority": "P3",
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


def test_customers_for_the_machine_form(client: TestClient, customer: Customer) -> None:
    r = client.get(f"{API}/customers")

    assert r.status_code == 200
    assert {"id": customer.id, "name": customer.name} in r.json()
    assert all(set(c) == {"id", "name"} for c in r.json())


def test_register_a_machine(
    client: TestClient, db: Session, customer: Customer
) -> None:
    record = _register(client, customer, code=" cnc-07 ")

    assert record["code"] == "CNC-07"  # canonical upper case
    assert record["archived_at"] is None
    assert record["installed_at"] == "2025-02-01"
    detail = client.get(f"{API}/machines/{record['id']}").json()
    assert detail["hourly_downtime_cost_eur"] == 80  # criticality C (SPEC §5.3)
    assert (detail["status"], detail["sim_scenario"], detail["tool_change_seq"]) == (
        "ok",
        "normal",
        0,
    )
    assert detail["latest_reading"] is None
    assert "CNC-07" in [m["code"] for m in client.get(f"{API}/machines").json()]


def test_installation_date_is_optional(client: TestClient, customer: Customer) -> None:
    body = _input(customer)
    del body["installed_at"]
    r = client.post(f"{API}/machines", json=body)

    assert r.status_code == 201, r.text
    assert r.json()["installed_at"] is None


def test_duplicate_code_is_409_whatever_the_case(
    client: TestClient, customer: Customer
) -> None:
    for code in ("CNC-02", "cnc-02"):
        r = client.post(f"{API}/machines", json=_input(customer, code=code))
        assert (r.status_code, r.json()) == (409, {"detail": "machine_code_taken"})


@pytest.mark.parametrize(
    "change",
    [
        {"code": ""},
        {"code": "-X"},
        {"code": "A B"},
        {"code": "X" * 33},
        {"name": " "},
        {"model": "M" * 121},
        {"criticality": "D"},
        {"quality_variant": "X"},
        {"customer_id": 0},
        {"installed_at": "yesterday"},
    ],
)
def test_invalid_values_are_422(
    client: TestClient, customer: Customer, change: dict[str, Any]
) -> None:
    r = client.post(f"{API}/machines", json=_input(customer, **change))

    assert r.status_code == 422


def test_unknown_customer_is_422(client: TestClient, customer: Customer) -> None:
    r = client.post(f"{API}/machines", json=_input(customer, customer_id=999999))

    assert r.status_code == 422
    assert r.json()["detail"][0]["loc"] == ["body", "customer_id"]


def test_edit_the_record(client: TestClient, machine: Machine) -> None:
    cost = client.get(f"{API}/machines/{machine.id}").json()["hourly_downtime_cost_eur"]

    r = client.patch(
        f"{API}/machines/{machine.id}/record",
        json={"name": "Renamed", "code": "cnc-22", "installed_at": None},
    )

    assert r.status_code == 200, r.text
    assert (r.json()["name"], r.json()["code"], r.json()["installed_at"]) == (
        "Renamed",
        "CNC-22",
        None,
    )
    detail = client.get(f"{API}/machines/{machine.id}").json()
    assert detail["hourly_downtime_cost_eur"] == cost  # criticality unchanged


def test_a_new_criticality_sets_the_downtime_cost(
    client: TestClient, machine: Machine
) -> None:
    r = client.patch(f"{API}/machines/{machine.id}/record", json={"criticality": "A"})

    assert r.status_code == 200, r.text
    detail = client.get(f"{API}/machines/{machine.id}").json()
    assert (detail["criticality"], detail["hourly_downtime_cost_eur"]) == ("A", 250)


def test_editing_the_code_to_a_taken_one_is_409(
    client: TestClient, machine: Machine
) -> None:
    r = client.patch(f"{API}/machines/{machine.id}/record", json={"code": "CNC-01"})
    assert (r.status_code, r.json()) == (409, {"detail": "machine_code_taken"})

    own = client.patch(f"{API}/machines/{machine.id}/record", json={"code": "CNC-02"})
    assert own.status_code == 200  # its own code is not taken


@pytest.mark.parametrize(
    "body", [{}, {"code": None}, {"name": None}, {"customer_id": 999999}]
)
def test_invalid_edits_are_422(
    client: TestClient, machine: Machine, body: dict[str, Any]
) -> None:
    r = client.patch(f"{API}/machines/{machine.id}/record", json=body)

    assert r.status_code == 422


def test_editing_an_unknown_machine_is_404(client: TestClient) -> None:
    r = client.patch(f"{API}/machines/999999/record", json={"name": "x"})

    assert r.status_code == 404


def test_archive_hides_the_machine_but_keeps_its_history(
    client: TestClient, machine: Machine, fakes: Fakes
) -> None:
    ingest(client, machine.id)
    before = client.get(f"{API}/machines/{machine.id}/readings").json()
    assert before

    r = client.post(f"{API}/machines/{machine.id}/archive")

    assert r.status_code == 200, r.text
    assert r.json()["archived_at"] is not None
    assert machine.id not in [m["id"] for m in client.get(f"{API}/machines").json()]
    archived = client.get(f"{API}/machines/archived").json()
    assert [(a["id"], a["code"]) for a in archived] == [(machine.id, "CNC-02")]
    assert set(archived[0]) == {"id", "code", "name", "archived_at"}
    detail = client.get(f"{API}/machines/{machine.id}").json()
    assert detail["archived_at"] is not None
    assert client.get(f"{API}/machines/{machine.id}/readings").json() == before
    assert client.get(f"{API}/machines/{machine.id}/predictions").json()


def test_archive_twice_returns_the_same_record(
    client: TestClient, machine: Machine
) -> None:
    first = client.post(f"{API}/machines/{machine.id}/archive").json()
    second = client.post(f"{API}/machines/{machine.id}/archive")

    assert (second.status_code, second.json()) == (200, first)


def test_archive_unknown_machine_is_404(client: TestClient) -> None:
    assert client.post(f"{API}/machines/999999/archive").status_code == 404


@pytest.mark.parametrize("status", ["new", "planned", "in_progress"])
def test_archive_is_refused_while_a_work_order_is_open(
    client: TestClient, machine: Machine, status: str
) -> None:
    wo = _open_work_order(client, machine.id)
    if status != "new":
        r = client.patch(f"{API}/work-orders/{wo['id']}", json={"status": status})
        assert r.status_code == 200, r.text
        assert r.json()["status"] == status

    r = client.post(f"{API}/machines/{machine.id}/archive")

    assert (r.status_code, r.json()) == (
        409,
        {"detail": "machine_has_open_work_orders"},
    )
    assert client.get(f"{API}/machines/{machine.id}").json()["archived_at"] is None


def test_archive_after_the_work_order_is_closed(
    client: TestClient, machine: Machine
) -> None:
    wo = _open_work_order(client, machine.id)
    client.patch(f"{API}/work-orders/{wo['id']}", json={"status": "cancelled"})

    assert client.post(f"{API}/machines/{machine.id}/archive").status_code == 200


def test_archive_expires_the_proposed_recommendations(
    client: TestClient, db: Session, machine: Machine, fakes: Fakes
) -> None:
    ingest(client, machine.id)
    assert any(r.status == RecommendationStatus.proposed for r in recos(db, machine))

    assert client.post(f"{API}/machines/{machine.id}/archive").status_code == 200

    rows = recos(db, machine)
    assert rows
    assert all(r.status == RecommendationStatus.expired for r in rows)
    assert db.get(Machine, machine.id).status == "ok"  # type: ignore[union-attr]


def test_an_archived_machine_receives_no_readings(
    client: TestClient, machine: Machine, fakes: Fakes
) -> None:
    client.post(f"{API}/machines/{machine.id}/archive")

    r = client.post(f"{API}/machines/{machine.id}/readings", json=OVERHEAT)

    assert (r.status_code, r.json()) == (409, {"detail": "machine_archived"})


def test_an_archived_machine_accepts_no_changes(
    client: TestClient, machine: Machine
) -> None:
    client.post(f"{API}/machines/{machine.id}/archive")
    archived = {"detail": "machine_archived"}

    calls = [
        client.patch(f"{API}/machines/{machine.id}", json={"sim_scenario": "wear"}),
        client.patch(f"{API}/machines/{machine.id}/record", json={"name": "x"}),
        client.post(f"{API}/machines/{machine.id}/events", json={"mode": "HDF"}),
        client.post(
            f"{API}/work-orders",
            json={
                "machine_id": machine.id,
                "action_code": "MONITOR",
                "kind": "inspection",
                "priority": "P3",
            },
        ),
    ]

    assert [(c.status_code, c.json()) for c in calls] == [(409, archived)] * 4


def test_archived_machines_are_not_in_the_fleet_kpis(
    client: TestClient, machine: Machine, fakes: Fakes
) -> None:
    ingest(client, machine.id)
    kpis = client.get(f"{API}/analytics/fleet").json()
    assert kpis["expected_loss_eur"] > 0
    assert sum(kpis["machine_counts_by_status"].values()) == 6

    client.post(f"{API}/machines/{machine.id}/archive")
    after = client.get(f"{API}/analytics/fleet").json()

    assert sum(after["machine_counts_by_status"].values()) == 5
    assert after["expected_loss_eur"] == 0
    assert sum(after["open_recommendations_by_priority"].values()) == 0


def test_accepting_a_recommendation_of_an_archived_machine_is_409(
    client: TestClient, db: Session, machine: Machine, fakes: Fakes
) -> None:
    reco = ingest(client, machine.id)["recommendations"][0]
    client.post(f"{API}/machines/{machine.id}/archive")

    r = client.post(f"{API}/recommendations/{reco['id']}/accept", json={})

    assert r.status_code == 409  # expired, or machine_archived


def test_customers_and_archived_list_need_no_machine_state(
    client: TestClient, db: Session
) -> None:
    assert client.get(f"{API}/machines/archived").json() == []
