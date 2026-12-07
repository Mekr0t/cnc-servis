"""Read-only insights: the training reports (GET /models, /analytics/dataset) and
the fleet KPIs (GET /analytics/fleet).

``metrics.json`` (AI-04..AI-07) and ``eda.json`` (AI-02) are produced by the
training scripts and baked into the api image (``REPORTS_DIR``).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session

from app.models import Machine, MlModel, ModelTask, Recommendation
from app.schemas.analytics import (
    DatasetAnalysis,
    FleetKpis,
    PriorityCounts,
    StatusCounts,
)
from app.schemas.common import MachineStatus, Priority
from app.schemas.ml_models import ActiveModel, ModelsReport
from app.schemas.recommendations import RecommendationStatus
from app.services.errors import UnavailableError
from app.services.recommendation_service import OPEN

METRICS_FILE = "metrics.json"
EDA_FILE = "eda.json"


def _read(reports_dir: Path, name: str) -> dict[str, Any]:
    path = reports_dir / name
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise UnavailableError(
            f"{name} not found in {reports_dir}: run the training (trainer) first"
        ) from None
    except ValueError as exc:
        raise UnavailableError(f"{name} is not valid JSON: {exc}") from exc


def models_report(db: Session, reports_dir: Path) -> ModelsReport:
    metrics = _read(reports_dir, METRICS_FILE)
    threshold = metrics.get("threshold")
    if isinstance(threshold, dict) and "pr_curve" not in threshold:
        # The deployed model's PR curve is the winner's candidate entry.
        winner = (metrics.get("winner") or {}).get("name")
        curves = {
            c.get("name"): c.get("pr_curve") for c in metrics.get("candidates", [])
        }
        metrics["threshold"] = {**threshold, "pr_curve": curves.get(winner)}
    active = db.scalar(
        select(MlModel).where(MlModel.task == ModelTask.binary, MlModel.is_active)
    )
    return ModelsReport.model_validate(
        {
            **metrics,
            "active_model": (
                ActiveModel(
                    version=active.version,
                    algorithm=active.algorithm,
                    threshold=active.threshold or 0.0,
                    trained_at=active.trained_at,
                )
                if active
                else None
            ),
        }
    )


def dataset_analysis(reports_dir: Path) -> DatasetAnalysis:
    return DatasetAnalysis.model_validate(_read(reports_dir, EDA_FILE))


def fleet_kpis(db: Session) -> FleetKpis:
    """KPIs of the fleet overview (SPEC §3)."""
    by_status = dict(
        db.execute(
            select(Machine.status, func.count())
            .where(Machine.archived_at.is_(None))
            .group_by(Machine.status)
        ).all()
    )
    by_priority = dict(
        db.execute(
            select(Recommendation.priority, func.count())
            .join(Machine)
            .where(Recommendation.status.in_(OPEN), Machine.archived_at.is_(None))
            .group_by(Recommendation.priority)
        ).all()
    )
    # Per machine the risk of its most recent open primary recommendation:
    # alternatives repeat the same risk_eur, so only the primary one counts.
    latest_risk = db.scalars(
        select(Recommendation.risk_eur)
        .join(Machine)
        .where(
            Recommendation.status.in_(OPEN),
            Recommendation.is_primary,
            Machine.archived_at.is_(None),
        )
        .ext(distinct_on(Recommendation.machine_id))
        .order_by(Recommendation.machine_id, Recommendation.updated_at.desc())
    ).all()
    # A completed action with a negative net benefit (it cost more than the
    # risk it removed) avoided nothing; it does not reduce the avoided loss.
    avoided = db.scalar(
        select(
            func.coalesce(func.sum(func.greatest(Recommendation.net_benefit_eur, 0)), 0)
        )
        .select_from(Recommendation)
        .join(Machine)
        .where(
            Recommendation.status == RecommendationStatus.done,
            Machine.archived_at.is_(None),
        )
    )
    return FleetKpis(
        machine_counts_by_status=StatusCounts(
            **{s.value: by_status.get(s, 0) for s in MachineStatus}
        ),
        open_recommendations_by_priority=PriorityCounts(
            **{p.value: by_priority.get(p, 0) for p in Priority}
        ),
        expected_loss_eur=round(sum(latest_risk), 2),
        avoided_loss_eur=round(float(avoided or 0), 2),
    )
