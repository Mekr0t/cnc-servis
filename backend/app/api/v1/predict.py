from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.common import NO_MODEL, NOT_FOUND, NOT_IMPLEMENTED, not_implemented
from app.schemas.predictions import WhatIfInput, WhatIfPrediction

router = APIRouter(tags=["predict"])


@router.post(
    "/predict",
    response_model=WhatIfPrediction,
    responses=NOT_FOUND | NO_MODEL | NOT_IMPLEMENTED,
)
def predict(body: WhatIfInput) -> WhatIfPrediction:
    """What-if: stateless prediction and recommendations. Stores nothing."""
    not_implemented("ARCH-06")
