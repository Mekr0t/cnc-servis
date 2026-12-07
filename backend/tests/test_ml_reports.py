"""The report schemas of GET /models and /analytics/dataset against the real
training reports (ml/reports), when the repo has them."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.schemas.analytics import DatasetAnalysis
from app.schemas.ml_models import ModelsReport

REPORTS = Path(__file__).resolve().parents[2] / "ml" / "reports"


def _load(name: str) -> dict:
    path = REPORTS / name
    if not path.is_file():
        pytest.skip(f"{path} not in this checkout")
    return json.loads(path.read_text(encoding="utf-8"))


def test_metrics_json_fits_the_models_report() -> None:
    report = ModelsReport.model_validate(
        {**_load("metrics.json"), "active_model": None}
    )

    assert report.dummy.test.accuracy > 0.9
    assert report.threshold.curve


def test_eda_json_fits_the_dataset_analysis() -> None:
    DatasetAnalysis.model_validate(_load("eda.json"))
