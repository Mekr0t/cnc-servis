"""Reference data: the action catalog and technicians."""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ActionCatalog, Technician


def list_actions(db: Session) -> Sequence[ActionCatalog]:
    return db.scalars(select(ActionCatalog).order_by(ActionCatalog.code)).all()


def list_technicians(db: Session) -> Sequence[Technician]:
    return db.scalars(select(Technician).order_by(Technician.name)).all()
