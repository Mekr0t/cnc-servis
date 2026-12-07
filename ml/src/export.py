"""Export the fitted models and ``metadata.json`` (SPEC section 4.5, AI-07).

Pure file IO: the models and the metrics dict come from ``train.run``; every
number in the metadata is copied from the metrics dict, nothing is recomputed.
The artifacts in ``ml/artifacts/current/`` must be produced by the trainer
container so they match the library versions of the API image (CLAUDE.md).
"""

from __future__ import annotations

import io
import json
import platform
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import sklearn
import xgboost
from sklearn.calibration import CalibratedClassifierCV
from sklearn.pipeline import Pipeline

MAX_ARTIFACT_BYTES = 20 * 1024 * 1024
BINARY_FILE = "model_binary.joblib"
MODES_FILE = "model_modes.joblib"
METADATA_FILE = "metadata.json"
DATASET_NAME = "AI4I 2020"

_SHORT_NAMES = {
    "RandomForestClassifier": "rf",
    "XGBClassifier": "xgb",
    "LogisticRegression": "logreg",
}


def estimator_name(model: Any) -> str:
    """Class name of the underlying estimator (unwraps calibration/pipelines)."""
    if isinstance(model, CalibratedClassifierCV):
        return estimator_name(model.estimator)
    if isinstance(model, Pipeline):  # the last step is the classifier
        return estimator_name(model.steps[-1][1])
    return type(model).__name__


def _check_features(model: Any, features: list[str], what: str) -> list[str]:
    features = list(features)
    if not features:
        raise ValueError(f"{what}: feature list is empty")
    names = getattr(model, "feature_names_in_", None)
    if names is not None and list(names) != features:
        raise ValueError(
            f"{what}: features {features} differ from the model's "
            f"feature_names_in_ {list(names)}"
        )
    return features


def _dump(model: Any) -> bytes:
    buf = io.BytesIO()
    joblib.dump(model, buf, compress=3)
    return buf.getvalue()


def build_metadata(
    binary_model: Any,
    modes_model: Any,
    metrics: dict[str, Any],
    trained_at: datetime,
    files: dict[str, int],
) -> dict[str, Any]:
    winner = next(
        c for c in metrics["candidates"] if c["name"] == metrics["winner"]["name"]
    )
    thr = metrics["threshold"]
    test = thr["test"]
    modes = metrics["modes"]
    if "input_ranges" not in metrics:
        raise ValueError("metrics: missing required key 'input_ranges'")
    algo = estimator_name(binary_model)
    stamp = trained_at.astimezone(UTC)
    return {
        "version": f"{stamp:%Y-%m-%dT%H%M}-{_SHORT_NAMES.get(algo, algo.lower())}",
        "trained_at": stamp.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "sklearn_version": sklearn.__version__,
        "versions": {
            "xgboost": xgboost.__version__,
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "python": platform.python_version(),
        },
        "binary": {
            "algorithm": algo,
            "calibration": thr["calibration"],
            "features": _check_features(binary_model, winner["features"], "binary"),
            "threshold": thr["value"],
            "metrics": {
                "f1": test["f1"],
                "pr_auc": test["pr_auc"],
                "precision": test["precision"],
                "recall": test["recall"],
                "brier": test["brier"],
                "cv_pr_auc": winner["cv"]["pr_auc"],
            },
        },
        "modes": {
            "algorithm": estimator_name(modes_model),
            "labels": list(modes["labels"]),
            "features": _check_features(modes_model, modes["features"], "modes"),
            "metrics": {
                "recall_per_mode": modes["test"]["recall_per_mode"],
                "pr_auc_per_mode": {
                    k: v["pr_auc"] for k, v in modes["test"]["per_mode"].items()
                },
                "top_mode_accuracy": modes["test"]["top_mode_accuracy"]["accuracy"],
            },
        },
        "dataset": {
            "name": DATASET_NAME,
            "rows": metrics["dataset"]["rows"],
            "positives": metrics["dataset"]["positives"],
        },
        "input_ranges": metrics["input_ranges"],
        "files": files,
    }


def export_artifacts(
    binary_model: Any,
    modes_model: Any,
    metrics: dict[str, Any],
    artifacts_dir: Path,
    trained_at: datetime,
) -> dict[str, Any]:
    """Write the two joblib files and metadata.json; return the metadata.

    Nothing is written if the total size would exceed ``MAX_ARTIFACT_BYTES``.
    """
    blobs = {BINARY_FILE: _dump(binary_model), MODES_FILE: _dump(modes_model)}
    sizes = {name: len(b) for name, b in blobs.items()}
    meta = build_metadata(binary_model, modes_model, metrics, trained_at, sizes)
    text = json.dumps(meta, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    total = sum(sizes.values()) + len(text.encode("utf-8"))
    if total > MAX_ARTIFACT_BYTES:
        raise ValueError(
            f"artifacts are {total} bytes, over the limit of {MAX_ARTIFACT_BYTES} "
            f"({sizes}); reduce n_estimators / max_depth in the grids"
        )
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    for name, blob in blobs.items():
        (artifacts_dir / name).write_bytes(blob)
    (artifacts_dir / METADATA_FILE).write_text(text, encoding="utf-8", newline="\n")
    return meta
