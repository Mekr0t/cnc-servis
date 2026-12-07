"""Machines: fleet overview, detail and demo control (SPEC §3)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session, joinedload

from app.models import Machine, Prediction, Recommendation, SensorReading
from app.schemas.machines import MachineDetail, MachineSummary, UpdateMachine
from app.services.errors import ConflictError, NotFoundError
from app.services.recommendation_service import OPEN

ARCHIVED = "machine_archived"


def get(db: Session, machine_id: int, *, lock: bool = False) -> Machine:
    """The machine or 404. ``lock`` holds the row until the commit, so that
    archiving, readings and work orders of one machine do not interleave."""
    machine = db.get(
        Machine, machine_id, with_for_update=lock or None, populate_existing=lock
    )
    if machine is None:
        raise NotFoundError(f"Machine {machine_id} not found")
    return machine


def get_active(db: Session, machine_id: int, *, lock: bool = False) -> Machine:
    """Like ``get``, but an archived machine is 409 ``machine_archived``."""
    machine = get(db, machine_id, lock=lock)
    if machine.archived_at is not None:
        raise ConflictError(ARCHIVED)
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
        .where(Machine.archived_at.is_(None))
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
    machine = get_active(db, machine_id, lock=True)
    machine.sim_scenario = body.sim_scenario
    db.commit()
    return detail(db, machine_id)
