"""Read-only insight endpoints: models, fleet KPIs, dataset analysis."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from app.api.v1.common import UNAVAILABLE, AppSettings, Db
from app.schemas.analytics import DatasetAnalysis, FleetKpis
from app.schemas.ml_models import ModelsReport
from app.services import insights_service

router = APIRouter()


@router.get(
    "/models", response_model=ModelsReport, responses=UNAVAILABLE, tags=["models"]
)
def get_models(db: Db, settings: AppSettings) -> Any:
    """Active model, algorithm comparison and the what-if input ranges."""
    return insights_service.models_report(db, settings.reports_dir)


@router.get(
    "/analytics/fleet",
    response_model=FleetKpis,
    tags=["analytics"],
)
def fleet_kpis(db: Db) -> Any:
    """Machine counts by status, open recommendations by priority, expected and
    avoided loss."""
    return insights_service.fleet_kpis(db)


@router.get(
    "/analytics/dataset",
    response_model=DatasetAnalysis,
    responses=UNAVAILABLE,
    tags=["analytics"],
)
def dataset_analysis(settings: AppSettings) -> Any:
    """Dataset summary and the data of the 2 EDA charts (ml/reports/eda.json)."""
    return insights_service.dataset_analysis(settings.reports_dir)
