"""Customers, their machines and the service company's technicians (SPEC §2)."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.types import CreatedAt, Money, pg_enum
from app.schemas.common import Criticality, MachineStatus, QualityVariant, SimScenario


class Customer(Base):
    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    ico: Mapped[str | None] = mapped_column(String(20))
    contact_email: Mapped[str] = mapped_column(String(254))
    contact_phone: Mapped[str | None] = mapped_column(String(40))
    address: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[CreatedAt]

    machines: Mapped[list[Machine]] = relationship(back_populates="customer")


class Machine(Base):
    __tablename__ = "machines"
    __table_args__ = (
        CheckConstraint("hourly_downtime_cost_eur >= 0", name="downtime_cost_nonneg"),
        CheckConstraint("tool_change_seq >= 0", name="tool_change_seq_nonneg"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), index=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    model: Mapped[str] = mapped_column(String(120))
    criticality: Mapped[Criticality] = mapped_column(
        pg_enum(Criticality, "criticality")
    )
    hourly_downtime_cost_eur: Mapped[float] = mapped_column(Money)
    quality_variant: Mapped[QualityVariant] = mapped_column(
        pg_enum(QualityVariant, "quality_variant")
    )
    status: Mapped[MachineStatus] = mapped_column(
        pg_enum(MachineStatus, "machine_status"), server_default=MachineStatus.ok.value
    )
    sim_scenario: Mapped[SimScenario] = mapped_column(
        pg_enum(SimScenario, "sim_scenario"), server_default=SimScenario.normal.value
    )
    # Incremented when a TOOL_REPLACE work order is completed; the simulator then
    # resets the tool wear of the machine (SPEC §6).
    tool_change_seq: Mapped[int] = mapped_column(server_default=text("0"))
    installed_at: Mapped[date | None]
    # Set by POST /machines/{id}/archive; the history stays (SPEC §3).
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[CreatedAt]

    customer: Mapped[Customer] = relationship(back_populates="machines")


class Technician(Base):
    __tablename__ = "technicians"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    specialization: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(254))
    active: Mapped[bool] = mapped_column(server_default=text("true"))
    created_at: Mapped[CreatedAt]
