"""DB fixtures: the real database from DATABASE_URL, migrated to head.

Every test runs in a transaction that is rolled back, so the tests never change
the data of the dev DB. Locally they are skipped without a database; in CI
(``CI`` is set) a missing database is an error.
"""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core.db import get_db, get_engine
from app.main import app


@pytest.fixture(scope="session")
def engine() -> Engine:
    engine = get_engine()
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except OperationalError as exc:
        if os.environ.get("CI"):
            raise
        pytest.skip(f"no database at DATABASE_URL: {exc.orig}")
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
