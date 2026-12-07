"""Dispatcher workflow, machines and fleet KPIs (ARCH-07, SPEC §3)."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from support import CALM_MODES, Fakes, ingest

from app.models import Machine, Recommendation, Technician

API = "/api/v1"


@pytest.fixture(autouse=True)
def _unknown_cause(fakes: Fakes) -> None:
    """p = 0.72 without a known mode: the engine's fallback, one MONITOR recommendation
    (SPEC §5.4 step 5), so these workflow tests deal with a single open
    recommendation. Several recommendations are covered in test_ingest.py."""
    fakes.set(0.72, CALM_MODES)


def _first_reco(client: TestClient, machine: Machine) -> dict[str, Any]:
    [reco] = [
        r for r in ingest(client, machine.id)["recommendations"] if r["is_primary"]
    ]
    return reco


def _technician(db: Session) -> Technician:
    tech = db.scalars(select(Technician).order_by(Technician.id)).first()
    assert tech is not None
    return tech


def _machine(client: TestClient, machine: Machine) -> dict[str, Any]:
    r = client.get(f"{API}/machines/{machine.id}")
    assert r.status_code == 200, r.text
    return r.json()


# --- the whole loop (acceptance criterion of ARCH-07) ---


def test_ingest_accept_complete_returns_the_machine_to_ok(
    db: Session, client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    reco = _first_reco(client, machine)
    assert _machine(client, machine)["status"] == "warning"
    tech = _technician(db)

    r = client.post(
        f"{API}/recommendations/{reco['id']}/accept",
        json={"technician_id": tech.id, "note": "do it today"},
    )
    assert r.status_code == 200, r.text
    wo = r.json()
    assert wo["recommendation_id"] == reco["id"]
    assert (wo["status"], wo["technician_name"]) == ("planned", tech.name)
    assert wo["kind"] == "inspection"  # MONITOR is a monitoring action
    assert wo["priority"] == reco["priority"]

    r = client.patch(f"{API}/work-orders/{wo['id']}", json={"status": "in_progress"})
    assert r.json()["started_at"] is not None

    r = client.post(
        f"{API}/work-orders/{wo['id']}/complete",
        json={"actual_cost_eur": 25, "notes": "checked, all fine"},
    )
    assert r.status_code == 200, r.text
    done = r.json()
    assert (done["status"], done["actual_cost_eur"]) == ("done", 25)
    assert done["completed_at"] is not None

    detail = _machine(client, machine)
    assert detail["status"] == "ok"
    assert detail["primary_recommendation"] is None
    status = client.get(f"{API}/recommendations?machine_id={machine.id}").json()
    assert [x["status"] for x in status] == ["done"]


def test_completing_a_tool_replacement_resets_the_simulated_tool(
    client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    client.patch(f"{API}/machines/{machine.id}", json={"sim_scenario": "wear"})
    r = client.post(
        f"{API}/work-orders",
        json={
            "machine_id": machine.id,
            "action_code": "TOOL_REPLACE",
            "kind": "preventive",
            "priority": "P3",
        },
    )
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "new"

    client.post(f"{API}/work-orders/{r.json()['id']}/complete", json={})

    detail = _machine(client, machine)
    assert detail["tool_change_seq"] == 1
    assert detail["sim_scenario"] == "normal"


@pytest.mark.parametrize(
    ("priority", "expected"),
    [("P1", "proposed"), ("P2", "expired"), ("P3", "expired")],
)
def test_completion_expires_proposals_that_are_not_more_urgent(
    db: Session,
    client: TestClient,
    fakes: Fakes,
    machine: Machine,
    priority: str,
    expected: str,
) -> None:
    reco = _first_reco(client, machine)
    assert reco["priority"] == "P2"
    primary = db.get(Recommendation, reco["id"])
    assert primary is not None
    other = Recommendation(
        prediction_id=primary.prediction_id,
        machine_id=primary.machine_id,
        action_code="COOLING_SERVICE",
        priority=priority,
        risk_eur=primary.risk_eur,
        action_cost_eur=382.5,
        net_benefit_eur=351.9,
        deadline_at=primary.deadline_at,
        rationale="alternative",
        factors={},
        is_primary=False,
    )
    db.add(other)
    db.flush()
    wo = client.post(f"{API}/recommendations/{reco['id']}/accept", json={}).json()

    client.post(f"{API}/work-orders/{wo['id']}/complete", json={})

    db.refresh(other)
    assert other.status == expected
    status = "critical" if expected == "proposed" else "ok"
    assert _machine(client, machine)["status"] == status


# --- recommendations ---


def test_reject_needs_a_proposed_recommendation(
    client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    reco = _first_reco(client, machine)

    r = client.post(f"{API}/recommendations/{reco['id']}/reject", json={"note": "no"})
    assert r.status_code == 200, r.text
    assert (r.json()["status"], r.json()["decision_note"]) == ("rejected", "no")
    assert r.json()["decided_at"] is not None
    assert _machine(client, machine)["status"] == "ok"

    again = client.post(f"{API}/recommendations/{reco['id']}/accept", json={})
    assert again.status_code == 409
    assert again.json() == {
        "detail": f"Recommendation {reco['id']} is rejected, not proposed"
    }


def test_accept_with_an_unknown_technician_is_404(
    client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    reco = _first_reco(client, machine)

    r = client.post(
        f"{API}/recommendations/{reco['id']}/accept", json={"technician_id": 999999}
    )

    assert r.status_code == 404
    [still] = client.get(f"{API}/recommendations?machine_id={machine.id}").json()
    assert still["status"] == "proposed"


def test_unknown_recommendation_is_404(client: TestClient) -> None:
    r = client.post(f"{API}/recommendations/999999/reject", json={"note": "x"})
    assert r.status_code == 404


def test_list_recommendations_filters(
    client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    reco = _first_reco(client, machine)

    def ids(query: str) -> list[int]:
        return [x["id"] for x in client.get(f"{API}/recommendations?{query}").json()]

    assert ids("status=proposed") == [reco["id"]]
    assert ids(f"priority={reco['priority']}&machine_id={machine.id}") == [reco["id"]]
    assert ids("status=accepted") == []
    assert ids("priority=P1") == []


# --- work orders ---


def test_cancelling_a_work_order_rejects_its_recommendation(
    client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    reco = _first_reco(client, machine)
    wo = client.post(f"{API}/recommendations/{reco['id']}/accept", json={}).json()
    assert wo["status"] == "new"

    r = client.patch(f"{API}/work-orders/{wo['id']}", json={"status": "cancelled"})
    assert r.json()["status"] == "cancelled"

    [rec] = client.get(f"{API}/recommendations?machine_id={machine.id}").json()
    assert rec["status"] == "rejected"
    assert _machine(client, machine)["status"] == "ok"

    closed = client.post(f"{API}/work-orders/{wo['id']}/complete", json={})
    assert closed.status_code == 409


def test_patch_assigns_and_clears_the_technician(
    db: Session, client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    reco = _first_reco(client, machine)
    wo = client.post(f"{API}/recommendations/{reco['id']}/accept", json={}).json()
    tech = _technician(db)

    assigned = client.patch(
        f"{API}/work-orders/{wo['id']}", json={"technician_id": tech.id}
    ).json()
    cleared = client.patch(
        f"{API}/work-orders/{wo['id']}", json={"technician_id": None}
    ).json()

    assert assigned["technician_name"] == tech.name
    assert assigned["status"] == "planned"
    assert cleared["technician_id"] is None
    assert cleared["status"] == "new"


def test_patch_keeps_an_explicit_or_started_status(
    db: Session, client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    reco = _first_reco(client, machine)
    wo = client.post(f"{API}/recommendations/{reco['id']}/accept", json={}).json()
    tech = _technician(db)
    url = f"{API}/work-orders/{wo['id']}"

    explicit = client.patch(url, json={"technician_id": tech.id, "status": "new"})
    client.patch(url, json={"status": "in_progress"})
    started = client.patch(url, json={"technician_id": None})

    assert explicit.json()["status"] == "new"
    assert started.json()["status"] == "in_progress"


def test_patch_with_a_null_status_is_422(
    client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    reco = _first_reco(client, machine)
    wo = client.post(f"{API}/recommendations/{reco['id']}/accept", json={}).json()

    r = client.patch(f"{API}/work-orders/{wo['id']}", json={"status": None})

    assert r.status_code == 422


def test_cancelling_keeps_a_recommendation_that_is_no_longer_accepted(
    db: Session, client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    reco = _first_reco(client, machine)
    wo = client.post(f"{API}/recommendations/{reco['id']}/accept", json={}).json()
    row = db.get(Recommendation, reco["id"])
    assert row is not None
    row.status = "done"
    db.flush()

    client.patch(f"{API}/work-orders/{wo['id']}", json={"status": "cancelled"})

    db.refresh(row)
    assert row.status == "done"


def test_in_progress_work_order_with_downtime_puts_the_machine_in_maintenance(
    client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    wo = client.post(
        f"{API}/work-orders",
        json={
            "machine_id": machine.id,
            "action_code": "COOLING_SERVICE",
            "kind": "preventive",
            "priority": "P2",
        },
    ).json()

    client.patch(f"{API}/work-orders/{wo['id']}", json={"status": "in_progress"})

    assert _machine(client, machine)["status"] == "maintenance"


@pytest.mark.parametrize(
    ("field", "value"),
    [("machine_id", 999999), ("action_code", "NOPE"), ("technician_id", 999999)],
)
def test_create_work_order_with_unknown_references_is_404(
    client: TestClient, machine: Machine, field: str, value: object
) -> None:
    body = {
        "machine_id": machine.id,
        "action_code": "MONITOR",
        "kind": "inspection",
        "priority": "P4",
        field: value,
    }

    assert client.post(f"{API}/work-orders", json=body).status_code == 404


def test_list_work_orders_filters(
    client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    reco = _first_reco(client, machine)
    wo = client.post(f"{API}/recommendations/{reco['id']}/accept", json={}).json()

    def ids(query: str) -> list[int]:
        return [x["id"] for x in client.get(f"{API}/work-orders?{query}").json()]

    assert ids(f"machine_id={machine.id}") == [wo["id"]]
    assert ids("status=new") == [wo["id"]]
    assert ids("status=done") == []


# --- machines ---


def test_fleet_overview_lists_the_latest_data(
    client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    body = ingest(client, machine.id)

    machines = client.get(f"{API}/machines").json()

    assert [m["code"] for m in machines] == [f"CNC-0{i}" for i in range(1, 7)]
    cnc02 = next(m for m in machines if m["id"] == machine.id)
    assert cnc02["customer_name"]
    assert cnc02["latest_reading"]["id"] == body["reading_id"]
    assert cnc02["latest_prediction"]["failure_probability"] == pytest.approx(0.72)
    assert cnc02["primary_recommendation"]["action_code"] == "MONITOR"
    others = [m for m in machines if m["id"] != machine.id]
    assert all(m["latest_reading"] is None for m in others)


def test_patch_machine_changes_only_the_scenario(
    client: TestClient, machine: Machine
) -> None:
    r = client.patch(f"{API}/machines/{machine.id}", json={"sim_scenario": "wear"})
    assert (r.status_code, r.json()["sim_scenario"]) == (200, "wear")

    for body in ({"criticality": "A"}, {"sim_scenario": "wear", "criticality": "A"}):
        r = client.patch(f"{API}/machines/{machine.id}", json=body)
        assert r.status_code == 422, body


def test_unknown_machine_is_404(client: TestClient) -> None:
    assert client.get(f"{API}/machines/999999").status_code == 404
    patch = client.patch(f"{API}/machines/999999", json={"sim_scenario": "wear"})
    assert patch.status_code == 404


# --- fleet KPIs ---


def test_fleet_kpis(
    db: Session, client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    reco = _first_reco(client, machine)
    ingest(client, machine.id)  # the same need again: still one recommendation

    kpis = client.get(f"{API}/analytics/fleet").json()
    assert kpis["machine_counts_by_status"] == {
        "ok": 5,
        "attention": 0,
        "warning": 1,
        "critical": 0,
        "maintenance": 0,
        "offline": 0,
    }
    assert kpis["open_recommendations_by_priority"]["P2"] == 1
    assert kpis["expected_loss_eur"] == pytest.approx(reco["risk_eur"])
    assert kpis["avoided_loss_eur"] == 0

    # The MONITOR stub has a negative net benefit; a real action pays off.
    db.get(Recommendation, reco["id"]).net_benefit_eur = 351.9
    db.flush()
    wo = client.post(f"{API}/recommendations/{reco['id']}/accept", json={}).json()
    client.post(f"{API}/work-orders/{wo['id']}/complete", json={})
    fakes.set(0.01, CALM_MODES)

    after = client.get(f"{API}/analytics/fleet").json()
    assert after["expected_loss_eur"] == 0
    assert after["avoided_loss_eur"] == pytest.approx(351.9)


def test_a_negative_net_benefit_avoids_nothing(
    db: Session, client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    reco = _first_reco(client, machine)
    db.get(Recommendation, reco["id"]).net_benefit_eur = -19.0
    db.flush()
    wo = client.post(f"{API}/recommendations/{reco['id']}/accept", json={}).json()

    client.post(f"{API}/work-orders/{wo['id']}/complete", json={})

    assert client.get(f"{API}/analytics/fleet").json()["avoided_loss_eur"] == 0
