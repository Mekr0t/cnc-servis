"""Remaining tool life (RUL) regression (SPEC section 4.1, AI-11).

data/processed/ai4i_clean.parquet -> the ``rul`` key of ml/reports/metrics.json
and, with --artifacts-dir, ml/artifacts/current/model_rul.joblib + the ``rul``
section and the file size in metadata.json. Nothing else in those files, and
neither model_binary.joblib nor model_modes.joblib, is touched.

Target ``rul_min``: tool wear at the last row of the row's tool segment minus the
current wear (minutes of tool use left until the tool is replaced).

Segments. ``Tool wear [min]`` of the AI4I rows, taken in UDI order, rises and
drops back when the tool is replaced: a row whose wear is lower than the wear of
the previous row starts a new segment. ``clean.py`` drops no rows and keeps the
raw order (it only drops the UDI column, ``cleaning.json`` -> ``rows_dropped`` is
0), so the segments are derived from the cleaned parquet, which is still in UDI
order. Do not sort or shuffle the frame before ``add_segments``. The last
segment is censored (the dataset ends while the tool is still in use, so its
end wear is unknown) and is excluded from training and evaluation.

Features: exactly ``app.ml.features.build_features`` (the same function the API
calls). The failure flags and the segment id are never features (leakage rule).
Split by segment: GroupShuffleSplit 80/20 hold-out + GroupKFold(5) CV on the
training segments, so rows of one tool never sit on both sides.
"""

from __future__ import annotations

import argparse
import io
import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "backend"))

import joblib  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import sklearn  # noqa: E402
import xgboost  # noqa: E402
from app.ml.features import (  # noqa: E402
    FEATURES,
    LEAKAGE_COLUMNS,
    TOOL_LIFE_LIMIT_MIN,
    build_features,
)
from app.ml.inference import remaining_tool_life  # noqa: E402
from evaluate import DECIMALS  # noqa: E402
from export import MAX_ARTIFACT_BYTES, METADATA_FILE  # noqa: E402
from sklearn.base import BaseEstimator, clone  # noqa: E402
from sklearn.dummy import DummyRegressor  # noqa: E402
from sklearn.ensemble import RandomForestRegressor  # noqa: E402
from sklearn.model_selection import (  # noqa: E402
    GroupKFold,
    GroupShuffleSplit,
    ParameterGrid,
)
from xgboost import XGBRegressor  # noqa: E402

DEFAULT_DATA = REPO_ROOT / "data" / "processed" / "ai4i_clean.parquet"
DEFAULT_REPORTS = REPO_ROOT / "ml" / "reports"
RUL_FILE = "model_rul.joblib"

RANDOM_STATE = 42
TEST_SIZE = 0.2
CV_FOLDS = 5
N_JOBS = 2  # small data: more threads only add overhead (XGBoost: 17 s per fit at -1)
TARGET = "rul_min"
SEGMENT = "segment"
WEAR = "tool_wear_min"

SEGMENT_RULE = (
    "tool segments from the row order of the cleaned data (= UDI order): a row "
    "whose tool wear is lower than the previous row's starts a new segment; the "
    "last segment is censored and excluded"
)
TARGET_RULE = (
    "rul_min = tool wear at the last row of the row's segment - current tool wear"
)
SPLIT_RULE = (
    "GroupShuffleSplit(test_size=0.2, random_state=42) by tool segment; "
    "GroupKFold(5) by tool segment on the training part"
)
SELECTION_RULE = (
    "lowest mean cross-validated MAE over the GroupKFold folds of the training "
    "segments (the grid is searched on the same folds, so the CV figure of the "
    "learned models is slightly optimistic); the test hold-out is only reported"
)

GRIDS: dict[str, dict[str, list[Any]]] = {
    "random_forest": {
        "n_estimators": [100],
        "max_depth": [6, 10],
        "min_samples_leaf": [5, 20],
    },
    "xgboost": {
        "n_estimators": [100, 200],
        "max_depth": [2, 3, 4],
        "learning_rate": [0.05],
    },
}
QUICK_GRIDS: dict[str, dict[str, list[Any]]] = {
    "random_forest": {"n_estimators": [20], "max_depth": [4], "min_samples_leaf": [10]},
    "xgboost": {"n_estimators": [20], "max_depth": [2], "learning_rate": [0.1]},
}


