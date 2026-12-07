"""Registered ML models (SPEC §2, §4.5)."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from sqlalchemy import CheckConstraint, Index, String, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.types import CreatedAt, Timestamp, pg_enum


class ModelTask(StrEnum):
    binary = "binary"
    modes = "modes"


class MlModel(Base):
    """One trained model. An export bundle registers two rows with the same
    ``version``: the binary failure model and the multi-label mode model."""

    __tablename__ = "ml_models"
    __table_args__ = (
        UniqueConstraint("version", "task", name="uq_ml_models_version_task"),
        CheckConstraint(
            "threshold IS NULL OR (threshold > 0 AND threshold < 1)",
            name="threshold_range",
        ),
        # At most one active model per task.
        Index(
            "uq_ml_models_task_active",
            "task",
            unique=True,
            postgresql_where=text("is_active"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    version: Mapped[str] = mapped_column(String(64))
    task: Mapped[ModelTask] = mapped_column(pg_enum(ModelTask, "model_task"))
    algorithm: Mapped[str] = mapped_column(String(100))
    features: Mapped[list[str]] = mapped_column(JSONB)
    # Decision threshold of the binary model; null for the mode model.
    threshold: Mapped[float | None]
    metrics: Mapped[dict[str, Any]] = mapped_column(JSONB)
    artifact_path: Mapped[str] = mapped_column(String(300))
    trained_at: Mapped[Timestamp]
    is_active: Mapped[bool] = mapped_column(server_default=text("false"))
    created_at: Mapped[CreatedAt]
