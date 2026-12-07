"""Reading ingest, what-if prediction and the time series (SPEC §3, ARCH-06)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.ml.explain import top_factors
from app.ml.features import build_features, derive
from app.ml.inference import (
    failure_probability,
    mode_probabilities,
    remaining_tool_life,
)
from app.ml.registry import ModelBundle
from app.models import Prediction, SensorReading
from app.schemas.predictions import (
    IngestResult,
    MachinePrediction,
    WhatIfInput,
    WhatIfPrediction,
)
from app.schemas.readings import ReadingIn, SensorValues
from app.schemas.recommendations import WhatIfRecommendation
from app.services import machine_service, recommendation_service
from app.services.model_service import ModelRuntime
from app.services.prescriptive.config import DEFAULT_CONFIG
from app.services.prescriptive.engine import (
    EngineResult,
    MachineContext,
    PredictionInput,
    ReadingInput,
    recommend,
)


@dataclass(frozen=True)
class ModelOutput:
    failure_probability: float
    threshold: float
    is_failure_predicted: bool
    mode_probabilities: dict[str, float]
    derived: dict[str, float]
    top_factors: list[dict[str, Any]] | None = None


def run_models(
    bundle: ModelBundle, values: Mapping[str, Any], quality_variant: str
) -> ModelOutput:
    """Both models on one reading, with the features of app.ml.features."""
    row = {"quality_variant": quality_variant, **values}
    x = build_features(pd.DataFrame([row]))
    p = failure_probability(bundle.binary, x[bundle.binary_features])[0]
    modes = mode_probabilities(bundle.modes, x[bundle.mode_features])[0]
    predicted = p >= bundle.threshold
    derived = derive(row)
    if bundle.rul is not None and bundle.rul_features is not None:
        # Learned estimate next to the rule-based tool_life_remaining_min; the
        # engine keeps using the rule (ADR 0003). Omitted without the RUL model.
        rul = remaining_tool_life(bundle.rul, x[bundle.rul_features])[0]
        derived["tool_life_remaining_pred_min"] = round(rul, 1)
    factors = None
    if predicted and bundle.explainer is not None:  # SPEC §4.6: only above threshold
        # No positive contribution -> null, like below the threshold (UI empty state)
        factors = top_factors(bundle.explainer, x[bundle.binary_features])[0] or None
    return ModelOutput(
        failure_probability=p,
        threshold=bundle.threshold,
        is_failure_predicted=predicted,
        mode_probabilities=modes,
        derived=derived,
        top_factors=factors,
    )


def _confirmed(
    db: Session, machine_id: int, out: ModelOutput, current_id: int, k: int
) -> ModelOutput:
    """``out`` with the probabilities confirmed over the machine's last ``k``
    predictions (the current one included): the minimum, per value. A machine
    with fewer predictions uses the ones it has. Threshold and derived values
    stay the current ones."""
    previous = db.execute(
        select(Prediction.failure_probability, Prediction.mode_probabilities)
        .where(Prediction.machine_id == machine_id, Prediction.id != current_id)
        .order_by(Prediction.ts.desc(), Prediction.id.desc())
        .limit(k - 1)
    ).all()
    return replace(
        out,
        failure_probability=min([out.failure_probability, *(p for p, _ in previous)]),
        mode_probabilities={
            m: min([v, *(modes.get(m, 0.0) for _, modes in previous)])
            for m, v in out.mode_probabilities.items()
        },
    )


def _engine(
    db: Session,
    out: ModelOutput,
    values: SensorValues,
    context: MachineContext,
    now: datetime,
) -> EngineResult:
    return recommend(
        PredictionInput(
            failure_probability=out.failure_probability,
            threshold=out.threshold,
            mode_probabilities=out.mode_probabilities,
            derived=out.derived,
        ),
        ReadingInput(**values.model_dump(include=set(SensorValues.model_fields))),
        context,
        recommendation_service.active_catalog(db),
        now,
    )


def prediction_out(pred: Prediction) -> MachinePrediction:
    return MachinePrediction(
        id=pred.id,
        reading_id=pred.reading_id,
        ts=pred.ts,
        model_version=pred.model.version,
        failure_probability=pred.failure_probability,
        threshold=pred.model.threshold or 0.0,
        is_failure_predicted=pred.is_failure_predicted,
        mode_probabilities=pred.mode_probabilities,
        derived=pred.derived,
        top_factors=pred.top_factors,
    )


def ingest_reading(
    db: Session,
    runtime: ModelRuntime,
    machine_id: int,
    body: ReadingIn,
    now: datetime | None = None,
) -> IngestResult:
    """Store the reading, predict, prescribe, store everything; commit."""
    now = now or datetime.now(UTC)
    machine = machine_service.get_active(db, machine_id, lock=True)
    models = runtime.active(db)

    reading = SensorReading(
        machine_id=machine.id,
        ts=now,
        quality_variant=machine.quality_variant,
        source=body.source,
        **body.model_dump(include=set(SensorValues.model_fields)),
    )
    values = body.model_dump(include=set(SensorValues.model_fields))
    out = run_models(models.bundle, values, machine.quality_variant)
    pred = Prediction(
        reading=reading,
        machine_id=machine.id,
        model=models.binary,
        ts=now,
        failure_probability=out.failure_probability,
        is_failure_predicted=out.is_failure_predicted,
        mode_probabilities=out.mode_probabilities,
        derived=out.derived,
        top_factors=out.top_factors,
    )
    db.add(pred)
    db.flush()

    context = MachineContext(machine.criticality, machine.hourly_downtime_cost_eur)
    confirmed = _confirmed(
        db, machine.id, out, pred.id, DEFAULT_CONFIG.confirm_predictions
    )
    result = _engine(db, confirmed, body, context, now)
    rows = recommendation_service.persist(db, machine, pred, result.recommendations)
    recommendation_service.refresh_machine_status(db, machine)
    db.commit()

    return IngestResult(
        reading_id=reading.id,
        prediction=prediction_out(pred),
        recommendations=[recommendation_service.recommendation_out(r) for r in rows],
    )


def what_if(
    db: Session, runtime: ModelRuntime, body: WhatIfInput, now: datetime | None = None
) -> WhatIfPrediction:
    """Prediction and recommendations for given values; stores nothing."""
    now = now or datetime.now(UTC)
    bundle = runtime.require_bundle()
    if body.machine_id is not None:
        machine = machine_service.get(db, body.machine_id)
        context = MachineContext(machine.criticality, machine.hourly_downtime_cost_eur)
    else:
        context = MachineContext(
            DEFAULT_CONFIG.default_criticality,
            DEFAULT_CONFIG.default_hourly_downtime_cost_eur,
        )
    out = run_models(
        bundle,
        body.model_dump(include=set(SensorValues.model_fields)),
        body.quality_variant,
    )
    result = _engine(db, out, body, context, now)
    return WhatIfPrediction(
        model_version=bundle.version,
        failure_probability=out.failure_probability,
        threshold=out.threshold,
        is_failure_predicted=out.is_failure_predicted,
        mode_probabilities=out.mode_probabilities,
        derived=out.derived,
        top_factors=out.top_factors,
        priority=result.priority if result.recommendations else None,
        recommendations=[
            WhatIfRecommendation.model_validate(r, from_attributes=True)
            for r in result.recommendations
        ],
    )


def list_readings(
    db: Session, machine_id: int, since: datetime | None, limit: int
) -> Sequence[SensorReading]:
    """The latest ``limit`` readings (after ``since``), ts ascending."""
    machine_service.get(db, machine_id)
    query = select(SensorReading).where(SensorReading.machine_id == machine_id)
    if since is not None:
        query = query.where(SensorReading.ts > since)
    rows = db.scalars(query.order_by(SensorReading.ts.desc()).limit(limit)).all()
    return rows[::-1]


def list_predictions(
    db: Session, machine_id: int, since: datetime | None, limit: int
) -> list[MachinePrediction]:
    """The latest ``limit`` predictions (after ``since``), ts ascending."""
    machine_service.get(db, machine_id)
    query = (
        select(Prediction)
        .options(joinedload(Prediction.model))
        .where(Prediction.machine_id == machine_id)
    )
    if since is not None:
        query = query.where(Prediction.ts > since)
    rows = db.scalars(query.order_by(Prediction.ts.desc()).limit(limit)).all()
    return [prediction_out(p) for p in reversed(rows)]
