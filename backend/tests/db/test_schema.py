"""DB schema v1 (ARCH-03, SPEC §2): migration, constraints, enum values."""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import (
    ActionCatalog,
    Base,
    Customer,
    Machine,
    MlModel,
    ModelTask,
    Prediction,
    Recommendation,
    SensorReading,
)
from app.schemas.readings import ReadingSource
from app.schemas.recommendations import RecommendationStatus

BACKEND = Path(__file__).resolve().parents[2]
NOW = datetime(2026, 12, 6, 10, 0, tzinfo=UTC)


def _flush_fails(db: Session, *objects: object) -> bool:
    """Add the objects in a savepoint; True if the flush violates a constraint."""
    try:
        with db.begin_nested():
            db.add_all(objects)
            db.flush()
    except IntegrityError:
        return True
    return False


def _model(task: ModelTask, version: str = "v-test", active: bool = False) -> MlModel:
    return MlModel(
        version=version,
        task=task,
        algorithm="random_forest",
        features=["air_temp_k"],
        threshold=0.19 if task is ModelTask.binary else None,
        metrics={},
        artifact_path="/models/current",
        trained_at=NOW,
        is_active=active,
    )


# --- migration ---


def test_db_is_at_head(engine: Engine) -> None:
    script = ScriptDirectory.from_config(Config(str(BACKEND / "alembic.ini")))
    with engine.connect() as conn:
        current = MigrationContext.configure(conn).get_current_revision()
    assert current == script.get_current_head(), "run: alembic upgrade head"


def test_migrations_match_models(engine: Engine) -> None:
    with engine.connect() as conn:
        ctx = MigrationContext.configure(conn, opts={"compare_type": True})
        diff = compare_metadata(ctx, Base.metadata)
    assert diff == [], (
        "models and migrations differ: "
        "alembic revision --autogenerate -m '...' and review the file"
    )


# --- ml_models ---


def test_at_most_one_active_model_per_task(db: Session) -> None:
    db.execute(text("UPDATE ml_models SET is_active = false"))
    db.add_all(
        [_model(ModelTask.binary, active=True), _model(ModelTask.modes, active=True)]
    )
    db.flush()

    assert _flush_fails(db, _model(ModelTask.binary, "v-other", active=True))
    assert not _flush_fails(db, _model(ModelTask.binary, "v-old", active=False))


def test_model_version_is_unique_per_task(db: Session) -> None:
    db.add_all([_model(ModelTask.binary), _model(ModelTask.modes)])
    db.flush()

    assert _flush_fails(db, _model(ModelTask.binary))


# --- recommendations ---


@pytest.fixture
def prediction(db: Session) -> Prediction:
    customer = Customer(name="Test s.r.o.", contact_email="test@example.com")
    machine = Machine(
        customer=customer,
        code="TEST-01",
        name="Test machine",
        model="VMC 850",
        criticality="B",
        hourly_downtime_cost_eur=150,
        quality_variant="M",
        installed_at=date(2024, 1, 1),
    )
    reading = SensorReading(
        machine=machine,
        ts=NOW,
        quality_variant="M",
        air_temp_k=302.1,
        process_temp_k=310.4,
        rotational_speed_rpm=1310,
        torque_nm=52.3,
        tool_wear_min=140,
        source=ReadingSource.simulator,
    )
    pred = Prediction(
        reading=reading,
        machine=machine,
        model=_model(ModelTask.binary, "v-reco"),
        ts=NOW,
        failure_probability=0.72,
        is_failure_predicted=True,
        mode_probabilities={"TWF": 0.02, "HDF": 0.68, "PWF": 0.03, "OSF": 0.05},
        derived={"delta_t_k": 8.3},
    )
    db.add(pred)
    if db.get(ActionCatalog, "SPEED_ADJUST") is None:
        db.add(
            ActionCatalog(
                code="SPEED_ADJUST",
                name="Adjust spindle speed",
                action_type="parameter",
                description="test",
                parts_cost_eur=0,
                labor_hours=0.1,
                downtime_hours=0,
                productivity_loss_hours=0.2,
                effectiveness={"HDF": 0.6},
                applicability={},
            )
        )
    db.flush()
    return pred


def _reco(pred: Prediction, status: RecommendationStatus) -> Recommendation:
    return Recommendation(
        prediction_id=pred.id,
        machine_id=pred.machine_id,
        action_code="SPEED_ADJUST",
        priority="P2",
        risk_eur=972.5,
        action_cost_eur=34.5,
        net_benefit_eur=495.6,
        deadline_at=NOW,
        rationale="test",
        factors={},
        is_primary=True,
        status=status,
    )


S = RecommendationStatus


@pytest.mark.parametrize(
    ("existing", "new", "fails"),
    [
        (S.proposed, S.proposed, True),
        (S.accepted, S.proposed, True),
        (S.proposed, S.accepted, True),
        (S.rejected, S.proposed, False),
        (S.expired, S.proposed, False),
        (S.done, S.proposed, False),
    ],
)
def test_at_most_one_open_recommendation_per_machine_and_action(
    db: Session, prediction: Prediction, existing: S, new: S, fails: bool
) -> None:
    db.add(_reco(prediction, existing))
    db.flush()

    assert _flush_fails(db, _reco(prediction, new)) is fails


# --- enums ---


def test_enums_store_the_api_values(db: Session, prediction: Prediction) -> None:
    prediction.reading.source = ReadingSource.import_
    db.flush()

    stored = db.execute(
        text("SELECT source::text FROM sensor_readings WHERE id = :id"),
        {"id": prediction.reading_id},
    ).scalar_one()
    assert stored == "import"


def test_numeric_columns_load_as_float(db: Session, prediction: Prediction) -> None:
    db.expire_all()
    machine = db.get(Machine, prediction.machine_id)
    assert machine is not None
    assert isinstance(machine.hourly_downtime_cost_eur, float)
