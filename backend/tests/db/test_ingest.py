"""Reading ingest, what-if and the time series (ARCH-06, SPEC §3, §5.4).

The models are fakes with fixed probabilities, so the pipeline (store ->
predict -> engine -> persist -> machine status) is tested deterministically.
The real model is tested in test_real_model.py.
"""

from __future__ import annotations

import statistics
import time
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import StratifiedKFold
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.api.v1.common import get_model_runtime
from app.main import app
from app.ml.explain import Explainer, build_explainer
from app.ml.features import FEATURES, build_features
from app.ml.inference import MODE_LABELS
from app.ml.registry import ModelBundle
from app.models import Machine, MlModel, Prediction, Recommendation, SensorReading
from app.seed import seed
from app.services.model_service import ModelRuntime

# S2 of SPEC §5.6: overheating, criticality B.
OVERHEAT = {
    "air_temp_k": 303.4,
    "process_temp_k": 311.6,
    "rotational_speed_rpm": 1310,
    "torque_nm": 52.3,
    "tool_wear_min": 140,
}
OVERHEAT_MODES = {"TWF": 0.02, "HDF": 0.68, "PWF": 0.03, "OSF": 0.05}
CALM_MODES = dict.fromkeys(MODE_LABELS, 0.001)


@dataclass
class FakeBinary:
    p: float = 0.72
    classes_: np.ndarray = field(default_factory=lambda: np.array([0, 1]))

    def predict_proba(self, x: pd.DataFrame) -> np.ndarray:
        assert list(x.columns) == FEATURES
        return np.array([[1 - self.p, self.p]] * len(x))


@dataclass
class FakeModes:
    probs: dict[str, float] = field(default_factory=lambda: dict(OVERHEAT_MODES))

    @property
    def classes_(self) -> list[np.ndarray]:
        return [np.array([0, 1]) for _ in MODE_LABELS]

    def predict_proba(self, x: pd.DataFrame) -> list[np.ndarray]:
        return [
            np.array([[1 - self.probs[m], self.probs[m]]] * len(x)) for m in MODE_LABELS
        ]


def _bundle(binary: FakeBinary, modes: FakeModes) -> ModelBundle:
    section = {"algorithm": "Fake", "features": FEATURES, "metrics": {}}
    return ModelBundle(
        version="test-fake",
        binary=binary,
        modes=modes,
        threshold=0.19,
        binary_features=FEATURES,
        mode_features=FEATURES,
        metadata={
            "version": "test-fake",
            "trained_at": "2026-12-06T10:00:00Z",
            "binary": section,
            "modes": section,
        },
    )


@dataclass
class Fakes:
    binary: FakeBinary
    modes: FakeModes

    def set(self, p: float, modes: dict[str, float] | None = None) -> None:
        self.binary.p = p
        self.modes.probs = dict(modes or OVERHEAT_MODES)


@pytest.fixture
def fakes(client: TestClient) -> Iterator[Fakes]:
    f = Fakes(FakeBinary(), FakeModes())
    runtime = ModelRuntime(_bundle(f.binary, f.modes), Path("/fake"))
    app.dependency_overrides[get_model_runtime] = lambda: runtime
    yield f
    app.dependency_overrides.pop(get_model_runtime, None)


@pytest.fixture
def machine(db: Session) -> Machine:
    """CNC-02 of a freshly seeded fleet: criticality B, variant M."""
    db.execute(
        text("TRUNCATE action_catalog, customers, machines, technicians CASCADE")
    )
    seed(db)
    m = db.scalars(select(Machine).where(Machine.code == "CNC-02")).one()
    assert (m.criticality, m.quality_variant) == ("B", "M")
    return m


def _ingest(client: TestClient, machine_id: int, **values: Any) -> dict[str, Any]:
    r = client.post(
        f"/api/v1/machines/{machine_id}/readings", json={**OVERHEAT, **values}
    )
    assert r.status_code == 201, r.text
    return r.json()


def _count(db: Session, model: type) -> int:
    return db.scalar(select(func.count()).select_from(model)) or 0


def _recos(db: Session, machine: Machine) -> list[Recommendation]:
    db.expire_all()
    return list(
        db.scalars(
            select(Recommendation).where(Recommendation.machine_id == machine.id)
        )
    )


# --- ingest ---


