from __future__ import annotations

from fastapi import APIRouter, status

from app.api.v1.common import (
    NO_MODEL,
    NOT_FOUND,
    NOT_IMPLEMENTED,
    Limit,
    Offset,
    SeriesLimit,
    Since,
    not_implemented,
)
from app.schemas.events import MachineEventIn, MachineEventOut
from app.schemas.machines import MachineDetail, MachineSummary, UpdateMachine
from app.schemas.predictions import IngestResult, MachinePrediction
from app.schemas.readings import MachineReading, ReadingIn

router = APIRouter(prefix="/machines", tags=["machines"])


@router.get("", response_model=list[MachineSummary], responses=NOT_IMPLEMENTED)
def list_machines(limit: Limit = 100, offset: Offset = 0) -> list[MachineSummary]:
    """Machines with the latest reading, prediction and primary recommendation."""
    not_implemented("ARCH-07")


@router.get(
    "/{id}", response_model=MachineDetail, responses=NOT_FOUND | NOT_IMPLEMENTED
)
def get_machine(id: int) -> MachineDetail:
    not_implemented("ARCH-07")


@router.patch(
    "/{id}", response_model=MachineDetail, responses=NOT_FOUND | NOT_IMPLEMENTED
)
def patch_machine(id: int, body: UpdateMachine) -> MachineDetail:
    """Change criticality, quality variant or simulator scenario (demo control)."""
    not_implemented("ARCH-07")


@router.post(
    "/{id}/readings",
    status_code=status.HTTP_201_CREATED,
    response_model=IngestResult,
    responses=NOT_FOUND | NO_MODEL | NOT_IMPLEMENTED,
)
def ingest_reading(id: int, body: ReadingIn) -> IngestResult:
    """Reading ingest: store the reading, predict, prescribe, store everything."""
    not_implemented("ARCH-06")


@router.get(
    "/{id}/readings",
    response_model=list[MachineReading],
    responses=NOT_FOUND | NOT_IMPLEMENTED,
)
def list_readings(
    id: int, since: Since = None, limit: SeriesLimit = 200
) -> list[MachineReading]:
    """Time series for charts: the latest `limit` readings, ts ascending."""
    not_implemented("ARCH-06")


@router.get(
    "/{id}/predictions",
    response_model=list[MachinePrediction],
    responses=NOT_FOUND | NOT_IMPLEMENTED,
)
def list_predictions(
    id: int, since: Since = None, limit: SeriesLimit = 200
) -> list[MachinePrediction]:
    """Probability history: the latest `limit` predictions, ts ascending."""
    not_implemented("ARCH-06")


@router.post(
    "/{id}/events",
    status_code=status.HTTP_201_CREATED,
    response_model=MachineEventOut,
    responses=NOT_FOUND | NOT_IMPLEMENTED,
)
def create_event(id: int, body: MachineEventIn) -> MachineEventOut:
    """Simulated failure (could): machine offline + corrective P1 work order."""
    not_implemented("ARCH-09")
