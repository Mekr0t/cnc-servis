from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from app.api.v1.common import CONFLICT, NOT_FOUND, Db, Limit, Offset
from app.schemas.common import Priority
from app.schemas.recommendations import (
    AcceptRecommendation,
    RecommendationOut,
    RecommendationStatus,
    RejectRecommendation,
)
from app.schemas.work_orders import WorkOrderOut
from app.services import work_order_service

router = APIRouter(prefix="/recommendations", tags=["recommendations"])


@router.get("", response_model=list[RecommendationOut])
def list_recommendations(
    db: Db,
    status: RecommendationStatus | None = None,
    priority: Priority | None = None,
    machine_id: int | None = None,
    limit: Limit = 100,
    offset: Offset = 0,
) -> Any:
    """Newest first. Alternatives are separate items with is_primary = false."""
    return work_order_service.list_recommendations(
        db, status, priority, machine_id, limit, offset
    )


@router.post(
    "/{id}/accept", response_model=WorkOrderOut, responses=NOT_FOUND | CONFLICT
)
def accept_recommendation(id: int, body: AcceptRecommendation, db: Db) -> Any:
    """Create a work order; the recommendation moves to `accepted`."""
    return work_order_service.accept(db, id, body)


@router.post(
    "/{id}/reject", response_model=RecommendationOut, responses=NOT_FOUND | CONFLICT
)
def reject_recommendation(id: int, body: RejectRecommendation, db: Db) -> Any:
    """Reject with a required rationale; the recommendation moves to `rejected`."""
    return work_order_service.reject(db, id, body)
