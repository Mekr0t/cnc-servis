"""The model bundle of this API process and its registration in ``ml_models``.

SPEC §1, principle 4: the API loads ``MODEL_DIR`` at startup and registers the
bundle (one binary + one modes row with the same version) as the active models.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ml.registry import BINARY_FILE, MODES_FILE, ModelBundle, load_model_bundle
from app.models import MlModel, ModelTask
from app.services.errors import UnavailableError

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ActiveModels:
    """The loaded bundle and its ``ml_models`` rows (in the caller's session)."""

    bundle: ModelBundle
    binary: MlModel
    modes: MlModel


def single_threaded(model: Any) -> None:
    """Predict one row on one thread.

    The forests are trained with ``n_jobs=-1``; for a single reading the thread
    pool costs more than the prediction (≈240 ms vs. ≈45 ms per reading with
    the calibrated forest). The probabilities stay the same.
    """
    if hasattr(model, "n_jobs"):
        model.n_jobs = 1
    for calibrated in getattr(model, "calibrated_classifiers_", None) or []:
        single_threaded(calibrated.estimator)


class ModelRuntime:
    """The model bundle loaded by this process (or why there is none)."""

    def __init__(
        self,
        bundle: ModelBundle | None,
        model_dir: Path,
        error: str | None = None,
    ) -> None:
        self.bundle = bundle
        self.model_dir = model_dir
        self.error = error

    @classmethod
    def load(cls, model_dir: Path) -> ModelRuntime:
        try:
            bundle = load_model_bundle(model_dir)
        except (OSError, ValueError) as exc:
            logger.warning("no model loaded from %s: %s", model_dir, exc)
            return cls(None, model_dir, str(exc))
        single_threaded(bundle.binary)
        single_threaded(bundle.modes)
        logger.info("model %s loaded from %s", bundle.version, model_dir)
        return cls(bundle, model_dir)

    def require_bundle(self) -> ModelBundle:
        if self.bundle is None:
            raise UnavailableError(
                "No model is loaded: train one with "
                "`docker compose --profile train run --rm trainer` and restart the api"
                + (f" ({self.error})" if self.error else "")
            )
        return self.bundle

    def active(self, db: Session) -> ActiveModels:
        """The bundle and its rows, registering and activating them if needed."""
        bundle = self.require_bundle()
        binary, modes = ensure_registered(db, bundle, self.model_dir)
        return ActiveModels(bundle, binary, modes)


def _new_row(bundle: ModelBundle, task: ModelTask, model_dir: Path) -> MlModel:
    section = bundle.metadata[task.value]
    return MlModel(
        version=bundle.version,
        task=task,
        algorithm=str(section.get("algorithm", "unknown")),
        features=list(section["features"]),
        threshold=bundle.threshold if task is ModelTask.binary else None,
        metrics=dict(section.get("metrics", {})),
        artifact_path=str(
            model_dir / (BINARY_FILE if task is ModelTask.binary else MODES_FILE)
        ),
        trained_at=datetime.fromisoformat(bundle.metadata["trained_at"]),
        is_active=False,
    )


def _rows(db: Session, version: str) -> dict[ModelTask, MlModel]:
    rows = db.scalars(select(MlModel).where(MlModel.version == version))
    return {row.task: row for row in rows}


def ensure_registered(
    db: Session, bundle: ModelBundle, model_dir: Path
) -> tuple[MlModel, MlModel]:
    """Rows of the bundle (binary, modes), inserted and activated if needed.

    Flushes but does not commit. Another process registering the same bundle at
    the same time makes the insert fail; the rows are then read again.
    """
    rows = _rows(db, bundle.version)
    if len(rows) == 2 and all(row.is_active for row in rows.values()):
        return rows[ModelTask.binary], rows[ModelTask.modes]
    try:
        with db.begin_nested():
            for task in ModelTask:
                if task not in rows:
                    rows[task] = _new_row(bundle, task, model_dir)
                    db.add(rows[task])
            # At most one active model per task: deactivate the others first.
            db.execute(
                update(MlModel)
                .where(MlModel.version != bundle.version, MlModel.is_active)
                .values(is_active=False)
            )
            for row in rows.values():
                row.is_active = True
            db.flush()
    except IntegrityError:
        rows = _rows(db, bundle.version)
        if len(rows) != 2:
            raise
    else:
        logger.info("model %s registered as the active model", bundle.version)
    return rows[ModelTask.binary], rows[ModelTask.modes]
