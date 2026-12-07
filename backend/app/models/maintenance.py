"""Action catalog, recommendations and work orders (SPEC §2, §5)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.fleet import Machine, Technician
from app.models.telemetry import Prediction
from app.models.types import CreatedAt, Hours, Money, Timestamp, pg_enum
from app.schemas.catalog import ActionType
from app.schemas.common import Priority
from app.schemas.recommendations import RecommendationStatus
from app.schemas.work_orders import WorkOrderKind, WorkOrderStatus

PRIORITY = pg_enum(Priority, "priority")


class ActionCatalog(Base):
    """A maintenance action the engine can recommend (SPEC §5.2, seeded)."""

    __tablename__ = "action_catalog"
    __table_args__ = (
        CheckConstraint(
            "parts_cost_eur >= 0 AND labor_hours >= 0 AND downtime_hours >= 0 "
            "AND productivity_loss_hours >= 0",
            name="costs_nonneg",
        ),
    )

    code: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    action_type: Mapped[ActionType] = mapped_column(pg_enum(ActionType, "action_type"))
    description: Mapped[str] = mapped_column(Text)
    parts_cost_eur: Mapped[float] = mapped_column(Money)
    labor_hours: Mapped[float] = mapped_column(Hours)
    downtime_hours: Mapped[float] = mapped_column(Hours)
    productivity_loss_hours: Mapped[float] = mapped_column(Hours)
    # {"HDF": 0.9}: share of the mode's risk the action removes.
    effectiveness: Mapped[dict[str, float]] = mapped_column(JSONB)
    # Conditions under which the action qualifies, keys in app.seed.data.
    applicability: Mapped[dict[str, Any]] = mapped_column(JSONB)
    active: Mapped[bool] = mapped_column(server_default=text("true"))
    created_at: Mapped[CreatedAt]


OPEN_RECOMMENDATION = "status IN ('proposed', 'accepted')"


class Recommendation(Base):
    __tablename__ = "recommendations"
    __table_args__ = (
        # At most one open recommendation per (machine, action) (SPEC §5.4).
        Index(
            "uq_recommendations_machine_id_action_code_open",
            "machine_id",
            "action_code",
            unique=True,
            postgresql_where=text(OPEN_RECOMMENDATION),
        ),
        Index("ix_recommendations_status_priority", "status", "priority"),
        CheckConstraint("miss_count >= 0", name="miss_count_nonneg"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    prediction_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("predictions.id"), index=True
    )
    machine_id: Mapped[int] = mapped_column(ForeignKey("machines.id"), index=True)
    action_code: Mapped[str] = mapped_column(ForeignKey("action_catalog.code"))
    priority: Mapped[Priority] = mapped_column(PRIORITY)
    risk_eur: Mapped[float] = mapped_column(Money)
    action_cost_eur: Mapped[float] = mapped_column(Money)
    net_benefit_eur: Mapped[float] = mapped_column(Money)
    deadline_at: Mapped[Timestamp]
    rationale: Mapped[str] = mapped_column(Text)
    factors: Mapped[dict[str, Any]] = mapped_column(JSONB)
    is_primary: Mapped[bool]
    status: Mapped[RecommendationStatus] = mapped_column(
        pg_enum(RecommendationStatus, "recommendation_status"),
        server_default=RecommendationStatus.proposed.value,
    )
    miss_count: Mapped[int] = mapped_column(server_default=text("0"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    prediction: Mapped[Prediction] = relationship()
    machine: Mapped[Machine] = relationship()
    action: Mapped[ActionCatalog] = relationship()


class WorkOrder(Base):
    __tablename__ = "work_orders"
    __table_args__ = (
        CheckConstraint(
            "actual_cost_eur IS NULL OR actual_cost_eur >= 0",
            name="actual_cost_nonneg",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    machine_id: Mapped[int] = mapped_column(ForeignKey("machines.id"), index=True)
    # Accepting a recommendation creates exactly one work order; manual work
    # orders have none.
    recommendation_id: Mapped[int | None] = mapped_column(
        ForeignKey("recommendations.id"), unique=True
    )
    technician_id: Mapped[int | None] = mapped_column(
        ForeignKey("technicians.id"), index=True
    )
    action_code: Mapped[str] = mapped_column(ForeignKey("action_catalog.code"))
    kind: Mapped[WorkOrderKind] = mapped_column(
        pg_enum(WorkOrderKind, "work_order_kind")
    )
    priority: Mapped[Priority] = mapped_column(PRIORITY)
    status: Mapped[WorkOrderStatus] = mapped_column(
        pg_enum(WorkOrderStatus, "work_order_status"),
        server_default=WorkOrderStatus.new.value,
        index=True,
    )
    planned_for: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    actual_cost_eur: Mapped[float | None] = mapped_column(Money)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[CreatedAt]

    machine: Mapped[Machine] = relationship()
    recommendation: Mapped[Recommendation | None] = relationship()
    technician: Mapped[Technician | None] = relationship()
    action: Mapped[ActionCatalog] = relationship()
