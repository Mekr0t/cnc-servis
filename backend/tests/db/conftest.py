"""DB fixtures: the test database (tests/conftest.py), created and migrated to
head on first use.

Every test runs in a transaction that is rolled back. Locally the tests are
skipped without a database server; in CI (``CI`` is set) that is an error.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core.db import get_db, get_engine
from app.main import app

ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"


def _create_database_if_missing(engine: Engine) -> None:
    url = engine.url
    server = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with server.connect() as conn:
        exists = conn.scalar(
            text("SELECT 1 FROM pg_database WHERE datname = :name"),
            {"name": url.database},
        )
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{url.database}"'))
    server.dispose()


@pytest.fixture(scope="session")
def engine() -> Engine:
    engine = get_engine()
    try:
        _create_database_if_missing(engine)
    except OperationalError as exc:
        if os.environ.get("CI"):
            raise
        pytest.skip(f"no database server at DATABASE_URL: {exc.orig}")
    command.upgrade(Config(str(ALEMBIC_INI)), "head")
    return engine


@pytest.fixture
def db(engine: Engine) -> Iterator[Session]:
    with engine.connect() as conn:
        outer = conn.begin()
        session = Session(bind=conn, join_transaction_mode="create_savepoint")
        try:
            yield session
        finally:
            session.close()
            outer.rollback()


@pytest.fixture
def client(db: Session) -> Iterator[TestClient]:
    """API client whose requests use the test's (rolled-back) session."""
    app.dependency_overrides[get_db] = lambda: db
    try:
        with TestClient(app) as c:
            yield c
    finally:
        app.dependency_overrides.pop(get_db, None)
