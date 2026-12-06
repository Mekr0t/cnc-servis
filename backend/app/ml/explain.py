"""Per-prediction explanations for the binary model (SPEC section 4.6).

``build_explainer`` is called ONCE per loaded model (building a SHAP
``TreeExplainer`` copies the trees, which is slow); ``top_factors`` is then cheap
and returns, for every row, the up to ``k`` features that push P(failure) up the
most, in the shape of the ``top_factors`` field of the API:
``{"feature", "value", "contribution"}``. Features whose contribution is not
positive are omitted, so fewer than ``k`` items are possible (even none).

Units of ``contribution`` (method ``"shap"``):

* Random forest / extra trees: SHAP value for class 1, i.e. a change of the
  forest's probability of failure (additive: expected value + sum of
  contributions = the forest's ``predict_proba[:, 1]``).
* ``CalibratedClassifierCV`` (the exported winner, SPEC 4.5): every inner fitted
  forest (``calibrated_classifiers_[i].estimator``) is explained and the class-1
  SHAP values are averaged. The contributions are therefore in the UNCALIBRATED
  forest probability space, not in calibrated probability. Isotonic calibration
  is monotonic, so the ranking of the factors is still meaningful, but the
  numbers do not sum to the calibrated ``failure_probability``.
* XGBoost: the default ``TreeExplainer`` output, i.e. SHAP values in log-odds
  (margin) units, not probability.

Fallback (method ``"importance"``): when the model type is not supported by
``TreeExplainer`` or SHAP raises, contributions are the model's GLOBAL
``feature_importances_`` (averaged over the inner models of a calibrated model).
They do NOT depend on the row: the top factors are the globally most important
features, and ``value`` is the row's value. Callers can tell the two apart via
``Explainer.method``. If not even importances are available, ``top_factors``
returns an empty list per row. Explainability never raises into a prediction.

Only the columns of ``features`` are used (callers build them with
``build_features`` / ``derive``); label and leakage columns are never read.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import Any

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

METHOD_SHAP = "shap"
METHOD_IMPORTANCE = "importance"


def _inner_models(model: Any) -> list[Any]:
    """The fitted models to explain: the inner estimators of a calibrated model."""
    calibrated = getattr(model, "calibrated_classifiers_", None)
    if calibrated is not None:
        return [c.estimator for c in calibrated]
    return [model]


def _importances(model: Any, n_features: int) -> np.ndarray | None:
    values: list[np.ndarray] = []
    for m in _inner_models(model):
        imp = getattr(m, "feature_importances_", None)
        if imp is None:
            return None
        arr = np.asarray(imp, dtype=float)
        if arr.shape != (n_features,):
            return None
        values.append(arr)
    return np.mean(values, axis=0)


def _class1(values: Any) -> np.ndarray:
    """Class-1 SHAP matrix (n_rows, n_features) from any shap output layout."""
    if isinstance(values, list):  # older shap: one array per class
        arr = np.asarray(values[-1])
    else:
        arr = np.asarray(values)
        if arr.ndim == 3:  # (n_rows, n_features, n_classes)
            arr = arr[:, :, -1]
    return arr


def _expected(explainer: Any) -> float:
    ev = np.atleast_1d(np.asarray(explainer.expected_value, dtype=float))
    return float(ev[-1])


class Explainer:
    """Explainer built once per model; see the module docstring."""

    def __init__(self, features: Sequence[str]) -> None:
        self.features: list[str] = list(features)
        self.method: str = METHOD_IMPORTANCE
        self.expected_value: float | None = None
        self._tree_explainers: list[Any] = []
        self._importances: np.ndarray | None = None

    def contributions(self, x: pd.DataFrame) -> np.ndarray:
        """Contribution matrix (n_rows, n_features) in the units of ``method``."""
        x = x[self.features]
        if self.method == METHOD_SHAP:
            try:
                parts = [_class1(e.shap_values(x)) for e in self._tree_explainers]
                return np.mean(parts, axis=0)
            except Exception:
                logger.warning(
                    "SHAP failed, using global feature importances", exc_info=True
                )
                self.method = METHOD_IMPORTANCE
        if self._importances is None:
            return np.zeros((len(x), len(self.features)))
        return np.tile(self._importances, (len(x), 1))


def build_explainer(model: Any, features: Sequence[str]) -> Explainer:
    """Build the explainer for ``model`` (do this once, at model load)."""
    import shap

    ex = Explainer(features)
    ex._importances = _importances(model, len(ex.features))
    try:
        explainers = [shap.TreeExplainer(m) for m in _inner_models(model)]
        ex._tree_explainers = explainers
        ex.expected_value = float(np.mean([_expected(e) for e in explainers]))
        ex.method = METHOD_SHAP
    except Exception:
        logger.warning(
            "TreeExplainer unavailable for %s, using global feature importances",
            type(model).__name__,
            exc_info=True,
        )
    return ex


def top_factors(
    explainer: Explainer, x: pd.DataFrame, k: int = 3
) -> list[list[dict[str, Any]]]:
    """Per row, up to ``k`` features with the largest positive contribution."""
    if len(x) == 0:
        return []
    contrib = explainer.contributions(x)
    values = x[explainer.features].to_numpy(dtype=float)
    out: list[list[dict[str, Any]]] = []
    for row_values, row_contrib in zip(values, contrib, strict=True):
        order = np.argsort(-row_contrib, kind="stable")[:k]
        out.append(
            [
                {
                    "feature": explainer.features[i],
                    "value": float(row_values[i]),
                    "contribution": float(row_contrib[i]),
                }
                for i in order
                if row_contrib[i] > 0
            ]
        )
    return out
