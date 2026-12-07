"""Seed data: action catalog, customers, machines, technicians (ARCH-03).

Each group is inserted only when its table is empty, so the seed is idempotent
and never overwrites data changed through the API. To apply changed seed
values, start from an empty DB (``docker compose down -v``).
"""

from __future__ import annotations

import logging

from sqlalchemy import exists, select, text
from sqlalchemy.orm import Session

from app.core.db import get_sessionmaker
from app.models import ActionCatalog, Customer, Machine, Technician
from app.seed import data

logger = logging.getLogger(__name__)

# Serializes concurrent seeds (several API replicas starting at once).
_ADVISORY_LOCK_KEY = 0x5EED


def _is_empty(db: Session, model: type) -> bool:
    return not db.scalar(select(exists().select_from(model)))


def seed(db: Session) -> list[str]:
    """Insert the missing seed groups; return their names. Does not commit."""
    db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": _ADVISORY_LOCK_KEY})
    seeded: list[str] = []

    if _is_empty(db, ActionCatalog):
        db.add_all(ActionCatalog(**action) for action in data.ACTIONS)
        seeded.append("action_catalog")

    if _is_empty(db, Customer) and _is_empty(db, Machine):
        customers = [Customer(**c) for c in data.CUSTOMERS]
        db.add_all(customers)
        for m in data.MACHINES:
            values = {k: v for k, v in m.items() if k != "customer"}
            db.add(
                Machine(
                    **values,
                    customer=customers[m["customer"]],
                    hourly_downtime_cost_eur=data.HOURLY_DOWNTIME_COST_EUR[
                        m["criticality"]
                    ],
                )
            )
        seeded += ["customers", "machines"]

    if _is_empty(db, Technician):
        db.add_all(Technician(**t) for t in data.TECHNICIANS)
        seeded.append("technicians")

    db.flush()
    return seeded


def run() -> None:
    """Seed the DB of the app settings (``python -m app.seed``)."""
    with get_sessionmaker()() as db, db.begin():
        seeded = seed(db)
    if seeded:
        logger.info("seed: inserted %s", ", ".join(seeded))
    else:
        logger.info("seed: nothing to do, the DB already has data")
