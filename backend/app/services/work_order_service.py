"""Dispatcher workflow: recommendation -> work order -> completion (SPEC §3).

Every change commits and then recomputes the machine status (SPEC §2).
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models import (
    ActionCatalog,
    MachineEvent,
    Recommendation,
    Technician,
    WorkOrder,
)
from app.schemas.catalog import ActionType
from app.schemas.common import MachineStatus, Priority, SimScenario
from app.schemas.recommendations import (
    AcceptRecommendation,
    RecommendationOut,
    RecommendationStatus,
    RejectRecommendation,
)
from app.schemas.work_orders import (
    CompleteWorkOrder,
    CreateWorkOrder,
    UpdateWorkOrder,
    WorkOrderKind,
    WorkOrderOut,
    WorkOrderStatus,
)
from app.services import machine_service, recommendation_service
from app.services.errors import ConflictError, NotFoundError

# Work order kind of an accepted recommendation, by the action type.
KIND_BY_ACTION_TYPE = {
    ActionType.immediate: WorkOrderKind.corrective,
    ActionType.preventive: WorkOrderKind.preventive,
    ActionType.parameter: WorkOrderKind.parameter_change,
    ActionType.planning: WorkOrderKind.parameter_change,
    ActionType.monitoring: WorkOrderKind.inspection,
}
NOT_STARTED = (WorkOrderStatus.new, WorkOrderStatus.planned)
CLOSED = (WorkOrderStatus.done, WorkOrderStatus.cancelled)
TOOL_REPLACE = "TOOL_REPLACE"


def _now() -> datetime:
    return datetime.now(UTC)


def _get[T](
    db: Session, model: type[T], key: object, label: str, *, lock: bool = False
) -> T:
    """The row or 404. ``lock`` holds it until the commit (SELECT FOR UPDATE):
    a concurrent request waits and then sees the changed status."""
    row = db.get(model, key, with_for_update=lock or None, populate_existing=lock)
    if row is None:
        raise NotFoundError(f"{label} {key} not found")
    return row


def _check_technician(db: Session, technician_id: int | None) -> None:
    if technician_id is not None:
        _get(db, Technician, technician_id, "Technician")


def work_order_out(wo: WorkOrder) -> WorkOrderOut:
    fields = set(WorkOrderOut.model_fields) - {
        "machine_code",
        "technician_name",
        "action_name",
    }
    return WorkOrderOut.model_validate(
        {
            **{name: getattr(wo, name) for name in fields},
            "machine_code": wo.machine.code,
            "technician_name": wo.technician.name if wo.technician else None,
            "action_name": wo.action.name,
        }
    )


def _initial_status(technician_id: int | None, planned_for: datetime | None) -> str:
    planned = technician_id is not None or planned_for is not None
    return WorkOrderStatus.planned if planned else WorkOrderStatus.new


# --- recommendations ---


def list_recommendations(
    db: Session,
    status: str | None,
    priority: str | None,
    machine_id: int | None,
    limit: int,
    offset: int,
) -> list[RecommendationOut]:
    query = select(Recommendation).options(
        joinedload(Recommendation.machine), joinedload(Recommendation.action)
    )
    if status is not None:
        query = query.where(Recommendation.status == status)
    if priority is not None:
        query = query.where(Recommendation.priority == priority)
    if machine_id is not None:
        query = query.where(Recommendation.machine_id == machine_id)
    rows = db.scalars(
        query.order_by(Recommendation.created_at.desc(), Recommendation.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return [recommendation_service.recommendation_out(r) for r in rows]


def _proposed(db: Session, recommendation_id: int) -> Recommendation:
    reco = _get(db, Recommendation, recommendation_id, "Recommendation", lock=True)
    if reco.status != RecommendationStatus.proposed:
        raise ConflictError(
            f"Recommendation {recommendation_id} is {reco.status}, not proposed"
        )
    return reco


def accept(
    db: Session, recommendation_id: int, body: AcceptRecommendation
) -> WorkOrderOut:
    """The recommendation moves to `accepted` and gets a work order."""
    # Lock the machine before the recommendation, as archiving does.
    reco = _get(db, Recommendation, recommendation_id, "Recommendation")
    machine_service.get_active(db, reco.machine_id, lock=True)
    reco = _proposed(db, recommendation_id)
    _check_technician(db, body.technician_id)
    now = _now()
    reco.status = RecommendationStatus.accepted
    reco.decided_at = now
    reco.decision_note = body.note
    wo = WorkOrder(
        machine_id=reco.machine_id,
        recommendation_id=reco.id,
        technician_id=body.technician_id,
        action_code=reco.action_code,
        kind=KIND_BY_ACTION_TYPE[ActionType(reco.action.action_type)],
        priority=reco.priority,
        status=_initial_status(body.technician_id, body.planned_for),
        planned_for=body.planned_for,
        notes=body.note,
    )
    db.add(wo)
    db.flush()
    recommendation_service.refresh_machine_status(db, reco.machine)
    db.commit()
    return work_order_out(wo)


def reject(
    db: Session, recommendation_id: int, body: RejectRecommendation
) -> RecommendationOut:
    reco = _proposed(db, recommendation_id)
    reco.status = RecommendationStatus.rejected
    reco.decided_at = _now()
    reco.decision_note = body.note
    db.flush()
    recommendation_service.refresh_machine_status(db, reco.machine)
    db.commit()
    return recommendation_service.recommendation_out(reco)


# --- work orders ---


def list_work_orders(
    db: Session,
    machine_id: int | None,
    status: str | None,
    limit: int,
    offset: int,
) -> list[WorkOrderOut]:
    query = select(WorkOrder).options(
        joinedload(WorkOrder.machine),
        joinedload(WorkOrder.technician),
        joinedload(WorkOrder.action),
    )
    if machine_id is not None:
        query = query.where(WorkOrder.machine_id == machine_id)
    if status is not None:
        query = query.where(WorkOrder.status == status)
    rows = db.scalars(
        query.order_by(WorkOrder.created_at.desc(), WorkOrder.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return [work_order_out(wo) for wo in rows]


def create(db: Session, body: CreateWorkOrder) -> WorkOrderOut:
    """A manual work order (without a recommendation)."""
    machine = machine_service.get_active(db, body.machine_id, lock=True)
    _get(db, ActionCatalog, body.action_code, "Action")
    _check_technician(db, body.technician_id)
    wo = WorkOrder(
        **body.model_dump(),
        status=_initial_status(body.technician_id, body.planned_for),
    )
    db.add(wo)
    db.flush()
    recommendation_service.refresh_machine_status(db, machine)
    db.commit()
    return work_order_out(wo)


def _open(db: Session, work_order_id: int) -> WorkOrder:
    wo = _get(db, WorkOrder, work_order_id, "Work order", lock=True)
    if wo.status in CLOSED:
        raise ConflictError(f"Work order {work_order_id} is already {wo.status}")
    return wo


def update(db: Session, work_order_id: int, body: UpdateWorkOrder) -> WorkOrderOut:
    """Status, technician or date; null clears the technician or the date.

    Without a status in the body, a work order that has not started is `planned`
    when it has a technician or a date and `new` otherwise, as on creation.
    Cancelling a work order of a recommendation rejects the recommendation, so
    the engine may propose the action again.
    """
    wo = _open(db, work_order_id)
    changes = body.model_dump(exclude_unset=True)
    if "technician_id" in changes:
        _check_technician(db, changes["technician_id"])
    for field, value in changes.items():
        setattr(wo, field, value)
    if "status" not in changes and wo.status in NOT_STARTED:
        wo.status = _initial_status(wo.technician_id, wo.planned_for)
    now = _now()
    if wo.status == WorkOrderStatus.in_progress and wo.started_at is None:
        wo.started_at = now
    reco = wo.recommendation
    if (
        wo.status == WorkOrderStatus.cancelled
        and reco is not None
        and reco.status == RecommendationStatus.accepted
    ):
        reco.status = RecommendationStatus.rejected
        reco.decided_at = now
        reco.decision_note = "work order cancelled"
    db.flush()
    recommendation_service.refresh_machine_status(db, wo.machine)
    db.commit()
    return work_order_out(wo)


def complete(db: Session, work_order_id: int, body: CompleteWorkOrder) -> WorkOrderOut:
    """Work order `done`; its recommendation `done`; the machine is back to
    normal (scenario `normal`, its proposed recommendations expire unless they
    are more urgent than this work order, and a simulated failure is cleared
    once no corrective work order is open);
    TOOL_REPLACE increments ``tool_change_seq`` so the simulator resets the
    tool wear."""
    wo = _open(db, work_order_id)
    now = _now()
    wo.status = WorkOrderStatus.done
    wo.started_at = wo.started_at or now
    wo.completed_at = now
    if body.actual_cost_eur is not None:
        wo.actual_cost_eur = body.actual_cost_eur
    if body.notes is not None:
        wo.notes = body.notes
    if wo.recommendation is not None:
        wo.recommendation.status = RecommendationStatus.done
    db.flush()

    machine = wo.machine
    machine.sim_scenario = SimScenario.normal
    if wo.action_code == TOOL_REPLACE:
        machine.tool_change_seq += 1
    if machine.status == MachineStatus.offline and not _open_corrective(db, machine.id):
        machine.status = MachineStatus.ok
    for reco in _expiring(db, wo):
        reco.status = RecommendationStatus.expired
    db.flush()
    recommendation_service.refresh_machine_status(db, machine)
    db.commit()
    return work_order_out(wo)


def _open_corrective(db: Session, machine_id: int) -> bool:
    """An open corrective work order keeps a failed machine offline."""
    return bool(
        db.scalar(
            select(WorkOrder.id).where(
                WorkOrder.machine_id == machine_id,
                WorkOrder.kind == WorkOrderKind.corrective,
                WorkOrder.status.not_in(CLOSED),
            )
        )
    )


def _expiring(db: Session, wo: WorkOrder) -> Sequence[Recommendation]:
    """The machine's proposed recommendations that are no more urgent than the
    completed work order; a P3 inspection does not settle an open P1."""
    return db.scalars(
        select(Recommendation)
        .where(
            Recommendation.machine_id == wo.machine_id,
            Recommendation.status == RecommendationStatus.proposed,
            Recommendation.priority >= wo.priority,  # P1 < P2 < P3 < P4
        )
        .with_for_update()
    ).all()


# --- simulated failures (SPEC §6, could) ---

# The corrective action of a simulated failure: an immediate service intervention.
FAILURE_ACTION = "EMERGENCY_STOP"


def record_failure(db: Session, machine_id: int, mode: str) -> MachineEvent:
    """A simulated failure: the machine goes `offline` and gets a corrective P1
    work order. Completing that work order brings it back (``complete``).

    A machine that is already offline gets no second work order (409).
    """
    machine = machine_service.get_active(db, machine_id, lock=True)
    if machine.status == MachineStatus.offline:
        raise ConflictError(f"Machine {machine_id} is already offline")
    now = _now()
    event = MachineEvent(machine_id=machine.id, type="failure", mode=mode, ts=now)
    db.add(event)
    db.add(
        WorkOrder(
            machine_id=machine.id,
            action_code=FAILURE_ACTION,
            kind=WorkOrderKind.corrective,
            priority=Priority.P1,
            status=WorkOrderStatus.new,
            notes=f"Simulated {mode} failure at {now:%Y-%m-%d %H:%M:%S} UTC",
        )
    )
    machine.status = MachineStatus.offline
    db.commit()
    return event
