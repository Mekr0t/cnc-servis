"""Machines: fleet overview, detail and demo control (SPEC §3)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session, joinedload

from app.models import Machine, Prediction, Recommendation, SensorReading
from app.schemas.machines import MachineDetail, MachineSummary, UpdateMachine
from app.seed.data import HOURLY_DOWNTIME_COST_EUR
from app.services.errors import NotFoundError
from app.services.recommendation_service import OPEN


def get(db: Session, machine_id: int) -> Machine:
    machine = db.get(Machine, machine_id)
    if machine is None:
        raise NotFoundError(f"Machine {machine_id} not found")
    return machine


def _latest_per_machine(db: Session, model: Any, ids: Sequence[int]) -> dict[int, Any]:
    """The newest row of ``model`` (by ts) for each machine, via DISTINCT ON."""
    rows = db.scalars(
        select(model)
        .where(model.machine_id.in_(ids))
        .ext(distinct_on(model.machine_id))
        .order_by(model.machine_id, model.ts.desc())
    )
    return {row.machine_id: row for row in rows}


def _primary_recommendations(
    db: Session, ids: Sequence[int]
) -> dict[int, Recommendation]:
    """The open primary recommendation with the highest priority per machine."""
    rows = db.scalars(
        select(Recommendation)
        .options(joinedload(Recommendation.action))
        .where(
            Recommendation.machine_id.in_(ids),
            Recommendation.status.in_(OPEN),
            Recommendation.is_primary,
        )
        .ext(distinct_on(Recommendation.machine_id))
        .order_by(
            Recommendation.machine_id,
            Recommendation.priority,
            Recommendation.deadline_at,
        )
    )
    return {row.machine_id: row for row in rows}


def _summaries(db: Session, machines: Sequence[Machine]) -> list[dict[str, Any]]:
    ids = [m.id for m in machines]
    readings = _latest_per_machine(db, SensorReading, ids)
    predictions = _latest_per_machine(db, Prediction, ids)
    primary = _primary_recommendations(db, ids)
    out = []
    for m in machines:
        reco = primary.get(m.id)
        out.append(
            {
                **{
                    c: getattr(m, c)
                    for c in MachineDetail.model_fields
                    if hasattr(m, c)
                },
                "customer_name": m.customer.name,
                "latest_reading": readings.get(m.id),
                "latest_prediction": predictions.get(m.id),
                "primary_recommendation": (
                    {
                        "id": reco.id,
                        "action_code": reco.action_code,
                        "action_name": reco.action.name,
                        "priority": reco.priority,
                    }
                    if reco
                    else None
                ),
            }
        )
    return out


def list_summaries(db: Session, limit: int, offset: int) -> list[MachineSummary]:
    machines = db.scalars(
        select(Machine)
        .options(joinedload(Machine.customer))
        .order_by(Machine.code)
        .limit(limit)
        .offset(offset)
    ).all()
    return [MachineSummary.model_validate(s) for s in _summaries(db, machines)]


def detail(db: Session, machine_id: int) -> MachineDetail:
    [summary] = _summaries(db, [get(db, machine_id)])
    return MachineDetail.model_validate(summary)


def update(db: Session, machine_id: int, body: UpdateMachine) -> MachineDetail:
    """Demo control. Changing the criticality also sets the hourly downtime cost
    of that criticality (SPEC §5.3)."""
    machine = get(db, machine_id)
    changes = body.model_dump(exclude_unset=True, exclude_none=True)
    for field, value in changes.items():
        setattr(machine, field, value)
    if "criticality" in changes:
        machine.hourly_downtime_cost_eur = HOURLY_DOWNTIME_COST_EUR[machine.criticality]
    db.commit()
    return detail(db, machine_id)
