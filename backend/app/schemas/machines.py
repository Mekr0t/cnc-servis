"""Machines: fleet overview, detail and demo control."""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator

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
    archived_at: datetime | None = Field(
        description="set once the machine is archived: no readings, out of the fleet"
    )


class UpdateMachine(BaseModel):
    """Body of PATCH /machines/{id} (demo control): the simulator scenario only.
    The record is edited by PATCH /machines/{id}/record."""

    model_config = ConfigDict(extra="forbid")

    sim_scenario: SimScenario


def _canonical_code(value: object) -> object:
    return value.strip().upper() if isinstance(value, str) else value


def _trimmed(value: object) -> object:
    return value.strip() if isinstance(value, str) else value


MachineCode = Annotated[
    str,
    BeforeValidator(_canonical_code),
    Field(min_length=1, max_length=32, pattern=r"^[A-Z0-9][A-Z0-9-]*$"),
]
MachineName = Annotated[
    str, BeforeValidator(_trimmed), Field(min_length=1, max_length=120)
]
CustomerId = Annotated[int, Field(ge=1)]


class Customer(ApiModel):
    """GET /customers item: the choices of the machine form."""

    id: int
    name: str


class MachineInput(BaseModel):
    """Body of POST /machines. The code is stored upper case."""

    customer_id: CustomerId
    code: MachineCode
    name: MachineName
    model: MachineName
    criticality: Criticality
    quality_variant: QualityVariant
    installed_at: date | None = None


class MachineEdit(BaseModel):
    """Body of PATCH /machines/{id}/record: the fields to change (at least one;
    ``installed_at: null`` clears the date)."""

    model_config = ConfigDict(extra="forbid")

    customer_id: CustomerId | None = None
    code: MachineCode | None = None
    name: MachineName | None = None
    model: MachineName | None = None
    criticality: Criticality | None = None
    quality_variant: QualityVariant | None = None
    installed_at: date | None = None

    @model_validator(mode="after")
    def _only_the_date_may_be_null(self) -> MachineEdit:
        if not self.model_fields_set:
            raise ValueError("at least one field must be given")
        for field in self.model_fields_set - {"installed_at"}:
            if getattr(self, field) is None:
                raise ValueError(f"{field} must not be null")
        return self


class MachineRecord(ApiModel):
    """The master data of a machine (POST /machines, PATCH .../record, archive)."""

    id: int
    customer_id: int
    code: str
    name: str
    model: str
    criticality: Criticality
    quality_variant: QualityVariant
    installed_at: date | None
    archived_at: datetime | None


class ArchivedMachine(ApiModel):
    """GET /machines/archived item."""

    id: int
    code: str
    name: str
    archived_at: datetime