def add_segments(df: pd.DataFrame) -> pd.DataFrame:
    """Add ``segment`` (tool id, 0-based) and ``rul_min``; mark the censored one.

    ``df`` must be in the original row (UDI) order. Returns a copy with the
    columns ``segment``, ``segment_end_wear_min``, ``rul_min`` and ``censored``
    (True for the rows of the last segment).
    """
    out = df.copy()
    wear = out[WEAR].to_numpy(dtype=float)
    reset = np.r_[False, wear[1:] < wear[:-1]]
    out[SEGMENT] = np.cumsum(reset)
    out["segment_end_wear_min"] = out.groupby(SEGMENT)[WEAR].transform("last")
    out[TARGET] = out["segment_end_wear_min"] - out[WEAR]
    out["censored"] = out[SEGMENT] == out[SEGMENT].max()
    return out


def feature_columns() -> list[str]:
    """The RUL feature list: the shared features, never a label or the segment."""
    cols = list(FEATURES)
    forbidden = {*LEAKAGE_COLUMNS, SEGMENT, TARGET, "segment_end_wear_min"}
    bad = forbidden & set(cols)
    if bad:
        raise ValueError(f"leaking columns among the RUL features: {sorted(bad)}")
    return cols


def rule_predict(wear: np.ndarray, limit: float = TOOL_LIFE_LIMIT_MIN) -> np.ndarray:
    """``max(0, limit - wear)``: the rule-based remaining life."""
    return np.clip(limit - np.asarray(wear, dtype=float), 0.0, None)


def typical_end_wear(df: pd.DataFrame) -> float:
    """Median wear at the end of the (uncensored) segments of ``df``."""
    ends = df.groupby(SEGMENT)["segment_end_wear_min"].first()
    return float(ends.median())


def _scores(y: np.ndarray, pred: np.ndarray) -> dict[str, float]:
    err = np.asarray(pred, dtype=float) - np.asarray(y, dtype=float)
    return {
        "mae": float(np.mean(np.abs(err))),
        "rmse": float(np.sqrt(np.mean(err**2))),
    }


def _round(d: dict[str, float]) -> dict[str, float]:
    return {k: round(v, DECIMALS) for k, v in d.items()}


def _cv_summary(folds: list[dict[str, float]]) -> dict[str, float]:
    mae = np.array([f["mae"] for f in folds])
    rmse = np.array([f["rmse"] for f in folds])
    return _round(
        {
            "mae_mean": float(mae.mean()),
            "mae_std": float(mae.std(ddof=0)),
            "rmse_mean": float(rmse.mean()),
            "rmse_std": float(rmse.std(ddof=0)),
        }
    )


def make_model(name: str, params: dict[str, Any]) -> BaseEstimator:
    if name == "random_forest":
        return RandomForestRegressor(**params, random_state=RANDOM_STATE, n_jobs=N_JOBS)
    if name == "xgboost":
        return XGBRegressor(**params, random_state=RANDOM_STATE, n_jobs=N_JOBS)
    raise ValueError(f"unknown model {name}")


def _predict(model: Any, x: pd.DataFrame) -> np.ndarray:
    return np.asarray(remaining_tool_life(model, x))


def cv_folds(train: pd.DataFrame) -> list[tuple[np.ndarray, np.ndarray]]:
    return list(GroupKFold(n_splits=CV_FOLDS).split(train, groups=train[SEGMENT]))


def evaluate_baselines(
    train: pd.DataFrame, test: pd.DataFrame, folds: list[tuple[np.ndarray, np.ndarray]]
) -> dict[str, dict[str, Any]]:
    """CV and test scores of the baselines, each fitted on the training part only."""

    def run(fit_predict: Any, description: str) -> dict[str, Any]:
        cv = []
        for tr, va in folds:
            a, b = train.iloc[tr], train.iloc[va]
            cv.append(_scores(b[TARGET], fit_predict(a, b)))
        return {
            "description": description,
            "cv": _cv_summary(cv),
            "test": _round(_scores(test[TARGET], fit_predict(train, test))),
        }

    def dummy(a: pd.DataFrame, b: pd.DataFrame) -> np.ndarray:
        m = DummyRegressor(strategy="median").fit(a[[WEAR]], a[TARGET])
        return m.predict(b[[WEAR]])

    def typical(a: pd.DataFrame, b: pd.DataFrame) -> np.ndarray:
        return rule_predict(b[WEAR].to_numpy(), typical_end_wear(a))

    return {
        "dummy_median": run(dummy, "DummyRegressor(strategy='median')"),
        "rule_limit": run(
            lambda a, b: rule_predict(b[WEAR].to_numpy()),
            f"max(0, {TOOL_LIFE_LIMIT_MIN} - tool wear), the rule-based tool life "
            "(TOOL_LIFE_LIMIT_MIN)",
        ),
        "typical_replacement": run(
            typical,
            "max(0, median end-of-segment wear of the training segments - tool wear)",
        ),
    }


