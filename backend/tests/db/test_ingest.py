"""Reading ingest, what-if and the time series (ARCH-06, SPEC §3, §5.4).

The models are fakes with fixed probabilities (support.py); the real model is
tested in test_real_model.py.
"""

from __future__ import annotations

import statistics
import time
from collections.abc import Iterator
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import StratifiedKFold
from sqlalchemy import select
from sqlalchemy.orm import Session
from support import (
    CALM_MODES,
    OVERHEAT,
    OVERHEAT_MODES,
    FakeBinary,
    FakeModes,
    Fakes,
    count,
    fake_bundle,
    ingest,
    reco_of,
    recos,
)

from app.api.v1.common import get_model_runtime
from app.main import app
from app.ml.explain import Explainer, build_explainer
from app.ml.features import FEATURES, build_features
from app.models import Machine, MlModel, Prediction, Recommendation, SensorReading
from app.services.model_service import ModelRuntime
from app.services.prescriptive.config import DEFAULT_CONFIG
from app.services.prescriptive.engine import EngineRecommendation
from app.services.recommendation_service import persist

# --- ingest ---

CONFIRM = DEFAULT_CONFIG.confirm_predictions
SPIKE_MODES = {**CALM_MODES, "PWF": 0.99}
WEAR_NEAR_LIMIT = 185  # 15 min of tool life left: P3 by the tool-life rule


def _calm(client: TestClient, fakes: Fakes, machine: Machine, n: int, **v: Any) -> None:
    fakes.set(0.01, CALM_MODES)
    for _ in range(n):
        ingest(client, machine.id, **{"tool_wear_min": 20, **v})


