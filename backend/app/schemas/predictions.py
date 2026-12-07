"""Predictions: stored history, the ingest result and the stateless what-if."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common import (
    ApiModel,
    Derived,
    ModeProbabilities,
    Priority,
    Probability,
    QualityVariant,
    TopFactor,
)
from app.schemas.readings import SensorValues
from app.schemas.recommendations import RecommendationOut, WhatIfRecommendation


class MachinePrediction(ApiModel):
    """A stored prediction (GET /machines/{id}/predictions item, SPEC §3)."""

    id: int
    reading_id: int
    ts: datetime = Field(description="timestamp of the reading")
    model_version: str
    failure_probability: Probability
    threshold: Probability = Field(
        description="threshold of the model that made the prediction"
    )
    is_failure_predicted: bool
    mode_probabilities: ModeProbabilities
    derived: Derived
    top_factors: list[TopFactor] | None = Field(
        description="only when failure_probability >= threshold, otherwise null"
    )


class PredictionBrief(ApiModel):
    """The latest prediction of a machine (fleet overview)."""

    ts: datetime
    failure_probability: Probability
    is_failure_predicted: bool


class IngestResult(BaseModel):
    """Response of POST /machines/{id}/readings."""

    reading_id: int
    prediction: MachinePrediction
    recommendations: list[RecommendationOut] = Field(
        description="recommendations created or updated by this reading"
    )


class WhatIfInput(SensorValues):
    """Body of POST /predict (what-if). Stores nothing."""

    machine_id: int | None = Field(
        default=None,
        description="machine context (criticality, downtime cost); "
        "without it criticality B and 150 EUR/h are used",
    )
    quality_variant: QualityVariant


class WhatIfPrediction(BaseModel):
    """Response of POST /predict."""

    model_version: str
    failure_probability: Probability
    threshold: Probability
    is_failure_predicted: bool
    mode_probabilities: ModeProbabilities
    derived: Derived
    top_factors: list[TopFactor] | None
    priority: Priority | None = Field(description="priority of the primary action")
    recommendations: list[WhatIfRecommendation]
