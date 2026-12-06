"""Tests for app.ml.explain (SPEC 4.6): top_factors via SHAP with a fallback."""

from __future__ import annotations

import statistics
import time
from typing import Any

import numpy as np
import pandas as pd
import pytest
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold
from xgboost import XGBClassifier

from app.ml import explain
from app.ml.explain import build_explainer, top_factors
from app.ml.features import FEATURES, LEAKAGE_COLUMNS, build_features


def make_data(n: int = 600, seed: int = 0) -> tuple[pd.DataFrame, pd.Series]:
    rng = np.random.default_rng(seed)
    raw = pd.DataFrame(
        {
            "quality_variant": rng.choice(["L", "M", "H"], n),
            "air_temp_k": rng.normal(300, 2, n),
            "process_temp_k": rng.normal(310, 1.5, n),
            "rotational_speed_rpm": rng.normal(1500, 180, n),
            "torque_nm": rng.normal(40, 10, n),
            "tool_wear_min": rng.integers(0, 250, n),
        }
    )
    x = build_features(raw)
    y = (x["delta_t_k"] < 8.7) | (x["power_w"] > 9000) | (x["strain_min_nm"] > 11000)
    return x[FEATURES], y.astype(int)


@pytest.fixture(scope="module")
def data() -> tuple[pd.DataFrame, pd.Series]:
    return make_data()


@pytest.fixture(scope="module")
def rf(data: tuple[pd.DataFrame, pd.Series]) -> RandomForestClassifier:
    x, y = data
    return RandomForestClassifier(
        n_estimators=30, max_depth=6, random_state=42, n_jobs=1
    ).fit(x, y)


@pytest.fixture(scope="module")
def calibrated(data: tuple[pd.DataFrame, pd.Series]) -> CalibratedClassifierCV:
    x, y = data
    base = RandomForestClassifier(
        n_estimators=20, max_depth=6, random_state=42, n_jobs=1
    )
    cal = CalibratedClassifierCV(
        base,
        method="isotonic",
        cv=StratifiedKFold(3, shuffle=True, random_state=42),
    )
    return cal.fit(x, y)


@pytest.fixture(scope="module")
def xgb(data: tuple[pd.DataFrame, pd.Series]) -> XGBClassifier:
    x, y = data
    return XGBClassifier(
        n_estimators=20, max_depth=3, random_state=42, n_jobs=1, tree_method="hist"
    ).fit(x, y)


def check_factors(
    result: list[list[dict[str, Any]]], x: pd.DataFrame, k: int = 3
) -> None:
    assert len(result) == len(x)
    for i, factors in enumerate(result):
        assert len(factors) <= k
        contribs = [f["contribution"] for f in factors]
        assert all(c > 0 for c in contribs)
        assert contribs == sorted(contribs, reverse=True)
        for f in factors:
            assert set(f) == {"feature", "value", "contribution"}
            assert f["feature"] in FEATURES
            assert f["value"] == pytest.approx(float(x.iloc[i][f["feature"]]))
        assert len({f["feature"] for f in factors}) == len(factors)


@pytest.mark.parametrize("fixture", ["rf", "calibrated", "xgb"])
def test_top_factors_shape(
    fixture: str, request: pytest.FixtureRequest, data: tuple[pd.DataFrame, pd.Series]
) -> None:
    model = request.getfixturevalue(fixture)
    x, y = data
    ex = build_explainer(model, FEATURES)
    assert ex.method == "shap"
    rows = x[y == 1].head(8)
    check_factors(top_factors(ex, rows), rows)
    assert any(top_factors(ex, rows))
    assert top_factors(ex, rows, k=1) == [r[:1] for r in top_factors(ex, rows)]
    assert top_factors(ex, x.iloc[:0]) == []


def test_extra_columns_ignored(
    rf: RandomForestClassifier, data: tuple[pd.DataFrame, pd.Series]
) -> None:
    x, y = data
    ex = build_explainer(rf, FEATURES)
    rows = x.head(3).copy()
    rows["failure"] = 1  # a leakage column must be ignored, not used
    assert LEAKAGE_COLUMNS[0] in rows.columns
    assert top_factors(ex, rows) == top_factors(ex, x.head(3))