def test_overheating_reading_creates_prediction_and_recommendation(
    db: Session, client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    body = _ingest(client, machine.id)

    pred = body["prediction"]
    assert pred["failure_probability"] == pytest.approx(0.72)
    assert pred["is_failure_predicted"] is True
    assert pred["threshold"] == 0.19
    assert pred["model_version"] == "test-fake"
    assert pred["mode_probabilities"] == pytest.approx(OVERHEAT_MODES)
    assert pred["derived"]["delta_t_k"] == pytest.approx(8.2)
    assert pred["derived"]["tool_life_remaining_min"] == 60

    [reco] = body["recommendations"]
    assert reco["machine_code"] == "CNC-02"
    assert reco["priority"] == "P2"  # p >= 0.5, criticality B
    assert reco["is_primary"] is True
    assert reco["status"] == "proposed"
    assert reco["factors"]["most_likely_mode"] == "HDF"
    assert reco["prediction_id"] == pred["id"]

    reading = db.get(SensorReading, body["reading_id"])
    assert reading is not None
    assert reading.quality_variant == "M"  # from the machine
    assert reading.source == "simulator"
    assert _count(db, Prediction) == 1
    assert len(_recos(db, machine)) == 1
    db.refresh(machine)
    assert machine.status == "warning"  # P2


def test_ingest_registers_the_bundle_as_the_active_model(
    db: Session, client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    _ingest(client, machine.id)

    active = db.scalars(select(MlModel).where(MlModel.is_active)).all()
    assert {(m.version, m.task) for m in active} == {
        ("test-fake", "binary"),
        ("test-fake", "modes"),
    }


def test_a_repeated_need_updates_the_open_recommendation(
    db: Session, client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    _ingest(client, machine.id)
    second = _ingest(client, machine.id)

    [row] = _recos(db, machine)
    assert row.prediction_id == second["prediction"]["id"]
    assert row.miss_count == 0


def test_a_higher_priority_escalates_a_lower_one_does_not(
    db: Session, client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    fakes.set(0.6)
    _ingest(client, machine.id)
    [p2] = _recos(db, machine)
    p2_deadline = p2.deadline_at

    fakes.set(0.85)
    _ingest(client, machine.id)
    [p1] = _recos(db, machine)
    assert p1.priority == "P1"
    assert p1.deadline_at < p2_deadline

    fakes.set(0.6)
    _ingest(client, machine.id)
    [still] = _recos(db, machine)
    assert (still.priority, still.deadline_at) == ("P1", p1.deadline_at)


def test_a_proposed_recommendation_expires_after_three_misses(
    db: Session, client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    _ingest(client, machine.id)
    fakes.set(0.01, CALM_MODES)

    for misses in (1, 2):
        _ingest(client, machine.id, tool_wear_min=20)
        [row] = _recos(db, machine)
        assert (row.status, row.miss_count) == ("proposed", misses)

    body = _ingest(client, machine.id, tool_wear_min=20)
    assert body["recommendations"] == []
    [row] = _recos(db, machine)
    assert row.status == "expired"
    db.refresh(machine)
    assert machine.status == "ok"


def test_an_accepted_recommendation_is_never_changed(
    db: Session, client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    _ingest(client, machine.id)
    [row] = _recos(db, machine)
    row.status = "accepted"
    db.flush()

    fakes.set(0.01, CALM_MODES)
    for _ in range(4):
        _ingest(client, machine.id, tool_wear_min=20)

    [row] = _recos(db, machine)
    assert (row.status, row.miss_count) == ("accepted", 0)


def test_ingest_unknown_machine_is_404(
    client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    r = client.post("/api/v1/machines/999999/readings", json=OVERHEAT)

    assert r.status_code == 404
    assert r.json() == {"detail": "Machine 999999 not found"}


def test_without_a_model_prediction_endpoints_are_503(
    db: Session, client: TestClient, machine: Machine
) -> None:
    runtime = ModelRuntime(None, Path("/nowhere"), "model artifact not found")
    app.dependency_overrides[get_model_runtime] = lambda: runtime
    try:
        ingest = client.post(f"/api/v1/machines/{machine.id}/readings", json=OVERHEAT)
        what_if = client.post(
            "/api/v1/predict", json={**OVERHEAT, "quality_variant": "M"}
        )
    finally:
        app.dependency_overrides.pop(get_model_runtime, None)

    for r in (ingest, what_if):
        assert r.status_code == 503
        assert r.json()["detail"].startswith("No model is loaded")
    assert _count(db, SensorReading) == 0


# --- what-if ---


def test_what_if_stores_nothing(
    db: Session, client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    r = client.post("/api/v1/predict", json={**OVERHEAT, "quality_variant": "M"})

    assert r.status_code == 200, r.text
    body = r.json()
    assert body["model_version"] == "test-fake"
    assert body["priority"] == "P2"  # default context: criticality B
    assert body["recommendations"][0]["factors"]["hourly_downtime_cost_eur"] == 150
    assert _count(db, SensorReading) == 0
    assert _count(db, Recommendation) == 0


def test_what_if_uses_the_machine_context(
    db: Session, client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    cnc01 = db.scalars(select(Machine).where(Machine.code == "CNC-01")).one()
    fakes.set(0.6)

    r = client.post(
        "/api/v1/predict",
        json={**OVERHEAT, "quality_variant": "H", "machine_id": cnc01.id},
    )

    body = r.json()
    assert body["priority"] == "P1"  # p >= 0.5 and criticality A
    assert body["recommendations"][0]["factors"]["criticality"] == "A"


def test_what_if_without_a_need_has_no_priority(
    client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    fakes.set(0.01, CALM_MODES)

    r = client.post(
        "/api/v1/predict", json={**OVERHEAT, "quality_variant": "L", "tool_wear_min": 5}
    )

    assert r.json()["priority"] is None
    assert r.json()["recommendations"] == []


# --- time series ---


def test_series_return_the_latest_items_ascending(
    client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    ids = [
        _ingest(client, machine.id, tool_wear_min=w)["reading_id"] for w in (1, 2, 3)
    ]

    readings = client.get(f"/api/v1/machines/{machine.id}/readings?limit=2").json()
    preds = client.get(f"/api/v1/machines/{machine.id}/predictions?limit=2").json()

    assert [r["id"] for r in readings] == ids[1:]
    assert [r["tool_wear_min"] for r in readings] == [2, 3]
    assert [p["reading_id"] for p in preds] == ids[1:]

    since = readings[0]["ts"]
    after = client.get(
        f"/api/v1/machines/{machine.id}/readings", params={"since": since}
    )
    assert [r["id"] for r in after.json()] == ids[2:]


def test_series_of_an_unknown_machine_are_404(client: TestClient) -> None:
    assert client.get("/api/v1/machines/999999/readings").status_code == 404
    assert client.get("/api/v1/machines/999999/predictions").status_code == 404


# --- top_factors (SPEC §4.6, AI-09) ---


def _forest_data(n: int = 6000) -> tuple[pd.DataFrame, pd.Series]:
    rng = np.random.default_rng(1)
    raw = pd.DataFrame(
        {
            "quality_variant": rng.choice(["L", "M", "H"], n),
            "air_temp_k": rng.normal(300, 2, n),
            "process_temp_k": rng.normal(310, 1.5, n),
            "rotational_speed_rpm": rng.normal(1500, 180, n),
            "torque_nm": rng.normal(40, 10, n),
            "tool_wear_min": rng.integers(0, 250, n),
        }
    )
    x = build_features(raw)
    y = (x["delta_t_k"] < 8.7) | (x["power_w"] > 9000) | (x["strain_min_nm"] > 11000)
    return x[FEATURES], y.astype(int)


def _real_runtime(n_estimators: int, max_depth: int) -> ModelRuntime:
    """A runtime with a real calibrated forest and the explainer built as at load."""
    x, y = _forest_data()
    model = CalibratedClassifierCV(
        RandomForestClassifier(
            n_estimators=n_estimators, max_depth=max_depth, random_state=42, n_jobs=1
        ),
        method="isotonic",
        cv=StratifiedKFold(3, shuffle=True, random_state=42),
    ).fit(x, y)
    bundle = replace(
        _bundle(FakeBinary(), FakeModes()),
        binary=model,
        threshold=0.5,
        explainer=build_explainer(model, FEATURES),
    )
    return ModelRuntime(bundle, Path("/fake"))


@pytest.fixture(scope="module")
def forest_runtime() -> ModelRuntime:
    return _real_runtime(30, 6)


@pytest.fixture
def real_forest(
    client: TestClient, forest_runtime: ModelRuntime
) -> Iterator[ModelRuntime]:
    app.dependency_overrides[get_model_runtime] = lambda: forest_runtime
    yield forest_runtime
    app.dependency_overrides.pop(get_model_runtime, None)


CALM = {
    "air_temp_k": 300.0,
    "process_temp_k": 310.0,
    "rotational_speed_rpm": 1540,
    "torque_nm": 40.0,
    "tool_wear_min": 50,
}


def _check_factors(factors: list[dict[str, Any]], inputs: dict[str, Any]) -> None:
    assert 1 <= len(factors) <= 3
    contributions = [f["contribution"] for f in factors]
    assert all(c > 0 for c in contributions)
    assert contributions == sorted(contributions, reverse=True)
    for f in factors:
        assert f["feature"] in FEATURES
        if f["feature"] in inputs:
            assert f["value"] == pytest.approx(inputs[f["feature"]])


def test_predict_fills_top_factors_above_the_threshold(
    client: TestClient, real_forest: ModelRuntime, machine: Machine
) -> None:
    r = client.post("/api/v1/predict", json={**OVERHEAT, "quality_variant": "M"})

    body = r.json()
    assert body["failure_probability"] >= body["threshold"]
    _check_factors(body["top_factors"], OVERHEAT)
    by_name = {f["feature"]: f["value"] for f in body["top_factors"]}
    if "delta_t_k" in by_name:
        assert by_name["delta_t_k"] == pytest.approx(body["derived"]["delta_t_k"])


def test_predict_has_no_top_factors_below_the_threshold(
    client: TestClient, real_forest: ModelRuntime, machine: Machine
) -> None:
    r = client.post("/api/v1/predict", json={**CALM, "quality_variant": "M"})

    body = r.json()
    assert body["failure_probability"] < body["threshold"]
    assert body["top_factors"] is None


def test_predict_without_positive_factors_returns_null(
    client: TestClient, forest_runtime: ModelRuntime, machine: Machine
) -> None:
    # An explainer without SHAP or importances gives all-zero contributions.
    runtime = ModelRuntime(
        replace(forest_runtime.bundle, explainer=Explainer(FEATURES)), Path("/fake")
    )
    app.dependency_overrides[get_model_runtime] = lambda: runtime
    try:
        r = client.post("/api/v1/predict", json={**OVERHEAT, "quality_variant": "M"})
    finally:
        app.dependency_overrides.pop(get_model_runtime, None)

    body = r.json()
    assert body["failure_probability"] >= body["threshold"]
    assert body["top_factors"] is None


def test_ingest_stores_top_factors_above_the_threshold_only(
    db: Session, client: TestClient, real_forest: ModelRuntime, machine: Machine
) -> None:
    hot = _ingest(client, machine.id)["prediction"]
    calm = _ingest(client, machine.id, **CALM)["prediction"]

    _check_factors(hot["top_factors"], OVERHEAT)
    assert calm["top_factors"] is None
    db.expire_all()
    stored = {p.id: p.top_factors for p in db.scalars(select(Prediction))}
    assert stored[hot["id"]] == hot["top_factors"]
    assert stored[calm["id"]] is None

    listed = client.get(f"/api/v1/machines/{machine.id}/predictions").json()
    assert [p["top_factors"] for p in listed] == [hot["top_factors"], None]


def test_fake_bundle_without_explainer_has_no_top_factors(
    client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    r = client.post("/api/v1/predict", json={**OVERHEAT, "quality_variant": "M"})

    assert r.json()["is_failure_predicted"] is True
    assert r.json()["top_factors"] is None


def test_the_explainer_is_not_rebuilt_per_request(
    client: TestClient,
    real_forest: ModelRuntime,
    machine: Machine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import app.ml.explain as explain

    assert real_forest.bundle is not None
    explainer = real_forest.bundle.explainer
    built: list[int] = []
    monkeypatch.setattr(explain, "build_explainer", lambda *a, **k: built.append(1))
    for _ in range(2):
        client.post("/api/v1/predict", json={**OVERHEAT, "quality_variant": "M"})
        _ingest(client, machine.id)

    assert built == []
    assert real_forest.bundle.explainer is explainer


def test_predict_with_top_factors_takes_less_than_500_ms(
    client: TestClient, machine: Machine
) -> None:
    runtime = _real_runtime(150, 12)  # about the size of the exported forest
    app.dependency_overrides[get_model_runtime] = lambda: runtime
    try:
        body = {**OVERHEAT, "quality_variant": "M"}
        assert client.post("/api/v1/predict", json=body).json()["top_factors"]
        times = []
        for _ in range(7):
            start = time.perf_counter()
            r = client.post("/api/v1/predict", json=body)
            times.append(time.perf_counter() - start)
            assert r.json()["top_factors"]
    finally:
        app.dependency_overrides.pop(get_model_runtime, None)
    median = statistics.median(times)
    print(f"/predict with top_factors: median {median * 1000:.0f} ms")
    assert median < 0.5, times
