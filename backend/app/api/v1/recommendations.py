from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.common import (
    CONFLICT,
    NOT_FOUND,
    NOT_IMPLEMENTED,
    Limit,
    Offset,
    not_implemented,
)
from app.schemas.common import Priority
from app.schemas.recommendations import (
    AcceptRecommendation,
    RecommendationOut,
    RecommendationStatus,
    RejectRecommendation,
)
from app.schemas.work_orders import WorkOrderOut

router = APIRouter(prefix="/recommendations", tags=["recommendations"])


@router.get("", response_model=list[RecommendationOut], responses=NOT_IMPLEMENTED)
def list_recommendations(
    status: RecommendationStatus | None = None,
    priority: Priority | None = None,
    machine_id: int | None = None,
    limit: Limit = 100,
    offset: Offset = 0,
) -> list[RecommendationOut]:
    """Newest first. Alternatives are separate items with is_primary = false."""
    not_implemented("ARCH-07")


@router.post(
    "/{id}/accept",
    response_model=WorkOrderOut,
    responses=NOT_FOUND | CONFLICT | NOT_IMPLEMENTED,
)
def accept_recommendation(id: int, body: AcceptRecommendation) -> WorkOrderOut:
    """Create a work order; the recommendation moves to `accepted`."""
    not_implemented("ARCH-07")


@router.post(
    "/{id}/reject",
    response_model=RecommendationOut,
    responses=NOT_FOUND | CONFLICT | NOT_IMPLEMENTED,
)
def reject_recommendation(id: int, body: RejectRecommendation) -> RecommendationOut:
    """Reject with a required rationale; the recommendation moves to `rejected`."""
    not_implemented("ARCH-07")
