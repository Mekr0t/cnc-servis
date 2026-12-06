"""Sensor readings: ingest (simulator) and time series (charts)."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, Field

from app.schemas.common import ApiModel, QualityVariant

# Physically plausible input bounds, the same as ml/src/clean.py (BOUNDS).
# Values outside them are rejected with 422 (ingest and /predict).
AirTempK = Annotated[float, Field(ge=270, le=330, description="K")]
ProcessTempK = Annotated[float, Field(ge=280, le=340, description="K")]
RotationalSpeedRpm = Annotated[int, Field(ge=500, le=5000, description="rpm")]
TorqueNm = Annotated[float, Field(ge=0, le=200, description="Nm")]
ToolWearMin = Annotated[int, Field(ge=0, le=500, description="min")]


class ReadingSource(StrEnum):
    simulator = "simulator"
    manual = "manual"
    import_ = "import"


class SensorValues(BaseModel):
    """The five measured values of one reading."""

    air_temp_k: AirTempK
    process_temp_k: ProcessTempK
    rotational_speed_rpm: RotationalSpeedRpm
    torque_nm: TorqueNm
    tool_wear_min: ToolWearMin


class ReadingIn(SensorValues):
    """Body of POST /machines/{id}/readings.

    `quality_variant` is taken from the machine and `ts` is set by the server.
    """

    source: ReadingSource = ReadingSource.simulator


class MachineReading(ApiModel):
    id: int
    machine_id: int
    ts: datetime
    quality_variant: QualityVariant
    air_temp_k: float
    process_temp_k: float
    rotational_speed_rpm: int
    torque_nm: float
    tool_wear_min: int
    source: ReadingSource
