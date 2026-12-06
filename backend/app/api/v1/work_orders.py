from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from fastapi import status as http_status

from app.api.v1.common import CONFLICT, NOT_FOUND, Db, Limit, Offset
from app.schemas.work_orders import (
    CompleteWorkOrder,
    CreateWorkOrder,
    UpdateWorkOrder,
    WorkOrderOut,
    WorkOrderStatus,
)
from app.services import work_order_service

router = APIRouter(prefix="/work-orders", tags=["work-orders"])


@router.get("", response_model=list[WorkOrderOut])
def list_work_orders(
    db: Db,
    machine_id: int | None = None,
    status: WorkOrderStatus | None = None,
    limit: Limit = 100,
    offset: Offset = 0,
) -> Any:
    """Newest first."""
    return work_order_service.list_work_orders(db, machine_id, status, limit, offset)


@router.post(
    "",
    status_code=http_status.HTTP_201_CREATED,
    response_model=WorkOrderOut,
    responses=NOT_FOUND,
)
def create_work_order(body: CreateWorkOrder, db: Db) -> Any:
    """Manual work order without a recommendation."""
    return work_order_service.create(db, body)


@router.patch("/{id}", response_model=WorkOrderOut, responses=NOT_FOUND | CONFLICT)
def patch_work_order(id: int, body: UpdateWorkOrder, db: Db) -> Any:
    """Change status, technician or date. `done` only via .../complete.
    Cancelling the work order of a recommendation rejects the recommendation."""
    return work_order_service.update(db, id, body)


@router.post(
    "/{id}/complete", response_model=WorkOrderOut, responses=NOT_FOUND | CONFLICT
)
def complete_work_order(id: int, body: CompleteWorkOrder, db: Db) -> Any:
    """Work order `done`, recommendation `done`, machine back to normal;
    TOOL_REPLACE also increments the machine's tool_change_seq."""
    return work_order_service.complete(db, id, body)
