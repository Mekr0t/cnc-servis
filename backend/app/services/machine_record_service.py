"""Machine master data: register, edit, archive (SPEC §3, "Machine records").

An archived machine keeps its history. It leaves the fleet, receives no
readings and its proposed recommendations expire.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import exists, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Customer, Machine, Recommendation, WorkOrder
from app.schemas.common import MachineStatus, SimScenario
from app.schemas.machines import MachineEdit, MachineInput
from app.schemas.recommendations import RecommendationStatus
from app.schemas.work_orders import WorkOrderStatus
from app.seed.data import HOURLY_DOWNTIME_COST_EUR
from app.services import machine_service, recommendation_service
from app.services.errors import ConflictError, InvalidValueError

CODE_TAKEN = "machine_code_taken"
HAS_OPEN_WORK_ORDERS = "machine_has_open_work_orders"
OPEN_WORK_ORDERS = (
    WorkOrderStatus.new,
    WorkOrderStatus.planned,
    WorkOrderStatus.in_progress,
)


def list_customers(db: Session) -> list[Customer]:
    return list(db.scalars(select(Customer).order_by(Customer.name, Customer.id)))


def list_archived(db: Session) -> list[Machine]:
    return list(
        db.scalars(
            select(Machine)
            .where(Machine.archived_at.is_not(None))
            .order_by(Machine.archived_at.desc(), Machine.id)
        )
    )


def _check_customer(db: Session, customer_id: int) -> None:
    if db.get(Customer, customer_id) is None:
        raise InvalidValueError("customer_id", f"Customer {customer_id} does not exist")


def _check_code_free(db: Session, code: str, own_id: int | None = None) -> None:
    """Codes are unique among active and archived machines."""
    taken = db.scalar(
        select(Machine.id).where(Machine.code == code, Machine.id != (own_id or 0))
    )
    if taken is not None:
        raise ConflictError(CODE_TAKEN)


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:  # a concurrent request took the code
        db.rollback()
        raise ConflictError(CODE_TAKEN) from exc


def register(db: Session, body: MachineInput) -> Machine:
    """A new machine: ok, scenario normal, no tool changes, no history."""
    _check_customer(db, body.customer_id)
    _check_code_free(db, body.code)
    machine = Machine(
        **body.model_dump(),
        hourly_downtime_cost_eur=HOURLY_DOWNTIME_COST_EUR[body.criticality],
        status=MachineStatus.ok,
        sim_scenario=SimScenario.normal,
        tool_change_seq=0,
    )
    db.add(machine)
    _commit(db)
    return machine


def edit(db: Session, machine_id: int, body: MachineEdit) -> Machine:
    """Change the master data. The hourly downtime cost follows the criticality
    (SPEC §5.3) and stays as it is when the criticality does not change."""
    machine = machine_service.get_active(db, machine_id, lock=True)
    changes = body.model_dump(exclude_unset=True)
    if "customer_id" in changes:
        _check_customer(db, changes["customer_id"])
    if "code" in changes:
        _check_code_free(db, changes["code"], machine.id)
    new_criticality = changes.get("criticality", machine.criticality)
    criticality_changed = new_criticality != machine.criticality
    for field, value in changes.items():
        setattr(machine, field, value)
    if criticality_changed:
        machine.hourly_downtime_cost_eur = HOURLY_DOWNTIME_COST_EUR[machine.criticality]
    _commit(db)
    return machine


def archive(db: Session, machine_id: int) -> Machine:
    """Refused while a work order is open. Repeating it returns the record."""
    machine = machine_service.get(db, machine_id, lock=True)
    if machine.archived_at is not None:
        db.rollback()  # release the lock
        return machine
    has_open = db.scalar(
        select(
            exists().where(
                WorkOrder.machine_id == machine.id,
                WorkOrder.status.in_(OPEN_WORK_ORDERS),
            )
        )
    )
    if has_open:
        raise ConflictError(HAS_OPEN_WORK_ORDERS)
    proposed = db.scalars(
        select(Recommendation)
        .where(
            Recommendation.machine_id == machine.id,
            Recommendation.status == RecommendationStatus.proposed,
        )
        .with_for_update()
    )
    for reco in proposed:
        reco.status = RecommendationStatus.expired
    machine.archived_at = datetime.now(UTC)
    db.flush()
    recommendation_service.refresh_machine_status(db, machine)
    db.commit()
    return machine
