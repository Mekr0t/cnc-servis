from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from app.api.v1.common import NO_MODEL, NOT_FOUND, Db, Models
from app.schemas.predictions import WhatIfInput, WhatIfPrediction
from app.services import prediction_service

router = APIRouter(tags=["predict"])


@router.post(
    "/predict", response_model=WhatIfPrediction, responses=NOT_FOUND | NO_MODEL
)
def predict(body: WhatIfInput, db: Db, models: Models) -> Any:
    """What-if: stateless prediction and recommendations. Stores nothing."""
    return prediction_service.what_if(db, models, body)
