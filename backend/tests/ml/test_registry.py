"""Tests for app.ml.registry (SPEC section 4.5).

Self-contained: the fixture fits tiny models and writes ``metadata.json`` by
hand, so the tests also run in the api container, which has no ``ml/`` source.
The writer side (``ml/src/export.py``) is tested in ``ml/tests/test_export.py``.
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import pytest
import sklearn
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import RandomForestClassifier

from app.ml.features import FEATURES, build_features
from app.ml.inference import MODE_LABELS, failure_probability, mode_probabilities
from app.ml.registry import ModelBundle, load_model_bundle

BINARY_FILE = "model_binary.joblib"
MODES_FILE = "model_modes.joblib"


def _frame(n: int = 200) -> pd.DataFrame:
    rng = np.random.default_rng(0)
    return pd.DataFrame(
        {
            "quality_variant": rng.choice(["L", "M", "H"], n),
            "air_temp_k": rng.normal(300, 2, n),
            "process_temp_k": rng.normal(310, 1, n),
            "rotational_speed_rpm": rng.normal(1500, 150, n),
            "torque_nm": rng.normal(40, 10, n),
            "tool_wear_min": rng.integers(0, 250, n),
        }
    )


def _metadata() -> dict[str, Any]:
    """A metadata.json dict in the SPEC section 4.5 format."""
    return {
        "version": "2026-12-09T0000-rf",
        "trained_at": "2026-12-09T00:00:00Z",
        "sklearn_version": sklearn.__version__,
        "versions": {"xgboost": "0", "numpy": np.__version__, "pandas": "0"},
        "binary": {
            "algorithm": "RandomForestClassifier",
            "calibration": "isotonic",
            "features": list(FEATURES),
            "threshold": 0.2,
            "metrics": {
                "f1": 0.8,
                "pr_auc": 0.9,
                "precision": 0.8,
                "recall": 0.8,
                "brier": 0.01,
                "cv_pr_auc": 0.9,
            },
        },
        "modes": {
            "algorithm": "RandomForestClassifier",
            "labels": list(MODE_LABELS),
            "features": list(FEATURES),
            "metrics": {
                "recall_per_mode": dict.fromkeys(MODE_LABELS, 0.5),
                "pr_auc_per_mode": dict.fromkeys(MODE_LABELS, 0.5),
                "top_mode_accuracy": 0.9,
            },
        },
        "dataset": {"name": "AI4I 2020", "rows": 200, "positives": 17},
        "files": {BINARY_FILE: 0, MODES_FILE: 0},
    }


@pytest.fixture
def exported(tmp_path: Path) -> Path:
    x = build_features(_frame())
    y = (x["torque_nm"] > 45).astype(int)
    binary = CalibratedClassifierCV(
        RandomForestClassifier(n_estimators=5, random_state=42), method="isotonic", cv=3
    ).fit(x, y)
    ym = np.column_stack(
        [y, x["tool_wear_min"] > 200, x["air_temp_k"] > 300, x["torque_nm"] > 50]
    ).astype(int)
    modes = RandomForestClassifier(n_estimators=5, random_state=42).fit(x, ym)
    out = tmp_path / "current"
    out.mkdir()
    joblib.dump(binary, out / BINARY_FILE)
    joblib.dump(modes, out / MODES_FILE)
    (out / "metadata.json").write_text(json.dumps(_metadata()), encoding="utf-8")
    return out


def _edit(model_dir: Path, fn: Any) -> None:
    p = model_dir / "metadata.json"
    meta = json.loads(p.read_text(encoding="utf-8"))
    fn(meta)
    p.write_text(json.dumps(meta), encoding="utf-8")


def test_round_trip(exported: Path) -> None:
    bundle = load_model_bundle(exported)
    assert isinstance(bundle, ModelBundle)
    assert bundle.version == "2026-12-09T0000-rf"
    assert bundle.threshold == 0.2
    assert bundle.binary_features == FEATURES
    assert bundle.mode_features == FEATURES
    x = build_features(_frame(5)).iloc[:2]
    p = failure_probability(bundle.binary, x[bundle.binary_features])
    assert len(p) == 2
    assert all(isinstance(v, float) and 0.0 <= v <= 1.0 for v in p)
    modes = mode_probabilities(bundle.modes, x[bundle.mode_features])
    assert len(modes) == 2
    assert all(tuple(r) == MODE_LABELS for r in modes)
    assert all(0.0 <= v <= 1.0 for r in modes for v in r.values())


def test_input_ranges_exposed(exported: Path) -> None:
    ranges = {"split": "train", "columns": {"torque_nm": {"min": 3.8, "max": 76.6}}}
    _edit(exported, lambda m: m.update(input_ranges=ranges))
    assert load_model_bundle(exported).input_ranges == ranges


def test_input_ranges_absent_is_none(exported: Path) -> None:
    bundle = load_model_bundle(exported)
    assert "input_ranges" not in bundle.metadata
    assert bundle.input_ranges is None


def test_failure_probability_plain_estimator() -> None:
    x = build_features(_frame())
    y = (x["torque_nm"] > 45).astype(int)
    model = RandomForestClassifier(n_estimators=5, random_state=42).fit(x, y)
    p = failure_probability(model, x.iloc[:4])
    assert p == pytest.approx(list(model.predict_proba(x.iloc[:4])[:, 1]))


def test_missing_files(exported: Path, tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="metadata.json"):
        load_model_bundle(tmp_path / "empty")
    (exported / "model_modes.joblib").unlink()
    with pytest.raises(FileNotFoundError, match="model_modes.joblib"):
        load_model_bundle(exported)


def test_invalid_json(exported: Path) -> None:
    (exported / "metadata.json").write_text("{nope", encoding="utf-8")
    with pytest.raises(ValueError, match="not valid JSON"):
        load_model_bundle(exported)


@pytest.mark.parametrize(
    "path",
    [
        "version",
        "trained_at",
        "sklearn_version",
        "binary",
        "binary.threshold",
        "modes.labels",
    ],
)
def test_missing_key(exported: Path, path: str) -> None:
    def drop(meta: dict[str, Any]) -> None:
        *parents, last = path.split(".")
        node = meta
        for k in parents:
            node = node[k]
        del node[last]

    _edit(exported, drop)
    with pytest.raises(ValueError, match="missing required key"):
        load_model_bundle(exported)


@pytest.mark.parametrize("value", [123, None, "yesterday", "2026-13-45T00:00:00Z"])
def test_bad_trained_at(exported: Path, value: Any) -> None:
    _edit(exported, lambda m: m.__setitem__("trained_at", value))
    with pytest.raises(ValueError, match="trained_at"):
        load_model_bundle(exported)


@pytest.mark.parametrize("value", [0, 1, -0.1, 1.5, "0.2"])
def test_bad_threshold(exported: Path, value: Any) -> None:
    _edit(exported, lambda m: m["binary"].__setitem__("threshold", value))
    with pytest.raises(ValueError, match="threshold"):
        load_model_bundle(exported)


def test_bad_labels(exported: Path) -> None:
    labels = ["HDF", "TWF", "PWF", "OSF"]
    _edit(exported, lambda m: m["modes"].__setitem__("labels", labels))
    with pytest.raises(ValueError, match="labels"):
        load_model_bundle(exported)


@pytest.mark.parametrize("section", ["binary", "modes"])
def test_empty_features(exported: Path, section: str) -> None:
    _edit(exported, lambda m: m[section].__setitem__("features", []))
    with pytest.raises(ValueError, match="features"):
        load_model_bundle(exported)


def test_sklearn_version_mismatch_warns(
    exported: Path, caplog: pytest.LogCaptureFixture
) -> None:
    _edit(exported, lambda m: m.__setitem__("sklearn_version", "0.0.1"))
    with caplog.at_level(logging.WARNING, logger="app.ml.registry"):
        bundle = load_model_bundle(exported)
    assert bundle.threshold == 0.2
    assert any("0.0.1" in r.getMessage() for r in caplog.records)


def test_no_warning_when_versions_match(
    exported: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING, logger="app.ml.registry"):
        load_model_bundle(exported)
    assert not caplog.records


def test_feature_order_mismatch(exported: Path) -> None:
    swapped = [FEATURES[1], FEATURES[0], *FEATURES[2:]]
    _edit(exported, lambda m: m["binary"].__setitem__("features", swapped))
    with pytest.raises(ValueError, match="feature_names_in_"):
        load_model_bundle(exported)


def test_modes_feature_mismatch(exported: Path) -> None:
    _edit(exported, lambda m: m["modes"].__setitem__("features", FEATURES[:-1]))
    with pytest.raises(ValueError, match="modes.features"):
        load_model_bundle(exported)


@pytest.mark.parametrize("name", [BINARY_FILE, MODES_FILE])
def test_corrupt_model_file(exported: Path, name: str) -> None:
    (exported / name).write_bytes(b"not a joblib file")
    with pytest.raises(ValueError, match=f"could not load {name}"):
        load_model_bundle(exported)


def _real_model_dir() -> Path | None:
    """MODEL_DIR, then the api container's /models/current, then the repo."""
    candidates: list[Path] = []
    if os.environ.get("MODEL_DIR"):
        candidates.append(Path(os.environ["MODEL_DIR"]))
    candidates.append(Path("/models/current"))
    for parent in Path(__file__).resolve().parents:
        repo = parent / "ml" / "artifacts" / "current"
        if repo.is_dir():
            candidates.append(repo)
            break
    return next((c for c in candidates if (c / "metadata.json").is_file()), None)


