"""Read-only insight endpoints: models, fleet KPIs, dataset analysis."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.common import NOT_IMPLEMENTED, not_implemented
from app.schemas.analytics import DatasetAnalysis, FleetKpis
from app.schemas.ml_models import ModelsReport

router = APIRouter()


@router.get(
    "/models", response_model=ModelsReport, responses=NOT_IMPLEMENTED, tags=["models"]
)
def get_models() -> ModelsReport:
    """Active model, algorithm comparison and the what-if input ranges."""
    not_implemented("ARCH-06")


@router.get(
    "/analytics/fleet",
    response_model=FleetKpis,
    responses=NOT_IMPLEMENTED,
    tags=["analytics"],
)
def fleet_kpis() -> FleetKpis:
    not_implemented("ARCH-07")


@router.get(
    "/analytics/dataset",
    response_model=DatasetAnalysis,
    responses=NOT_IMPLEMENTED,
    tags=["analytics"],
)
def dataset_analysis() -> DatasetAnalysis:
    """Dataset summary and the data of the 2 EDA charts (ml/reports/eda.json)."""
    not_implemented("ARCH-06")
