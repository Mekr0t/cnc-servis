"""SQLAlchemy models. Import every model module here so Alembic sees it."""

from app.models.account import Account, AccountSession
from app.models.base import Base
from app.models.fleet import Customer, Machine, Technician
from app.models.maintenance import ActionCatalog, Recommendation, WorkOrder
from app.models.ml_model import MlModel, ModelTask
from app.models.telemetry import (
    MachineEvent,
    MachineEventType,
    Prediction,
    SensorReading,
)

__all__ = [
    "Account",
    "AccountSession",
    "ActionCatalog",
    "Base",
    "Customer",
    "Machine",
    "MachineEvent",
    "MachineEventType",
    "MlModel",
    "ModelTask",
    "Prediction",
    "Recommendation",
    "SensorReading",
    "Technician",
    "WorkOrder",
]