def test_real_artifacts_load() -> None:
    model_dir = _real_model_dir()
    if model_dir is None:
        pytest.skip(
            "no metadata.json in $MODEL_DIR, /models/current or "
            "ml/artifacts/current (run the trainer first)"
        )
    bundle = load_model_bundle(model_dir)
    for model, features in (
        (bundle.binary, bundle.binary_features),
        (bundle.modes, bundle.mode_features),
    ):
        names = getattr(model, "feature_names_in_", None)
        if names is None and hasattr(model, "calibrated_classifiers_"):
            inner = model.calibrated_classifiers_[0].estimator
            names = getattr(inner, "feature_names_in_", None)
        if names is not None:
            assert list(names) == features
    x = build_features(_frame(3))
    p = failure_probability(bundle.binary, x[bundle.binary_features])
    assert len(p) == 3
    assert all(isinstance(v, float) and 0.0 <= v <= 1.0 for v in p)
    modes = mode_probabilities(bundle.modes, x[bundle.mode_features])
    assert len(modes) == 3
    assert all(tuple(r) == MODE_LABELS for r in modes)
    assert all(0.0 <= v <= 1.0 for r in modes for v in r.values())


def test_explainer_built_once_at_load(
    exported: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import app.ml.registry as registry

    calls: list[int] = []
    real = registry.build_explainer

    def counting(model: Any, features: list[str]) -> Any:
        calls.append(1)
        return real(model, features)

    monkeypatch.setattr(registry, "build_explainer", counting)
    bundle = load_model_bundle(exported)

    assert len(calls) == 1
    assert bundle.explainer is not None
    assert bundle.explainer.features == bundle.binary_features


def test_loading_survives_a_failing_explainer(
    exported: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import app.ml.registry as registry

    def boom(*_a: Any, **_k: Any) -> Any:
        raise RuntimeError("no shap")

    monkeypatch.setattr(registry, "build_explainer", boom)
    bundle = load_model_bundle(exported)

    assert bundle.explainer is None
    assert bundle.binary is not None
