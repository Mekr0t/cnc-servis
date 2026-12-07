"""Recommendations of the prescriptive engine (SPEC §5) and dispatcher decisions."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

from app.schemas.common import ApiModel, Criticality, FailureMode, Priority


class RecommendationStatus(StrEnum):
    proposed = "proposed"
    accepted = "accepted"
    rejected = "rejected"
    expired = "expired"
    done = "done"


class Factors(BaseModel):
    """Breakdown of the decision behind a recommendation (risk, cost, time, priority).

    Filled by the prescriptive engine; the field set is part of the contract.
    """

    p_failure: float = Field(ge=0, le=1, description="failure probability")
    most_likely_mode: FailureMode | None = Field(
        description="argmax of the mode probabilities; null without a failure signal"
    )
    risk_eur: float = Field(description="expected loss without intervention")
    action_cost_eur: float
    net_benefit_eur: float
    downtime_hours: float
    criticality: Criticality
    hourly_downtime_cost_eur: float
    deadline_hours: float = Field(description="hours from the prediction to deadline")


class WhatIfRecommendation(BaseModel):
    """A recommendation as the engine returns it (also from /predict, not stored)."""

    action_code: str
    action_name: str
    is_primary: bool
    priority: Priority
    risk_eur: float
    action_cost_eur: float
    net_benefit_eur: float
    deadline_at: datetime
    rationale: str = Field(description="one-sentence explanation in English")
    factors: Factors


class RecommendationOut(ApiModel):
    """A stored recommendation (GET /recommendations, dispatcher)."""

    id: int
    prediction_id: int
    machine_id: int
    machine_code: str
    action_code: str
    action_name: str
    is_primary: bool = Field(
        description="the engine's choice; the others are alternatives "
        "for the same prediction with the same risk_eur"
    )
    priority: Priority
    status: RecommendationStatus
    risk_eur: float
    action_cost_eur: float
    net_benefit_eur: float
    deadline_at: datetime
    rationale: str
    factors: Factors
    decided_at: datetime | None
    decision_note: str | None
    created_at: datetime
    updated_at: datetime


class RecommendationBrief(ApiModel):
    """The primary open recommendation of a machine (fleet overview)."""

    id: int
    action_code: str
    action_name: str
    priority: Priority


class AcceptRecommendation(BaseModel):
    """Body of POST /recommendations/{id}/accept: creates a work order."""

    technician_id: int | None = None
    planned_for: datetime | None = Field(
        default=None, description="ISO 8601; without a zone it is taken as UTC"
    )
    note: str | None = None


class RejectRecommendation(BaseModel):
    """Body of POST /recommendations/{id}/reject: the rationale is required."""

    note: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
    ]
