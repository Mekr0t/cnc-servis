"""Shared helpers of the API tests: fake models with fixed probabilities (so
the pipeline store -> predict -> engine -> persist is deterministic) and
request helpers. The fixtures using them are in conftest.py."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ml.features import FEATURES
from app.ml.inference import MODE_LABELS
from app.ml.registry import ModelBundle
from app.models import Machine, Recommendation

# S2 of SPEC §5.6: overheating, criticality B.
OVERHEAT = {
    "air_temp_k": 303.4,
    "process_temp_k": 311.6,
    "rotational_speed_rpm": 1310,
    "torque_nm": 52.3,
    "tool_wear_min": 140,
}
OVERHEAT_MODES = {"TWF": 0.02, "HDF": 0.68, "PWF": 0.03, "OSF": 0.05}
CALM_MODES = dict.fromkeys(MODE_LABELS, 0.001)


@dataclass
class FakeBinary:
    p: float = 0.72
    classes_: np.ndarray = field(default_factory=lambda: np.array([0, 1]))

    def predict_proba(self, x: pd.DataFrame) -> np.ndarray:
        assert list(x.columns) == FEATURES
        return np.array([[1 - self.p, self.p]] * len(x))


@dataclass
class FakeModes:
    probs: dict[str, float] = field(default_factory=lambda: dict(OVERHEAT_MODES))

    @property
    def classes_(self) -> list[np.ndarray]:
        return [np.array([0, 1]) for _ in MODE_LABELS]

    def predict_proba(self, x: pd.DataFrame) -> list[np.ndarray]:
        return [
            np.array([[1 - self.probs[m], self.probs[m]]] * len(x)) for m in MODE_LABELS
        ]


def fake_bundle(binary: FakeBinary, modes: FakeModes) -> ModelBundle:
    section = {"algorithm": "Fake", "features": FEATURES, "metrics": {}}
    return ModelBundle(
        version="test-fake",
        binary=binary,
        modes=modes,
        threshold=0.19,
        binary_features=FEATURES,
        mode_features=FEATURES,
        metadata={
            "version": "test-fake",
            "trained_at": "2026-12-06T10:00:00Z",
            "binary": section,
            "modes": section,
        },
    )


@dataclass
class Fakes:
    binary: FakeBinary
    modes: FakeModes

    def set(self, p: float, modes: dict[str, float] | None = None) -> None:
        self.binary.p = p
        self.modes.probs = dict(modes or OVERHEAT_MODES)


def ingest(client: TestClient, machine_id: int, **values: Any) -> dict[str, Any]:
    r = client.post(
        f"/api/v1/machines/{machine_id}/readings", json={**OVERHEAT, **values}
    )
    assert r.status_code == 201, r.text
    return r.json()


def count(db: Session, model: type) -> int:
    return db.scalar(select(func.count()).select_from(model)) or 0


def recos(db: Session, machine: Machine) -> list[Recommendation]:
    db.expire_all()
    return list(
        db.scalars(
            select(Recommendation).where(Recommendation.machine_id == machine.id)
        )
    )


def reco_of(
    db: Session, machine: Machine, code: str = "SPEED_ADJUST"
) -> Recommendation:
    """The one open recommendation of an action (the S2 primary by default)."""
    [row] = [r for r in recos(db, machine) if r.action_code == code]
    return row
