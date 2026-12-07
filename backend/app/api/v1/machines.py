from __future__ import annotations

from typing import Any

from fastapi import APIRouter, status

from app.api.v1.common import (
    CONFLICT,
    NO_MODEL,
    NOT_FOUND,
    Db,
    Limit,
    Models,
    Offset,
    SeriesLimit,
    Since,
)
from app.api.v1.security import ADMIN, SIMULATOR, USER, USER_OR_SIMULATOR
from app.schemas.events import MachineEventIn, MachineEventOut
from app.schemas.machines import (
    ArchivedMachine,
    MachineDetail,
    MachineEdit,
    MachineInput,
    MachineRecord,
    MachineSummary,
    UpdateMachine,
)
from app.schemas.predictions import IngestResult, MachinePrediction
from app.schemas.readings import MachineReading, ReadingIn
from app.services import (
    machine_record_service,
    machine_service,
    prediction_service,
    work_order_service,
)

router = APIRouter(prefix="/machines", tags=["machines"])


@router.get("", response_model=list[MachineSummary], dependencies=USER_OR_SIMULATOR)
def list_machines(db: Db, limit: Limit = 100, offset: Offset = 0) -> Any:
    """Machines with the latest reading, prediction and primary recommendation."""
    return machine_service.list_summaries(db, limit, offset)


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=MachineRecord,
    responses=CONFLICT,
    dependencies=ADMIN,
)
def register_machine(body: MachineInput, db: Db) -> Any:
    """Register a machine (admin). The code is stored upper case; a taken code is
    409 `machine_code_taken`, an unknown customer 422."""
    return machine_record_service.register(db, body)


@router.get("/archived", response_model=list[ArchivedMachine], dependencies=USER)
def list_archived_machines(db: Db) -> Any:
    """Archived machines, the latest first; their history stays readable."""
    return machine_record_service.list_archived(db)


@router.get(
    "/{id}", response_model=MachineDetail, responses=NOT_FOUND, dependencies=USER
)
def get_machine(id: int, db: Db) -> Any:
    return machine_service.detail(db, id)


@router.patch(
    "/{id}",
    response_model=MachineDetail,
    responses=NOT_FOUND | CONFLICT,
    dependencies=USER,
)
def patch_machine(id: int, body: UpdateMachine, db: Db) -> Any:
    """Change the simulator scenario (demo control). 409 `machine_archived`."""
    return machine_service.update(db, id, body)


@router.patch(
    "/{id}/record",
    response_model=MachineRecord,
    responses=NOT_FOUND | CONFLICT,
    dependencies=ADMIN,
)
def edit_machine(id: int, body: MachineEdit, db: Db) -> Any:
    """Edit the master data (admin). A new criticality also sets its hourly
    downtime cost (SPEC §5.3). 409 `machine_code_taken` or `machine_archived`."""
    return machine_record_service.edit(db, id, body)


@router.post(
    "/{id}/archive",
    response_model=MachineRecord,
    responses=NOT_FOUND | CONFLICT,
    dependencies=ADMIN,
)
def archive_machine(id: int, db: Db) -> Any:
    """Archive a machine (admin): out of the fleet, no more readings, proposed
    recommendations expire. 409 `machine_has_open_work_orders`; repeating it is
    a no-op."""
    return machine_record_service.archive(db, id)


@router.post(
    "/{id}/readings",
    status_code=status.HTTP_201_CREATED,
    response_model=IngestResult,
    responses=NOT_FOUND | NO_MODEL | CONFLICT,
    dependencies=SIMULATOR,
)
def ingest_reading(id: int, body: ReadingIn, db: Db, models: Models) -> Any:
    """Reading ingest: store the reading, predict, prescribe, store everything."""
    return prediction_service.ingest_reading(db, models, id, body)


@router.get(
    "/{id}/readings",
    response_model=list[MachineReading],
    responses=NOT_FOUND,
    dependencies=USER,
)
def list_readings(
    id: int, db: Db, since: Since = None, limit: SeriesLimit = 200
) -> Any:
    """Time series for charts: the latest `limit` readings, ts ascending."""
    return prediction_service.list_readings(db, id, since, limit)


@router.get(
    "/{id}/predictions",
    response_model=list[MachinePrediction],
    responses=NOT_FOUND,
    dependencies=USER,
)
def list_predictions(
    id: int, db: Db, since: Since = None, limit: SeriesLimit = 200
) -> Any:
    """Probability history: the latest `limit` predictions, ts ascending."""
    return prediction_service.list_predictions(db, id, since, limit)


@router.post(
    "/{id}/events",
    status_code=status.HTTP_201_CREATED,
    response_model=MachineEventOut,
    responses=NOT_FOUND | CONFLICT,
    dependencies=SIMULATOR,
)
def create_event(id: int, body: MachineEventIn, db: Db) -> Any:
    """Simulated failure (could): machine offline + corrective P1 work order.
    Completing the work order brings the machine back."""
    return work_order_service.record_failure(db, id, body.mode)
