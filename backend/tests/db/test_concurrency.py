"""Two requests at once (double click, two dispatchers): row locks (SPEC §3).

These tests need two real transactions, so unlike the others they commit; the
fixture empties the tables before and after.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session
from support import CALM_MODES, OVERHEAT, FakeBinary, FakeModes, count, fake_bundle

from app.models import Base, Machine, Recommendation, WorkOrder
from app.schemas.readings import ReadingIn
from app.schemas.recommendations import AcceptRecommendation
from app.schemas.work_orders import CompleteWorkOrder
from app.seed import seed
from app.services import work_order_service
from app.services.errors import ConflictError
from app.services.model_service import ModelRuntime
from app.services.prediction_service import ingest_reading


def _truncate(engine: Engine) -> None:
    tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {tables} CASCADE"))


@pytest.fixture
def recommendation_id(engine: Engine) -> Iterator[int]:
    """A committed, proposed recommendation of CNC-02."""
    _truncate(engine)
    try:
        runtime = ModelRuntime(
            fake_bundle(FakeBinary(), FakeModes(dict(CALM_MODES))), Path("/fake")
        )
        with Session(engine) as db:
            seed(db)
            db.commit()
            machine = db.scalars(select(Machine).where(Machine.code == "CNC-02")).one()
            ingest_reading(db, runtime, machine.id, ReadingIn(**OVERHEAT))
            yield db.scalars(select(Recommendation.id)).one()
    finally:
        _truncate(engine)


def _second_request(
    engine: Engine, first: Callable[[Session], object], second: Callable[..., object]
) -> None:
    """``second`` starts while the transaction of ``first`` is still open."""
    with Session(engine) as a, ThreadPoolExecutor(1) as pool:

        def run() -> None:
            with Session(engine) as b:
                second(b)

        commit = a.commit
        a.commit = a.flush  # type: ignore[method-assign]
        first(a)
        other = pool.submit(run)
        time.sleep(0.5)  # `second` has read the row or waits for it
        assert not other.done()
        commit()
        with pytest.raises(ConflictError):
            other.result(timeout=10)


def test_accepting_twice_at_once_is_a_conflict(
    engine: Engine, recommendation_id: int
) -> None:
    def accept(db: Session) -> None:
        work_order_service.accept(db, recommendation_id, AcceptRecommendation())

    _second_request(engine, accept, accept)

    with Session(engine) as db:
        assert count(db, WorkOrder) == 1


def test_completing_twice_at_once_changes_the_tool_once(
    engine: Engine, recommendation_id: int
) -> None:
    with Session(engine) as db:
        machine_id = db.scalars(select(Recommendation.machine_id)).one()
        wo = WorkOrder(
            machine_id=machine_id,
            action_code="TOOL_REPLACE",
            kind="preventive",
            priority="P3",
            status="new",
        )
        db.add(wo)
        db.commit()
        wo_id = wo.id

    def complete(db: Session) -> None:
        work_order_service.complete(db, wo_id, CompleteWorkOrder())

    _second_request(engine, complete, complete)

    with Session(engine) as db:
        machine = db.get(Machine, machine_id)
        assert machine is not None
        assert machine.tool_change_seq == 1
