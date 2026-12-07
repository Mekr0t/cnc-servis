"""Reference data: action catalog (SPEC §5.2) and technicians."""

from __future__ import annotations

from enum import StrEnum

from pydantic import Field

from app.schemas.common import ApiModel


class ActionType(StrEnum):
    immediate = "immediate"
    preventive = "preventive"
    parameter = "parameter"
    planning = "planning"
    monitoring = "monitoring"


class ActionOut(ApiModel):
    code: str
    name: str
    action_type: ActionType
    description: str
    parts_cost_eur: float
    labor_hours: float
    downtime_hours: float
    productivity_loss_hours: float
    effectiveness: dict[str, float] = Field(
        description="mode risk reduction per failure mode, e.g. {'HDF': 0.9}"
    )
    applicability: dict[str, float | str] = Field(
        description="conditions under which the action qualifies, "
        "e.g. {'tool_wear_min_gte': 60}"
    )
    active: bool


class TechnicianOut(ApiModel):
    id: int
    name: str
    specialization: str
    email: str
    active: bool
