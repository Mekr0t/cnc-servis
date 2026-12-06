"""GET /models and GET /analytics/dataset: the training reports of ml/reports.

``metrics.json`` (AI-04..AI-07) and ``eda.json`` (AI-02) are produced by the
training scripts and baked into the api image (``REPORTS_DIR``).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import MlModel, ModelTask
from app.schemas.analytics import DatasetAnalysis
from app.schemas.ml_models import ActiveModel, ModelsReport
from app.services.errors import UnavailableError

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
