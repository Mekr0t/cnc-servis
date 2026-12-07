"""Fleet KPIs and the dataset analysis (served from ml/reports/eda.json)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class StatusCounts(BaseModel):
    ok: int
    attention: int
    warning: int
    critical: int
    maintenance: int
    offline: int


class PriorityCounts(BaseModel):
    P1: int
    P2: int
    P3: int
    P4: int


class FleetKpis(BaseModel):
    """GET /analytics/fleet."""

    machine_counts_by_status: StatusCounts
    open_recommendations_by_priority: PriorityCounts
    expected_loss_eur: float = Field(
        description="for each machine the risk_eur of its most recent open primary "
        "recommendation, summed over machines"
    )
    avoided_loss_eur: float = Field(
        description="sum of the positive net_benefit_eur of completed "
        "recommendations (a negative one avoided nothing)"
    )


# --- GET /analytics/dataset: the shape of ml/reports/eda.json (AI-02) ---


class DatasetSummary(BaseModel):
    rows: int
    failure_count: int
    failure_rate: float
    dummy_accuracy: float
    failure_without_mode: int
    multi_mode_rows: int
    mode_counts: dict[str, int]
    variant_counts: dict[str, int]
    failure_rate_by_variant: dict[str, float]


class ClassCount(BaseModel):
    failure: Literal[0, 1]
    label: str
    count: int
    percent: float


class ModeCount(BaseModel):
    mode: str
    label: str
    count: int


class ClassDistribution(BaseModel):
    classes: list[ClassCount]
    modes: list[ModeCount]


class DatasetPoint(BaseModel):
    rpm: float
    torque: float
    failure: Literal[0, 1]
    mode: str


class IsolinePoint(BaseModel):
    rpm: float
    torque: float


class PowerIsoline(BaseModel):
    label: str
    power_w: float
    points: list[IsolinePoint]


class SpeedTorque(BaseModel):
    x: str
    y: str
    total_rows: int
    failures_included: int
    non_failures_sampled: int
    points: list[DatasetPoint]
    isolines: list[PowerIsoline]


class DatasetAnalysis(BaseModel):
    """GET /analytics/dataset."""

    summary: DatasetSummary
    class_distribution: ClassDistribution
    mode_colors: dict[str, str]
    speed_torque: SpeedTorque