def test_deterministic(
    calibrated: CalibratedClassifierCV, data: tuple[pd.DataFrame, pd.Series]
) -> None:
    x, _ = data
    rows = x.head(5)
    a = top_factors(build_explainer(calibrated, FEATURES), rows)
    b = top_factors(build_explainer(calibrated, FEATURES), rows)
    assert a == b


def test_rf_additivity(
    rf: RandomForestClassifier, data: tuple[pd.DataFrame, pd.Series]
) -> None:
    x, _ = data
    rows = x.head(5)
    ex = build_explainer(rf, FEATURES)
    assert ex.expected_value is not None
    total = ex.contributions(rows).sum(axis=1) + ex.expected_value
    np.testing.assert_allclose(total, rf.predict_proba(rows)[:, 1], atol=1e-6)


def test_calibrated_is_mean_of_inner_models(
    calibrated: CalibratedClassifierCV, data: tuple[pd.DataFrame, pd.Series]
) -> None:
    x, _ = data
    rows = x.head(4)
    ex = build_explainer(calibrated, FEATURES)
    inner = [
        c.estimator.predict_proba(rows)[:, 1]
        for c in calibrated.calibrated_classifiers_
    ]
    assert ex.expected_value is not None
    total = ex.contributions(rows).sum(axis=1) + ex.expected_value
    np.testing.assert_allclose(total, np.mean(inner, axis=0), atol=1e-6)


def test_fallback_when_tree_explainer_unavailable(
    rf: RandomForestClassifier,
    data: tuple[pd.DataFrame, pd.Series],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import shap

    def boom(*_a: Any, **_k: Any) -> Any:
        raise RuntimeError("unsupported")

    monkeypatch.setattr(shap, "TreeExplainer", boom)
    x, _ = data
    ex = build_explainer(rf, FEATURES)
    assert ex.method == "importance"
    rows = x.head(4)
    result = top_factors(ex, rows)
    check_factors(result, rows)
    expected = [
        FEATURES[i] for i in np.argsort(-rf.feature_importances_, kind="stable")[:3]
    ]
    assert [f["feature"] for f in result[0]] == expected
    assert [f["feature"] for f in result[1]] == expected  # row independent
    assert result[0][0]["contribution"] == pytest.approx(
        float(rf.feature_importances_.max())
    )


def test_fallback_when_shap_fails_at_runtime(
    rf: RandomForestClassifier, data: tuple[pd.DataFrame, pd.Series]
) -> None:
    x, _ = data
    ex = build_explainer(rf, FEATURES)

    class Broken:
        def shap_values(self, *_a: Any, **_k: Any) -> Any:
            raise ValueError("additivity check failed")

    ex._tree_explainers = [Broken()]
    rows = x.head(2)
    result = top_factors(ex, rows)
    assert ex.method == "importance"
    check_factors(result, rows)
    assert result[0]


def test_unsupported_model_returns_empty_factors(
    data: tuple[pd.DataFrame, pd.Series],
) -> None:
    x, y = data
    lr = LogisticRegression(max_iter=500).fit(x, y)
    ex = build_explainer(lr, FEATURES)
    assert ex.method == "importance"
    assert top_factors(ex, x.head(3)) == [[], [], []]


def test_latency_per_row() -> None:
    x, y = make_data(n=3000, seed=1)
    rf = RandomForestClassifier(
        n_estimators=200,
        max_depth=12,
        min_samples_leaf=3,
        class_weight="balanced_subsample",
        random_state=42,
        n_jobs=-1,
    ).fit(x, y)
    cal = CalibratedClassifierCV(
        RandomForestClassifier(
            n_estimators=100, max_depth=12, random_state=42, n_jobs=-1
        ),
        method="isotonic",
        cv=StratifiedKFold(5, shuffle=True, random_state=42),
    ).fit(x, y)
    for model in (rf, cal):
        ex = build_explainer(model, FEATURES)
        assert ex.method == "shap"
        row = x.iloc[[0]]
        top_factors(ex, row)  # warm-up
        times = []
        for i in range(5):
            t0 = time.perf_counter()
            top_factors(ex, x.iloc[[i]])
            times.append(time.perf_counter() - t0)
        assert statistics.median(times) < 0.4, times


def test_module_does_not_import_sim() -> None:
    assert "app.sim" not in vars(explain)
