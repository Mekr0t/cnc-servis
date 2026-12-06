"""Machines: fleet overview, detail and demo control."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field, model_validator

from app.schemas.common import (
    ApiModel,
    Criticality,
    MachineStatus,
    QualityVariant,
    SimScenario,
)
from app.schemas.predictions import PredictionBrief
from app.schemas.readings import MachineReading
from app.schemas.recommendations import RecommendationBrief


class MachineSummary(ApiModel):
    """GET /machines item: the machine with its latest data (dashboard)."""

    id: int
    code: str
    name: str
    customer_name: str
    criticality: Criticality
    quality_variant: QualityVariant
    status: MachineStatus
    sim_scenario: SimScenario
    tool_change_seq: int = Field(
        description="incremented by a completed TOOL_REPLACE; the simulator resets "
        "the tool wear when it grows (SPEC §6)"
    )
    latest_reading: MachineReading | None
    latest_prediction: PredictionBrief | None
    primary_recommendation: RecommendationBrief | None = Field(
        description="the open primary recommendation with the highest priority"
    )


class MachineDetail(MachineSummary):
    """GET /machines/{id}."""

    customer_id: int
    model: str
    hourly_downtime_cost_eur: float
    installed_at: date | None


class UpdateMachine(BaseModel):
    """Body of PATCH /machines/{id} (demo control). At least one field."""

    criticality: Criticality | None = None
    quality_variant: QualityVariant | None = None
    sim_scenario: SimScenario | None = None

    @model_validator(mode="after")
    def _not_empty(self) -> UpdateMachine:
        if not self.model_fields_set:
            raise ValueError("at least one field must be given")
        return self
