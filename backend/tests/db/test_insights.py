"""GET /models and GET /analytics/dataset (ARCH-06): the training reports."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.main import app

REPORTS = get_settings().reports_dir


@pytest.fixture
def no_reports(tmp_path: Path) -> Iterator[None]:
    app.dependency_overrides[get_settings] = lambda: Settings(reports_dir=tmp_path)
    yield
    app.dependency_overrides.pop(get_settings, None)


needs_reports = pytest.mark.skipif(
    not (REPORTS / "metrics.json").is_file(),
    reason=f"no training reports in REPORTS_DIR={REPORTS}",
)


@needs_reports
def test_models_report_matches_the_contract(client: TestClient) -> None:
    r = client.get("/api/v1/models")

    assert r.status_code == 200, r.text
    body = r.json()
    assert body["winner"]["name"]
    assert {c["name"] for c in body["candidates"]} >= {body["winner"]["name"]}
    assert 0 < body["threshold"]["value"] < 1
    assert body["threshold"]["pr_curve"]["precision"]
    assert body["dummy"]["test"]["accuracy"] > 0.9
    assert set(body["input_ranges"]["columns"]) == {
        "air_temp_k",
        "process_temp_k",
        "rotational_speed_rpm",
        "torque_nm",
        "tool_wear_min",
    }


@needs_reports
def test_dataset_analysis_matches_the_contract(client: TestClient) -> None:
    r = client.get("/api/v1/analytics/dataset")

    assert r.status_code == 200, r.text
    assert r.json()["summary"]["rows"] == 10000


def test_missing_reports_are_503(client: TestClient, no_reports: None) -> None:
    for path in ("/api/v1/models", "/api/v1/analytics/dataset"):
        r = client.get(path)
        assert r.status_code == 503
        assert "not found" in r.json()["detail"]