def search_model(
    name: str,
    grid: dict[str, list[Any]],
    train: pd.DataFrame,
    folds: list[tuple[np.ndarray, np.ndarray]],
    features: list[str],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Grid search by CV MAE; returns (report entry, best params)."""
    x = build_features(train)[features]
    y = train[TARGET]
    best: tuple[float, dict[str, Any], list[dict[str, float]]] | None = None
    for params in ParameterGrid(grid):
        scores = []
        for tr, va in folds:
            m = make_model(name, params).fit(x.iloc[tr], y.iloc[tr])
            scores.append(_scores(y.iloc[va], _predict(m, x.iloc[va])))
        mae = float(np.mean([s["mae"] for s in scores]))
        if best is None or mae < best[0]:  # ties: first in grid order
            best = (mae, params, scores)
    assert best is not None
    entry = {
        "description": f"{name}, grid searched",
        "params": best[1],
        "cv": _cv_summary(best[2]),
    }
    return entry, best[1]


def conclusion(models: dict[str, Any], winner: str) -> str:
    """A factual comparison of the winner with the two rule baselines."""
    w, t, r = (models[k] for k in (winner, "typical_replacement", "rule_limit"))

    def vs(base: dict[str, Any]) -> str:
        cv, test = w["cv"]["mae_mean"], w["test"]["mae"]
        verdict = "lower than" if cv < base["cv"]["mae_mean"] else "not lower than"
        return (
            f"CV MAE {cv:.1f} vs {base['cv']['mae_mean']:.1f} min "
            f"({verdict} the baseline), test MAE {test:.1f} vs "
            f"{base['test']['mae']:.1f} min"
        )

    return (
        f"Winner {winner} by CV MAE. Against the typical-replacement baseline: "
        f"{vs(t)}. Against the rule max(0, {TOOL_LIFE_LIMIT_MIN} - wear): {vs(r)}."
    )


def train_rul(
    df: pd.DataFrame, quick: bool = False
) -> tuple[dict[str, Any], BaseEstimator]:
    """Compare the models; return (the ``rul`` metrics section, fitted winner)."""
    seg = add_segments(df)
    data = seg.loc[~seg["censored"]].reset_index(drop=True)
    features = feature_columns()
    groups = data[SEGMENT]
    idx_train, idx_test = next(
        GroupShuffleSplit(
            n_splits=1, test_size=TEST_SIZE, random_state=RANDOM_STATE
        ).split(data, groups=groups)
    )
    train, test = data.iloc[idx_train].reset_index(drop=True), data.iloc[idx_test]
    test = test.reset_index(drop=True)
    folds = cv_folds(train)

    models = evaluate_baselines(train, test, folds)
    best_params: dict[str, dict[str, Any]] = {}
    for name, grid in (QUICK_GRIDS if quick else GRIDS).items():
        entry, best_params[name] = search_model(name, grid, train, folds, features)
        models[name] = entry
    learned = list(best_params)
    winner = min(learned, key=lambda n: models[n]["cv"]["mae_mean"])

    x_train, x_test = build_features(train)[features], build_features(test)[features]
    fitted: dict[str, BaseEstimator] = {}
    for name in learned:
        fitted[name] = clone(make_model(name, best_params[name])).fit(
            x_train, train[TARGET]
        )
        models[name]["test"] = _round(
            _scores(test[TARGET], _predict(fitted[name], x_test))
        )

    ends = data.groupby(SEGMENT)["segment_end_wear_min"].first()
    section = {
        "target": TARGET_RULE,
        "segments": SEGMENT_RULE,
        "split": SPLIT_RULE,
        "selection_rule": SELECTION_RULE,
        "unit": "min of tool use",
        "features": features,
        "random_state": RANDOM_STATE,
        "data": {
            "rows_total": len(seg),
            "segments_total": int(seg[SEGMENT].nunique()),
            "censored_segments_excluded": 1,
            "censored_rows_excluded": int(seg["censored"].sum()),
            "rows_used": len(data),
            "segments_used": int(ends.size),
            "train_rows": len(train),
            "train_segments": int(train[SEGMENT].nunique()),
            "test_rows": len(test),
            "test_segments": int(test[SEGMENT].nunique()),
            "end_wear_median_min": round(float(ends.median()), DECIMALS),
            "end_wear_q1_min": round(float(ends.quantile(0.25)), DECIMALS),
            "end_wear_q3_min": round(float(ends.quantile(0.75)), DECIMALS),
            "end_wear_max_min": round(float(ends.max()), DECIMALS),
        },
        "models": models,
        "winner": {"name": winner, "params": best_params[winner]},
        "conclusion": conclusion(models, winner),
    }
    return _plain(section), fitted[winner]


def _plain(obj: Any) -> Any:
    """JSON-safe copy (numpy scalars -> Python)."""
    if isinstance(obj, dict):
        return {str(k): _plain(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [_plain(v) for v in obj]
    if isinstance(obj, np.generic):
        return obj.item()
    return obj


def _dump_json(obj: dict[str, Any]) -> str:
    # same formatting as train.py / export.py
    return json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def write_metrics(reports_dir: Path, section: dict[str, Any]) -> None:
    """Add or replace the ``rul`` key of metrics.json; the other keys are kept."""
    path = reports_dir / "metrics.json"
    metrics = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    metrics["rul"] = section
    reports_dir.mkdir(parents=True, exist_ok=True)
    path.write_text(_dump_json(metrics), encoding="utf-8", newline="\n")


def export_rul(
    model: BaseEstimator,
    section: dict[str, Any],
    artifacts_dir: Path,
    trained_at: datetime,
) -> dict[str, Any]:
    """Write model_rul.joblib and register it in metadata.json (other keys kept)."""
    meta_path = artifacts_dir / METADATA_FILE
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    names = list(getattr(model, "feature_names_in_", section["features"]))
    if names != section["features"]:
        raise ValueError("model features differ from the metrics features")
    buf = io.BytesIO()
    joblib.dump(model, buf, compress=3)
    blob = buf.getvalue()
    name = section["winner"]["name"]
    w = section["models"][name]
    meta["rul"] = {
        "algorithm": type(model).__name__,
        "features": section["features"],
        "target": section["target"],
        "trained_at": trained_at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "sklearn_version": sklearn.__version__,
        "xgboost_version": xgboost.__version__,
        "metrics": {
            "mae_min": w["test"]["mae"],
            "rmse_min": w["test"]["rmse"],
            "cv_mae_min": w["cv"]["mae_mean"],
        },
    }
    meta["files"] = {**meta.get("files", {}), RUL_FILE: len(blob)}
    text = _dump_json(meta)
    total = sum(meta["files"].values()) + len(text.encode("utf-8"))
    if total > MAX_ARTIFACT_BYTES:
        raise ValueError(f"artifacts are {total} bytes, over {MAX_ARTIFACT_BYTES}")
    (artifacts_dir / RUL_FILE).write_bytes(blob)
    meta_path.write_text(text, encoding="utf-8", newline="\n")
    return meta


def format_table(section: dict[str, Any]) -> str:
    lines = [
        f"{'model':<22}{'CV MAE':>14}{'CV RMSE':>14}{'test MAE':>11}{'test RMSE':>11}"
    ]
    for name, m in section["models"].items():
        cv, t = m["cv"], m["test"]
        lines.append(
            f"{name:<22}{cv['mae_mean']:>8.2f}+-{cv['mae_std']:<4.2f}"
            f"{cv['rmse_mean']:>8.2f}+-{cv['rmse_std']:<4.2f}"
            f"{t['mae']:>11.2f}{t['rmse']:>11.2f}"
        )
    lines.append(f"winner: {section['winner']['name']}")
    lines.append(section["conclusion"])
    return "\n".join(lines)


def run(
    data_path: Path,
    reports_dir: Path,
    artifacts_dir: Path | None = None,
    quick: bool = False,
) -> dict[str, Any]:
    if not data_path.exists():
        raise FileNotFoundError(
            f"{data_path} not found. Run `python ml/src/clean.py` first."
        )
    df = pd.read_parquet(data_path)
    section, model = train_rul(df, quick=quick)
    write_metrics(reports_dir, section)
    if artifacts_dir is not None:
        export_rul(model, section, artifacts_dir, datetime.now(UTC))
    return section


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=DEFAULT_DATA)
    p.add_argument("--reports-dir", type=Path, default=DEFAULT_REPORTS)
    p.add_argument(
        "--artifacts-dir",
        type=Path,
        default=None,
        help="export model_rul.joblib and register it in metadata.json here "
        "(needs the metadata.json written by train.py)",
    )
    p.add_argument("--quick", action="store_true", help="tiny grids (tests)")
    a = p.parse_args()
    t0 = time.time()
    try:
        s = run(a.data, a.reports_dir, a.artifacts_dir, a.quick)
    except FileNotFoundError as e:
        sys.exit(str(e))
    print(format_table(s))
    print(f"done in {time.time() - t0:.0f}s -> {a.reports_dir}")


if __name__ == "__main__":
    main()
