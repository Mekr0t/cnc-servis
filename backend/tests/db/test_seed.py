"""Seed (ARCH-03, SPEC §2 "Seed", §5.2): fills an empty DB, idempotent."""

from __future__ import annotations

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.models import ActionCatalog, Customer, Machine, Technician
from app.seed import data, seed

SEEDED_TABLES = "action_catalog, customers, machines, technicians"


@pytest.fixture
def empty_db(db: Session) -> Session:
    # Rolled back after the test with the rest of the transaction.
    db.execute(text(f"TRUNCATE {SEEDED_TABLES} RESTART IDENTITY CASCADE"))
    return db


def _count(db: Session, model: type) -> int:
    return db.scalar(select(func.count()).select_from(model)) or 0


def test_seed_fills_an_empty_db(empty_db: Session) -> None:
    seeded = seed(empty_db)

    assert seeded == ["action_catalog", "customers", "machines", "technicians"]
    assert _count(empty_db, ActionCatalog) == 8
    assert _count(empty_db, Customer) == 3
    assert _count(empty_db, Machine) == 6
    assert _count(empty_db, Technician) == 3


def test_seed_is_idempotent(empty_db: Session) -> None:
    seed(empty_db)

    assert seed(empty_db) == []
    assert _count(empty_db, Machine) == len(data.MACHINES)


def test_seed_does_not_touch_existing_groups(empty_db: Session) -> None:
    empty_db.add(Technician(name="Existing", specialization="x", email="x@example.com"))
    empty_db.flush()

    assert "technicians" not in seed(empty_db)
    assert _count(empty_db, Technician) == 1


def test_seeded_machines(empty_db: Session) -> None:
    seed(empty_db)
    machines = empty_db.scalars(select(Machine).order_by(Machine.code)).all()

    assert [m.code for m in machines] == [f"CNC-0{i}" for i in range(1, 7)]
    assert {m.criticality for m in machines} == {"A", "B", "C"}
    assert {m.quality_variant for m in machines} == {"L", "M", "H"}
    cost = {"A": 250, "B": 150, "C": 80}
    for m in machines:
        assert m.hourly_downtime_cost_eur == cost[m.criticality]
        assert m.status == "ok"
        assert m.sim_scenario == "normal"
        assert m.tool_change_seq == 0


def test_seeded_catalog_matches_spec(empty_db: Session) -> None:
    seed(empty_db)
    catalog = {a.code: a for a in empty_db.scalars(select(ActionCatalog))}

    # SPEC §5.2: at least 3 action types (the assignment), 5 in the catalog.
    assert {a.action_type for a in catalog.values()} == {
        "immediate",
        "preventive",
        "parameter",
        "planning",
        "monitoring",
    }
    speed = catalog["SPEED_ADJUST"]
    assert (speed.labor_hours, speed.productivity_loss_hours) == (0.1, 0.2)
    assert speed.effectiveness == {"HDF": 0.6, "PWF": 0.5}
    assert catalog["EMERGENCY_STOP"].applicability == {"priority": "P1"}
    assert catalog["TOOL_REPLACE"].applicability == {"tool_wear_min_gte": 60}
    assert catalog["MONITOR"].applicability == {"fallback": "true"}
    for action in catalog.values():
        assert set(action.effectiveness) <= set(data.ALL_MODES)
        assert all(0 < v <= 1 for v in action.effectiveness.values())
