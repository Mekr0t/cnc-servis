"""GET /actions and GET /technicians (ARCH-03): seeded reference data."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.seed import seed


def _reseed(db: Session) -> None:
    db.execute(
        text("TRUNCATE action_catalog, customers, machines, technicians CASCADE")
    )
    seed(db)


def test_list_actions(db: Session, client: TestClient) -> None:
    _reseed(db)

    r = client.get("/api/v1/actions")

    assert r.status_code == 200
    actions = {a["code"]: a for a in r.json()}
    assert len(actions) == 8
    assert actions["COOLING_SERVICE"] == {
        "code": "COOLING_SERVICE",
        "name": "Cooling service (cleaning, fan, coolant)",
        "action_type": "preventive",
        "description": actions["COOLING_SERVICE"]["description"],
        "parts_cost_eur": 90.0,
        "labor_hours": 1.5,
        "downtime_hours": 1.5,
        "productivity_loss_hours": 0.0,
        "effectiveness": {"HDF": 0.9},
        "applicability": {},
        "active": True,
    }


def test_list_technicians(db: Session, client: TestClient) -> None:
    _reseed(db)

    r = client.get("/api/v1/technicians")

    assert r.status_code == 200
    body = r.json()
    assert len(body) == 3
    assert [t["name"] for t in body] == sorted(t["name"] for t in body)
    assert set(body[0]) == {"id", "name", "specialization", "email", "active"}
