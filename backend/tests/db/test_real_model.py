"""The trained model behind the API (ARCH-06). Skipped without artifacts.

The bundle in ``ml/artifacts/current`` is committed (AI-07), so these tests run
in CI too. They skip only in a checkout without it, e.g. after deleting it to
retrain: ``docker compose --profile train run --rm trainer``.
"""

from __future__ import annotations

import statistics
import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Machine
from app.seed import seed
from app.services.model_service import ModelRuntime
from app.services.prediction_service import run_models

OVERHEAT = {
    "air_temp_k": 303.4,
    "process_temp_k": 311.6,
    "rotational_speed_rpm": 1310,
    "torque_nm": 52.3,
    "tool_wear_min": 140,
}
NORMAL = {
    "air_temp_k": 300.0,
    "process_temp_k": 310.0,
    "rotational_speed_rpm": 1540,
    "torque_nm": 40.0,
    "tool_wear_min": 50,
}


@pytest.fixture(scope="module")
def runtime() -> ModelRuntime:
    runtime = ModelRuntime.load(get_settings().model_dir)
    if runtime.bundle is None:
        pytest.skip(f"no trained model: {runtime.error}")
    return runtime


def test_overheating_is_a_predicted_hdf_failure(runtime: ModelRuntime) -> None:
    assert runtime.bundle is not None
    out = run_models(runtime.bundle, OVERHEAT, "M")

    assert out.is_failure_predicted
    assert max(out.mode_probabilities, key=out.mode_probabilities.get) == "HDF"


def test_normal_operation_is_not_a_failure(runtime: ModelRuntime) -> None:
    assert runtime.bundle is not None
    out = run_models(runtime.bundle, NORMAL, "M")

    assert not out.is_failure_predicted


def test_ingest_takes_less_than_200_ms(
    db: Session, client: TestClient, runtime: ModelRuntime
) -> None:
    db.execute(
        text("TRUNCATE action_catalog, customers, machines, technicians CASCADE")
    )
    seed(db)
    machine = db.scalars(select(Machine).where(Machine.code == "CNC-02")).one()
    url = f"/api/v1/machines/{machine.id}/readings"
    client.post(url, json=OVERHEAT)  # warm-up

    times = []
    for values in (OVERHEAT, NORMAL) * 5:
        start = time.perf_counter()
        r = client.post(url, json=values)
        times.append(time.perf_counter() - start)
        assert r.status_code == 201, r.text

    assert statistics.median(times) < 0.2, f"median {statistics.median(times):.3f} s"
