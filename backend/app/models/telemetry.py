"""Sensor readings, their predictions and simulated failures (SPEC §2)."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Index
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.fleet import Machine
from app.models.ml_model import MlModel
from app.models.types import CreatedAt, Timestamp, pg_enum
from app.schemas.common import FailureMode, QualityVariant
from app.schemas.readings import ReadingSource


class SensorReading(Base):
    __tablename__ = "sensor_readings"
    __table_args__ = (Index("ix_sensor_readings_machine_id_ts", "machine_id", "ts"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    machine_id: Mapped[int] = mapped_column(ForeignKey("machines.id"))
    ts: Mapped[Timestamp]
    # Copied from the machine at ingest time (the variant can change later).
    quality_variant: Mapped[QualityVariant] = mapped_column(
        pg_enum(QualityVariant, "quality_variant")
    )
    air_temp_k: Mapped[float]
    process_temp_k: Mapped[float]
    rotational_speed_rpm: Mapped[int]
    torque_nm: Mapped[float]
    tool_wear_min: Mapped[int]
    source: Mapped[ReadingSource] = mapped_column(
        pg_enum(ReadingSource, "reading_source")
    )
    created_at: Mapped[CreatedAt]

    machine: Mapped[Machine] = relationship()


class Prediction(Base):
    """Output of the active binary + mode models for one reading."""

    __tablename__ = "predictions"
    __table_args__ = (
        Index("ix_predictions_machine_id_ts", "machine_id", "ts"),
        CheckConstraint(
            "failure_probability >= 0 AND failure_probability <= 1",
            name="failure_probability_range",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    # Readings may be pruned (SPEC §2, retention); their predictions go with them.
    # Predictions with recommendations are kept (recommendations.prediction_id).
    reading_id: Mapped[int] = mapped_column(
        ForeignKey("sensor_readings.id", ondelete="CASCADE"), unique=True
    )
    machine_id: Mapped[int] = mapped_column(ForeignKey("machines.id"))
    # The binary model; the mode model is the row with the same version and
    # task "modes" (one export bundle).
    model_id: Mapped[int] = mapped_column(ForeignKey("ml_models.id"), index=True)
    # = ts of the reading, so that the time series is read without a join.
    ts: Mapped[Timestamp]
    failure_probability: Mapped[float]
    is_failure_predicted: Mapped[bool]
    mode_probabilities: Mapped[dict[str, float]] = mapped_column(JSONB)
    derived: Mapped[dict[str, float]] = mapped_column(JSONB)
    top_factors: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    created_at: Mapped[CreatedAt]

    reading: Mapped[SensorReading] = relationship()
    machine: Mapped[Machine] = relationship()
    model: Mapped[MlModel] = relationship()


class MachineEventType(StrEnum):
    failure = "failure"


class MachineEvent(Base):
    """A simulated failure (SPEC §6, could, SIM_FAILURES=true)."""

    __tablename__ = "machine_events"
    __table_args__ = (Index("ix_machine_events_machine_id_ts", "machine_id", "ts"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    machine_id: Mapped[int] = mapped_column(ForeignKey("machines.id"))
    type: Mapped[MachineEventType] = mapped_column(
        pg_enum(MachineEventType, "machine_event_type")
    )
    mode: Mapped[FailureMode] = mapped_column(pg_enum(FailureMode, "failure_mode"))
    ts: Mapped[Timestamp]
    created_at: Mapped[CreatedAt]