def test_overheating_reading_creates_prediction_and_recommendation(
    db: Session, client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    body = ingest(client, machine.id)

    pred = body["prediction"]
    assert pred["failure_probability"] == pytest.approx(0.72)
    assert pred["is_failure_predicted"] is True
    assert pred["threshold"] == 0.19
    assert pred["model_version"] == "test-fake"
    assert pred["mode_probabilities"] == pytest.approx(OVERHEAT_MODES)
    assert pred["derived"]["delta_t_k"] == pytest.approx(8.2)
    assert pred["derived"]["tool_life_remaining_min"] == 60

    # SPEC §5.5: SPEED_ADJUST (primary), then COOLING_SERVICE.
    assert [r["action_code"] for r in body["recommendations"]] == [
        "SPEED_ADJUST",
        "COOLING_SERVICE",
    ]
    reco = body["recommendations"][0]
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
    assert count(db, Prediction) == 1
    assert len(recos(db, machine)) == 2
    db.refresh(machine)
    assert machine.status == "warning"  # P2


def test_ingest_registers_the_bundle_as_the_active_model(
    db: Session, client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    ingest(client, machine.id)

    active = db.scalars(select(MlModel).where(MlModel.is_active)).all()
    assert {(m.version, m.task) for m in active} == {
        ("test-fake", "binary"),
        ("test-fake", "modes"),
    }


def test_a_repeated_need_updates_the_open_recommendation(
    db: Session, client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    ingest(client, machine.id)
    second = ingest(client, machine.id)

    row = reco_of(db, machine)
    assert row.prediction_id == second["prediction"]["id"]
    assert row.miss_count == 0


def test_a_higher_priority_escalates_a_lower_one_does_not(
    db: Session, client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    # Confirmed over 3 predictions: each level has to hold for 3 readings.
    fakes.set(0.6)
    ingest(client, machine.id)
    p2 = reco_of(db, machine)
    p2_deadline = p2.deadline_at

    fakes.set(0.85)
    for _ in range(CONFIRM):
        ingest(client, machine.id)
    p1 = reco_of(db, machine)
    assert p1.priority == "P1"
    assert p1.deadline_at < p2_deadline

    fakes.set(0.6)
    ingest(client, machine.id)
    still = reco_of(db, machine)
    assert (still.priority, still.deadline_at) == ("P1", p1.deadline_at)


def test_a_proposed_recommendation_expires_after_the_configured_misses(
    db: Session, client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    limit = DEFAULT_CONFIG.expire_after_misses
    ingest(client, machine.id)
    fakes.set(0.01, CALM_MODES)

    for misses in range(1, limit):
        ingest(client, machine.id, tool_wear_min=20)
        row = reco_of(db, machine)
        assert (row.status, row.miss_count) == ("proposed", misses)

    body = ingest(client, machine.id, tool_wear_min=20)
    assert body["recommendations"] == []
    assert {r.status for r in recos(db, machine)} == {"expired"}
    db.refresh(machine)
    assert machine.status == "ok"


# --- confirmation of the failure signal (ingest only) ---


def test_an_isolated_spike_creates_no_recommendation(
    db: Session, client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    _calm(client, fakes, machine, CONFIRM)

    fakes.set(0.99, SPIKE_MODES)
    body = ingest(client, machine.id, tool_wear_min=20)
    assert body["prediction"]["is_failure_predicted"] is True
    assert body["recommendations"] == []

    _calm(client, fakes, machine, 2)
    assert recos(db, machine) == []
    db.refresh(machine)
    assert machine.status == "ok"


def test_a_sustained_signal_recommends_on_the_last_confirming_reading(
    db: Session, client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    _calm(client, fakes, machine, CONFIRM - 1)

    fakes.set(0.72)
    for _ in range(CONFIRM - 1):
        assert ingest(client, machine.id)["recommendations"] == []
    body = ingest(client, machine.id)

    assert [r["action_code"] for r in body["recommendations"]] == [
        "SPEED_ADJUST",
        "COOLING_SERVICE",
    ]
    assert body["recommendations"][0]["priority"] == "P2"


def test_a_machine_without_history_acts_on_its_first_reading(
    db: Session, client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    body = ingest(client, machine.id)

    assert body["recommendations"][0]["action_code"] == "SPEED_ADJUST"
    assert body["recommendations"][0]["priority"] == "P2"


def test_the_stored_prediction_keeps_the_raw_probability(
    db: Session, client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    _calm(client, fakes, machine, CONFIRM)
    fakes.set(0.99, SPIKE_MODES)

    body = ingest(client, machine.id, tool_wear_min=20)

    pred = db.get(Prediction, body["prediction"]["id"])
    assert pred is not None
    assert pred.failure_probability == pytest.approx(0.99)
    assert pred.mode_probabilities == pytest.approx(SPIKE_MODES)
    assert pred.is_failure_predicted is True
    assert body["prediction"]["failure_probability"] == pytest.approx(0.99)


def test_the_tool_life_rule_does_not_wait_for_confirmation(
    db: Session, client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    _calm(client, fakes, machine, CONFIRM)

    body = ingest(client, machine.id, tool_wear_min=WEAR_NEAR_LIMIT)

    [reco] = body["recommendations"]
    assert (reco["action_code"], reco["priority"]) == ("TOOL_REPLACE", "P3")


def test_a_spike_does_not_escalate_a_tool_life_proposal(
    db: Session, client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    _calm(client, fakes, machine, CONFIRM, tool_wear_min=WEAR_NEAR_LIMIT)
    p3 = reco_of(db, machine, "TOOL_REPLACE")
    assert p3.priority == "P3"
    deadline = p3.deadline_at

    fakes.set(0.99, SPIKE_MODES)
    body = ingest(client, machine.id, tool_wear_min=WEAR_NEAR_LIMIT)

    assert [r["priority"] for r in body["recommendations"]] == ["P3"]
    row = reco_of(db, machine, "TOOL_REPLACE")
    assert (row.priority, row.deadline_at) == ("P3", deadline)
    assert {r.priority for r in recos(db, machine)} == {"P3"}


# --- persist: primary invariant and evidence (direct service calls) ---

DEADLINE = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)


def _rec(code: str, priority: str, text: str) -> EngineRecommendation:
    return EngineRecommendation(
        action_code=code,
        action_name=code,
        is_primary=False,  # the service decides; the engine flag is not trusted
        priority=priority,
        risk_eur=100.0,
        action_cost_eur=10.0,
        net_benefit_eur=90.0,
        deadline_at=DEADLINE + timedelta(hours=int(priority[1:])),
        rationale=text,
        factors={"text": text},
    )


def _primaries(db: Session, machine: Machine) -> list[str]:
    return sorted(
        r.action_code
        for r in recos(db, machine)
        if r.status == "proposed" and r.is_primary
    )


def _seed_rows(db: Session, client: TestClient, machine: Machine) -> Prediction:
    """S2 creates SPEED_ADJUST (primary) and COOLING_SERVICE, both P2."""
    ingest(client, machine.id)
    return db.scalars(select(Prediction)).one()


def test_an_older_primary_loses_the_flag_when_not_recommended(
    db: Session, client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    pred = _seed_rows(db, client, machine)
    assert _primaries(db, machine) == ["SPEED_ADJUST"]

    persist(db, machine, pred, [_rec("COOLING_SERVICE", "P2", "cool")])

    assert _primaries(db, machine) == ["COOLING_SERVICE"]
    old = reco_of(db, machine, "SPEED_ADJUST")
    assert (old.status, old.miss_count, old.is_primary) == ("proposed", 1, False)


def test_the_next_proposed_action_is_primary_when_the_top_one_is_accepted(
    db: Session, client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    pred = _seed_rows(db, client, machine)
    top = reco_of(db, machine, "SPEED_ADJUST")
    top.status = "accepted"
    db.flush()

    persist(
        db,
        machine,
        pred,
        [_rec("SPEED_ADJUST", "P2", "a"), _rec("COOLING_SERVICE", "P2", "b")],
    )

    assert _primaries(db, machine) == ["COOLING_SERVICE"]
    top = reco_of(db, machine, "SPEED_ADJUST")
    assert (top.status, top.is_primary, top.miss_count) == ("accepted", True, 0)


def test_a_lower_priority_keeps_the_evidence_a_higher_one_replaces_it(
    db: Session, client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    pred = _seed_rows(db, client, machine)
    p2 = reco_of(db, machine, "COOLING_SERVICE")
    p2_deadline, p2_rationale, p2_factors = p2.deadline_at, p2.rationale, p2.factors
    p2.miss_count = 5
    db.flush()

    persist(db, machine, pred, [_rec("COOLING_SERVICE", "P3", "weak")])
    kept = reco_of(db, machine, "COOLING_SERVICE")
    assert (kept.priority, kept.deadline_at) == ("P2", p2_deadline)
    assert (kept.rationale, kept.factors) == (p2_rationale, p2_factors)
    assert kept.miss_count == 0
    assert _primaries(db, machine) == ["COOLING_SERVICE"]

    persist(db, machine, pred, [_rec("COOLING_SERVICE", "P1", "strong")])
    up = reco_of(db, machine, "COOLING_SERVICE")
    assert (up.priority, up.rationale, up.factors) == (
        "P1",
        "strong",
        {"text": "strong"},
    )
    assert up.deadline_at == DEADLINE + timedelta(hours=1)


def test_an_empty_round_keeps_the_primary_flags(
    db: Session, client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    pred = _seed_rows(db, client, machine)
    before = _primaries(db, machine)

    persist(db, machine, pred, [])

    assert _primaries(db, machine) == before == ["SPEED_ADJUST"]
    assert {r.miss_count for r in recos(db, machine)} == {1}


def test_an_accepted_recommendation_is_never_changed(
    db: Session, client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    ingest(client, machine.id)
    row = reco_of(db, machine)
    row.status = "accepted"
    db.flush()

    fakes.set(0.01, CALM_MODES)
    for _ in range(4):
        ingest(client, machine.id, tool_wear_min=20)

    row = reco_of(db, machine)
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
    assert count(db, SensorReading) == 0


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
    assert count(db, SensorReading) == 0
    assert count(db, Recommendation) == 0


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
    ids = [ingest(client, machine.id, tool_wear_min=w)["reading_id"] for w in (1, 2, 3)]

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
        fake_bundle(FakeBinary(), FakeModes()),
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
    hot = ingest(client, machine.id)["prediction"]
    calm = ingest(client, machine.id, **CALM)["prediction"]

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
        ingest(client, machine.id)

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


# --- remaining tool life (AI-11) ---


@dataclass
class FakeRul:
    value: float

    def predict(self, x: pd.DataFrame) -> np.ndarray:
        assert list(x.columns) == FEATURES
        return np.full(len(x), self.value)


def _use_rul(fakes: Fakes, value: float) -> None:
    bundle = replace(
        fake_bundle(fakes.binary, fakes.modes),
        rul=FakeRul(value),
        rul_features=list(FEATURES),
    )
    runtime = ModelRuntime(bundle, Path("/fake"))
    app.dependency_overrides[get_model_runtime] = lambda: runtime


def test_predict_returns_the_predicted_tool_life(
    client: TestClient, fakes: Fakes
) -> None:
    _use_rul(fakes, 61.26)
    r = client.post("/api/v1/predict", json={**OVERHEAT, "quality_variant": "M"})
    derived = r.json()["derived"]
    assert derived["tool_life_remaining_pred_min"] == 61.3  # rounded to 0.1
    assert derived["tool_life_remaining_min"] == 60  # the rule is unchanged


def test_predicted_tool_life_is_never_negative(
    client: TestClient, fakes: Fakes
) -> None:
    _use_rul(fakes, -4.0)
    r = client.post("/api/v1/predict", json={**OVERHEAT, "quality_variant": "M"})
    assert r.json()["derived"]["tool_life_remaining_pred_min"] == 0.0


def test_ingest_stores_and_serves_the_predicted_tool_life(
    client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    _use_rul(fakes, 42.0)
    body = ingest(client, machine.id)
    assert body["prediction"]["derived"]["tool_life_remaining_pred_min"] == 42.0
    r = client.get(f"/api/v1/machines/{machine.id}/predictions")
    assert r.json()[-1]["derived"]["tool_life_remaining_pred_min"] == 42.0


def test_without_the_rul_model_the_predicted_tool_life_is_null(
    client: TestClient, fakes: Fakes, machine: Machine
) -> None:
    # the fakes fixture has no RUL model
    r = client.post("/api/v1/predict", json={**OVERHEAT, "quality_variant": "M"})
    assert r.status_code == 200
    assert r.json()["derived"]["tool_life_remaining_pred_min"] is None
    body = ingest(client, machine.id)
    assert body["prediction"]["derived"]["tool_life_remaining_pred_min"] is None
