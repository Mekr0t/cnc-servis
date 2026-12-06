"""DB fixtures: the real database from DATABASE_URL, migrated to head.

Every test runs in a transaction that is rolled back, so the tests never change
the data of the dev DB. Locally they are skipped without a database; in CI
(``CI`` is set) a missing database is an error.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session
from support import FakeBinary, FakeModes, Fakes, fake_bundle

from app.api.v1.common import get_model_runtime
from app.core.db import get_db, get_engine
from app.main import app
from app.models import Machine
from app.seed import seed
from app.services.model_service import ModelRuntime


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


@pytest.fixture
def fakes(client: TestClient) -> Iterator[Fakes]:
    f = Fakes(FakeBinary(), FakeModes())
    runtime = ModelRuntime(fake_bundle(f.binary, f.modes), Path("/fake"))
    app.dependency_overrides[get_model_runtime] = lambda: runtime
    yield f
    app.dependency_overrides.pop(get_model_runtime, None)


@pytest.fixture
def machine(db: Session) -> Machine:
    """CNC-02 of a freshly seeded fleet: criticality B, variant M."""
    db.execute(
        text("TRUNCATE action_catalog, customers, machines, technicians CASCADE")
    )
    seed(db)
    m = db.scalars(select(Machine).where(Machine.code == "CNC-02")).one()
    assert (m.criticality, m.quality_variant) == ("B", "M")
    return m
