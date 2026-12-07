"""Load the exported model artifacts (SPEC section 4.5).

File IO only: no DB, no HTTP, no clock. Registering the model in ``ml_models``
and exposing it in ``/health`` belong to the API layer (ARCH-06).
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import joblib
import sklearn

from app.ml.explain import build_explainer
from app.ml.inference import MODE_LABELS

logger = logging.getLogger(__name__)

BINARY_FILE = "model_binary.joblib"
MODES_FILE = "model_modes.joblib"
RUL_FILE = "model_rul.joblib"  # optional (AI-11)
METADATA_FILE = "metadata.json"


@dataclass(frozen=True)
class ModelBundle:
    version: str
    binary: Any
    modes: Any
    threshold: float
    binary_features: list[str]
    mode_features: list[str]
    metadata: dict[str, Any]
    # Training min/max of the raw inputs (what-if slider bounds); None for
    # metadata written before the field existed.
    input_ranges: dict[str, Any] | None = None
    # SHAP explainer of the binary model, built once at load (SPEC 4.6); None if
    # it could not be built, then top_factors stay null.
    explainer: Any | None = None
    # Remaining tool life regressor (AI-11); None if the artifact is absent, then
    # the API returns tool_life_remaining_pred_min = null.
    rul: Any | None = None
    rul_features: list[str] | None = None


def _require(meta: dict[str, Any], path: str) -> Any:
    node: Any = meta
    for key in path.split("."):
        if not isinstance(node, dict) or key not in node:
            raise ValueError(f"metadata.json: missing required key '{path}'")
        node = node[key]
    return node


def validate_metadata(meta: dict[str, Any]) -> None:
    for key in (
        "version",
        "trained_at",
        "sklearn_version",
        "binary.features",
        "binary.threshold",
        "modes.labels",
        "modes.features",
    ):
        _require(meta, key)
    trained_at = meta["trained_at"]
    if not isinstance(trained_at, str):
        raise ValueError(
            f"metadata.json: trained_at must be an ISO 8601 string, got {trained_at!r}"
        )
    try:
        datetime.fromisoformat(trained_at)
    except ValueError:
        raise ValueError(
            f"metadata.json: trained_at must be an ISO 8601 string, got {trained_at!r}"
        ) from None
    threshold = meta["binary"]["threshold"]
    if (
        isinstance(threshold, bool)
        or not isinstance(threshold, int | float)
        or not 0 < threshold < 1
    ):
        raise ValueError(
            f"metadata.json: threshold must be in (0, 1), got {threshold!r}"
        )
    if tuple(meta["modes"]["labels"]) != MODE_LABELS:
        raise ValueError(
            f"metadata.json: modes.labels {meta['modes']['labels']} "
            f"!= expected {list(MODE_LABELS)}"
        )
    for section in ("binary", "modes"):
        feats = meta[section]["features"]
        if not isinstance(feats, list) or not feats:
            raise ValueError(f"metadata.json: {section}.features must be non-empty")


def _feature_names_in(model: Any) -> list[str] | None:
    """``feature_names_in_`` of ``model``, or of the fitted estimator inside a
    ``CalibratedClassifierCV``; ``None`` if the model was fitted without names."""
    names = getattr(model, "feature_names_in_", None)
    if names is None:
        calibrated = getattr(model, "calibrated_classifiers_", None)
        if calibrated:
            names = getattr(calibrated[0].estimator, "feature_names_in_", None)
    return None if names is None else [str(n) for n in names]


def _check_model_features(model: Any, features: list[str], section: str) -> None:
    names = _feature_names_in(model)
    if names is not None and names != list(features):
        raise ValueError(
            f"metadata.json: {section}.features {list(features)} differ from the "
            f"model's feature_names_in_ {names}"
        )


def _load_model(path: Path) -> Any:
    try:
        return joblib.load(path)
    except Exception as e:  # joblib/pickle raise many unrelated types
        raise ValueError(f"could not load {path.name}: {e}") from e


def _build_explainer(model: Any, features: list[str]) -> Any | None:
    """The explainer of the binary model; loading never fails because of it."""
    try:
        return build_explainer(model, features)
    except Exception:
        logger.warning("could not build the explainer: top_factors off", exc_info=True)
        return None


def _load_rul(
    model_dir: Path, meta: dict[str, Any]
) -> tuple[Any | None, list[str] | None]:
    """The optional RUL regressor; any problem means "no RUL model", never an error."""
    path = model_dir / RUL_FILE
    section = meta.get("rul")
    if not path.is_file() or not isinstance(section, dict):
        return None, None
    features = section.get("features")
    try:
        if not isinstance(features, list) or not features:
            raise ValueError("rul.features must be a non-empty list")
        model = _load_model(path)
        _check_model_features(model, features, "rul")
    except ValueError:
        logger.warning(
            "RUL model not used: tool_life_remaining_pred_min off", exc_info=True
        )
        return None, None
    return model, [str(f) for f in features]


def load_model_bundle(model_dir: Path) -> ModelBundle:
    """Load both models and metadata.json from ``model_dir`` and validate them."""
    model_dir = Path(model_dir)
    paths = {
        name: model_dir / name for name in (METADATA_FILE, BINARY_FILE, MODES_FILE)
    }
    for path in paths.values():
        if not path.is_file():
            raise FileNotFoundError(f"model artifact not found: {path}")
    try:
        meta = json.loads(paths[METADATA_FILE].read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ValueError(f"metadata.json is not valid JSON: {e}") from e
    if not isinstance(meta, dict):
        raise ValueError("metadata.json: top level must be an object")
    validate_metadata(meta)

    if meta["sklearn_version"] != sklearn.__version__:
        logger.warning(
            "model trained with scikit-learn %s but %s is installed; "
            "retrain via the trainer container",
            meta["sklearn_version"],
            sklearn.__version__,
        )
    binary = _load_model(paths[BINARY_FILE])
    modes = _load_model(paths[MODES_FILE])
    _check_model_features(binary, meta["binary"]["features"], "binary")
    _check_model_features(modes, meta["modes"]["features"], "modes")
    rul, rul_features = _load_rul(model_dir, meta)
    return ModelBundle(
        rul=rul,
        rul_features=rul_features,
        explainer=_build_explainer(binary, list(meta["binary"]["features"])),
        version=meta["version"],
        binary=binary,
        modes=modes,
        threshold=float(meta["binary"]["threshold"]),
        binary_features=list(meta["binary"]["features"]),
        mode_features=list(meta["modes"]["features"]),
        metadata=meta,
        input_ranges=meta.get("input_ranges"),
    )
