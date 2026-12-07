"""Shared API types: enums from SPEC §2 and value objects used by several resources.

Units follow SPEC: K, rpm, Nm, min, W, EUR. Enum values are the DB values.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


class ApiModel(BaseModel):
    """Base of all response models (readable from ORM objects)."""

    model_config = ConfigDict(from_attributes=True)


class Criticality(StrEnum):
    A = "A"
    B = "B"
    C = "C"


class QualityVariant(StrEnum):
    L = "L"
    M = "M"
    H = "H"


class MachineStatus(StrEnum):
    ok = "ok"
    attention = "attention"
    warning = "warning"
    critical = "critical"
    maintenance = "maintenance"
    offline = "offline"


class SimScenario(StrEnum):
    normal = "normal"
    overheat = "overheat"
    overload = "overload"
    power = "power"
    wear = "wear"


class Priority(StrEnum):
    P1 = "P1"
    P2 = "P2"
    P3 = "P3"
    P4 = "P4"


class FailureMode(StrEnum):
    """Modelled failure modes (order of app.ml.inference.MODE_LABELS)."""

    TWF = "TWF"
    HDF = "HDF"
    PWF = "PWF"
    OSF = "OSF"


Probability = Annotated[float, Field(ge=0, le=1)]


class ModeProbabilities(BaseModel):
    """Unconditional P(mode m fails | reading) for the four modelled modes."""

    TWF: Probability
    HDF: Probability
    PWF: Probability
    OSF: Probability


class Derived(BaseModel):
    """Derived values of a reading (features.derive) and the learned tool life."""

    delta_t_k: float
    power_w: float
    strain_min_nm: float
    tool_life_remaining_min: float = Field(
        description="TOOL_LIFE_LIMIT_MIN - tool wear; negative past the limit"
    )
    tool_life_remaining_pred_min: float | None = Field(
        default=None,
        ge=0,
        description="learned estimate of the remaining tool life in minutes of "
        "tool use (rounded to 0.1); null when no RUL model is loaded or for "
        "predictions stored before it existed",
    )


class TopFactor(BaseModel):
    """One feature contribution to the failure probability (SHAP, SPEC §4.6)."""

    feature: str
    value: float
    contribution: float


class ErrorResponse(BaseModel):
    """Error body of 4xx/5xx responses (FastAPI standard). For 422 `detail` is a
    list of validation errors instead (`HTTPValidationError`)."""

    detail: str
