"""Seed data: action catalog, customers, machines, technicians (ARCH-03, DOM-02)."""

from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


def run() -> None:
    """Insert seed data if the DB is empty. Idempotent.

    Nothing to seed yet: the schema and the seed come with ARCH-03.
    """
    logger.info("seed: nothing to seed yet (ARCH-03)")
