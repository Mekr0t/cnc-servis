from __future__ import annotations

from fastapi import APIRouter
from fastapi import status as http_status

from app.api.v1.common import (
    CONFLICT,
    NOT_FOUND,
    NOT_IMPLEMENTED,
    Limit,
    Offset,
    not_implemented,
)
from app.schemas.work_orders import (
    CompleteWorkOrder,
    CreateWorkOrder,
    UpdateWorkOrder,
    WorkOrderOut,
    WorkOrderStatus,
)

router = APIRouter(prefix="/work-orders", tags=["work-orders"])


@router.get("", response_model=list[WorkOrderOut], responses=NOT_IMPLEMENTED)
def list_work_orders(
    machine_id: int | None = None,
    status: WorkOrderStatus | None = None,
    limit: Limit = 100,
    offset: Offset = 0,
) -> list[WorkOrderOut]:
    not_implemented("ARCH-07")


@router.post(
    "",
    status_code=http_status.HTTP_201_CREATED,
    response_model=WorkOrderOut,
    responses=NOT_FOUND | NOT_IMPLEMENTED,
)
def create_work_order(body: CreateWorkOrder) -> WorkOrderOut:
    """Manual work order without a recommendation."""
    not_implemented("ARCH-07")


@router.patch(
    "/{id}",
    response_model=WorkOrderOut,
    responses=NOT_FOUND | CONFLICT | NOT_IMPLEMENTED,
)
def patch_work_order(id: int, body: UpdateWorkOrder) -> WorkOrderOut:
    """Change status, technician or date. `done` only via .../complete."""
    not_implemented("ARCH-07")


@router.post(
    "/{id}/complete",
    response_model=WorkOrderOut,
    responses=NOT_FOUND | CONFLICT | NOT_IMPLEMENTED,
)
def complete_work_order(id: int, body: CompleteWorkOrder) -> WorkOrderOut:
    """Work order `done`, recommendation `done`, machine back to `normal`;
    TOOL_REPLACE also increments the machine's tool_change_seq."""
    not_implemented("ARCH-07")
