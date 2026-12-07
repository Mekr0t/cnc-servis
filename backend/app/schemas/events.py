"""Simulated failures (SPEC §6, could, SIM_FAILURES=true)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.schemas.common import ApiModel, FailureMode


class MachineEventIn(BaseModel):
    type: Literal["failure"] = "failure"
    mode: FailureMode


class MachineEventOut(ApiModel):
    id: int
    machine_id: int
    type: Literal["failure"]
    mode: FailureMode
    ts: datetime
