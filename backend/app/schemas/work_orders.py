"""Work orders: dispatcher workflow from an accepted recommendation to completion."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field, model_validator

from app.schemas.common import ApiModel, Priority


class WorkOrderKind(StrEnum):
    preventive = "preventive"
    corrective = "corrective"
    inspection = "inspection"
    parameter_change = "parameter_change"


class WorkOrderStatus(StrEnum):
    new = "new"
    planned = "planned"
    in_progress = "in_progress"
    done = "done"
    cancelled = "cancelled"


class UpdateWorkOrderStatus(StrEnum):
    """Statuses settable via PATCH; `done` only via POST .../complete."""

    new = "new"
    planned = "planned"
    in_progress = "in_progress"
    cancelled = "cancelled"


class WorkOrderOut(ApiModel):
    id: int
    machine_id: int
    machine_code: str
    recommendation_id: int | None
    technician_id: int | None
    technician_name: str | None
    action_code: str
    action_name: str
    kind: WorkOrderKind
    priority: Priority
    status: WorkOrderStatus
    planned_for: datetime | None
    started_at: datetime | None
    completed_at: datetime | None
    actual_cost_eur: float | None
    notes: str | None
    created_at: datetime


class CreateWorkOrder(BaseModel):
    """Body of POST /work-orders (manual work order, without a recommendation)."""

    machine_id: int
    action_code: str
    kind: WorkOrderKind
    priority: Priority
    technician_id: int | None = None
    planned_for: datetime | None = None
    notes: str | None = None


class UpdateWorkOrder(BaseModel):
    """Body of PATCH /work-orders/{id}. At least one field; null clears a field."""

    status: UpdateWorkOrderStatus | None = None
    technician_id: int | None = None
    planned_for: datetime | None = None

    @model_validator(mode="after")
    def _not_empty(self) -> UpdateWorkOrder:
        if not self.model_fields_set:
            raise ValueError("at least one field must be given")
        if "status" in self.model_fields_set and self.status is None:
            raise ValueError("status cannot be null")
        return self


class CompleteWorkOrder(BaseModel):
    """Body of POST /work-orders/{id}/complete."""

    actual_cost_eur: float | None = Field(default=None, ge=0)
    notes: str | None = None
