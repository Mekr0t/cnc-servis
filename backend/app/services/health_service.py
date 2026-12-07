"""Service status for GET /health: DB reachability and the deployed model version."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

METADATA_FILE = "metadata.json"


def db_is_up(db: Session) -> bool:
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as e:
        logger.warning("health: database is not reachable: %s", e)
        return False
    return True


def model_version(model_dir: Path) -> str | None:
    """``version`` from ``metadata.json`` in ``model_dir``; None without a model.

    Only reads the metadata. Loading and registering the model is ARCH-06.
    """
    path = model_dir / METADATA_FILE
    if not path.is_file():
        return None
    try:
        version = json.loads(path.read_text(encoding="utf-8")).get("version")
    except (OSError, ValueError, AttributeError) as e:
        logger.warning("health: cannot read %s: %s", path, e)
        return None
    return version if isinstance(version, str) else None
