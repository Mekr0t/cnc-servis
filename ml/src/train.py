"""Train and compare Random Forest vs. XGBoost (SPEC sections 4.3 and 4.4).

data/processed/ai4i_clean.parquet -> ml/reports/metrics.json,
ml/reports/oof_probabilities.parquet, ml/reports/figures/04_*.png, 05_*.png

Writes nothing to ml/artifacts/ (export is a separate step). The threshold used
here is 0.5 and provisional; the cost-based threshold is chosen later from the
saved out-of-fold probabilities.
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "backend"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import sklearn  # noqa: E402
import xgboost  # noqa: E402
from app.ml.features import (  # noqa: E402
    FEATURES_DERIVED,
    FEATURES_RAW,
    LEAKAGE_COLUMNS,
    build_features,
)
from evaluate import (  # noqa: E402
    DECIMALS,
    binary_metrics,
    plot_confusion_matrices,
    plot_pr_curves,
    pr_curve_points,
    recall_per_mode,
)
from sklearn.base import BaseEstimator  # noqa: E402
from sklearn.dummy import DummyClassifier  # noqa: E402
from sklearn.ensemble import RandomForestClassifier  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.model_selection import (  # noqa: E402
    GridSearchCV,
    StratifiedKFold,
    cross_val_predict,
    train_test_split,
)
from sklearn.pipeline import make_pipeline  # noqa: E402
from sklearn.preprocessing import StandardScaler  # noqa: E402
from xgboost import XGBClassifier  # noqa: E402

DEFAULT_DATA = REPO_ROOT / "data" / "processed" / "ai4i_clean.parquet"
DEFAULT_REPORTS = REPO_ROOT / "ml" / "reports"
DEFAULT_FIGURES = DEFAULT_REPORTS / "figures"

RANDOM_STATE = 42
TEST_SIZE = 0.2
THRESHOLD = 0.5
SCORING = "average_precision"
SELECTION_RULE = (
    "highest cross-validated PR-AUC (out-of-fold probabilities on the training "
    "set), F1 at threshold 0.5 as tie-breaker; accuracy is never used"
)
THRESHOLD_NOTE = "threshold 0.5, provisional; cost-based threshold in AI-05"
FEATURE_SETS: dict[str, list[str]] = {
    "raw": list(FEATURES_RAW),
    "raw_derived": [*FEATURES_RAW, *FEATURES_DERIVED],
}
LABEL_COLUMNS: list[str] = LEAKAGE_COLUMNS
ALGORITHMS: list[str] = ["logreg", "random_forest", "xgboost"]

# Small grids. RF depth/trees are bounded so the exported model stays < 20 MB.
GRIDS: dict[str, dict[str, list[Any]]] = {
    "logreg": {"logisticregression__C": [0.1, 1.0, 10.0]},
    "random_forest": {
        "n_estimators": [100, 200],
        "max_depth": [8, 12],
        "min_samples_leaf": [1, 3],
    },
    "xgboost": {
        "n_estimators": [100, 200],
        "max_depth": [3, 5],
        "learning_rate": [0.05, 0.1],
    },
}
QUICK_GRIDS: dict[str, dict[str, list[Any]]] = {
    "logreg": {"logisticregression__C": [1.0]},
    "random_forest": {"n_estimators": [30], "max_depth": [6]},
    "xgboost": {"n_estimators": [30], "max_depth": [3]},
}


def make_estimator(
    algorithm: str, scale_pos_weight: float, n_jobs: int
) -> BaseEstimator:
    if algorithm == "logreg":
        return make_pipeline(
            StandardScaler(),
            LogisticRegression(
                class_weight="balanced", max_iter=2000, random_state=RANDOM_STATE
            ),
        )
    if algorithm == "random_forest":
        return RandomForestClassifier(
            class_weight="balanced_subsample",
            random_state=RANDOM_STATE,
            n_jobs=n_jobs,
        )
    if algorithm == "xgboost":
        return XGBClassifier(
            scale_pos_weight=scale_pos_weight,
            eval_metric="aucpr",
            tree_method="hist",
            random_state=RANDOM_STATE,
            n_jobs=n_jobs,
        )
    raise ValueError(f"unknown algorithm: {algorithm}")


def _plain(obj: Any) -> Any:
    """Convert numpy scalars to Python and round floats (deterministic JSON)."""
    if isinstance(obj, dict):
        return {str(k): _plain(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [_plain(v) for v in obj]
    if isinstance(obj, np.generic):
        obj = obj.item()
    if isinstance(obj, float):
        return round(obj, DECIMALS)
    return obj


def _strip_params(params: dict[str, Any]) -> dict[str, Any]:
    return {k.split("__")[-1]: v for k, v in params.items()}


def compare(
    df: pd.DataFrame, quick: bool = False
) -> tuple[dict[str, Any], pd.DataFrame, dict[str, Any]]:
    """Run the whole comparison. Returns (metrics, OOF frame, figure inputs)."""
    n_splits = 3 if quick else 5
    # Quick runs (used by the reproducibility test) fit the estimators on one
    # thread: with several threads the forest sums per-tree probabilities in a
    # nondeterministic order, so the last float bits, and therefore PR-curve
    # points and comparisons, can differ between runs. The full run keeps -1.
    n_jobs = 1 if quick else -1
    grids = QUICK_GRIDS if quick else GRIDS

    feats_all = build_features(df)
    y = df["failure"].astype(int)
    leaked = set(feats_all.columns) & set(LEAKAGE_COLUMNS)
    assert not leaked, f"leakage columns in features: {leaked}"

    idx_train, idx_test = train_test_split(
        df.index, test_size=TEST_SIZE, stratify=y, random_state=RANDOM_STATE
    )
    y_train, y_test = y.loc[idx_train], y.loc[idx_test]
    labels_test = df.loc[idx_test, LABEL_COLUMNS]
    pos = int(y_train.sum())
    scale_pos_weight = (len(y_train) - pos) / pos

    cv = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=RANDOM_STATE)

    plan: list[tuple[str, str]] = [("dummy", "raw")]
    plan += [(a, fs) for a in ALGORITHMS for fs in FEATURE_SETS]

    candidates: list[dict[str, Any]] = []
    oof = pd.DataFrame({"row_index": idx_train.to_numpy(), "y": y_train.to_numpy()})
    test_curves: dict[str, Any] = {}
    test_cms: dict[str, Any] = {}

    for algorithm, fs in plan:
        name = "dummy" if algorithm == "dummy" else f"{algorithm}_{fs}"
        cols = FEATURE_SETS[fs]
        x_train, x_test = feats_all.loc[idx_train, cols], feats_all.loc[idx_test, cols]

        if algorithm == "dummy":
            est: BaseEstimator = DummyClassifier(strategy="most_frequent")
            best_params: dict[str, Any] = {}
        else:
            base = make_estimator(algorithm, scale_pos_weight, n_jobs=n_jobs)
            grid = GridSearchCV(
                base,
                grids[algorithm],
                scoring=SCORING,
                cv=cv,
                n_jobs=1,
                refit=False,
            )
            grid.fit(x_train, y_train)
            best_params = grid.best_params_
            est = base.set_params(**best_params)

        oof_proba = cross_val_predict(
            est, x_train, y_train, cv=cv, method="predict_proba"
        )[:, 1]
        oof[f"proba_{name}"] = oof_proba

        est.fit(x_train, y_train)
        test_proba = est.predict_proba(x_test)[:, 1]
        test = binary_metrics(y_test, test_proba, THRESHOLD)
        test["recall_per_mode"] = recall_per_mode(
            labels_test, (test_proba >= THRESHOLD).astype(int)
        )
        test["note"] = THRESHOLD_NOTE
        curve = pr_curve_points(y_test, test_proba)

        candidates.append(
            {
                "name": name,
                "algorithm": algorithm,
                "feature_set": fs,
                "features": cols,
                "best_params": _strip_params(best_params),
                "cv": binary_metrics(y_train, oof_proba, THRESHOLD),
                "test": test,
                "pr_curve": curve,
            }
        )
        if algorithm != "dummy":
            test_curves[name] = curve
            test_cms[name] = test["confusion"]

    contenders = [c for c in candidates if c["algorithm"] != "dummy"]
    best = max(contenders, key=lambda c: (c["cv"]["pr_auc"], c["cv"]["f1"]))
    dummy = next(c for c in candidates if c["algorithm"] == "dummy")

    metrics: dict[str, Any] = {
        "random_state": RANDOM_STATE,
        "dataset": {
            "rows": len(df),
            "positives": int(y.sum()),
            "train_rows": len(idx_train),
            "test_rows": len(idx_test),
        },
        "cv": {"n_splits": n_splits, "scoring": SCORING},
        "threshold_note": THRESHOLD_NOTE,
        "candidates": candidates,
        "dummy": {"cv": dummy["cv"], "test": dummy["test"]},
        "winner": {"name": best["name"], "selection_rule": SELECTION_RULE},
    }
    figs = {
        "curves": test_curves,
        "confusions": test_cms,
        "baseline": float(y_test.mean()),
    }
    return _plain(metrics), oof, figs


def versions() -> dict[str, str]:
    return {
        "python": platform.python_version(),
        "sklearn": sklearn.__version__,
        "xgboost": xgboost.__version__,
        "numpy": np.__version__,
        "pandas": pd.__version__,
    }


def format_table(metrics: dict[str, Any]) -> str:
    head = (
        f"{'candidate':<26}{'split':<6}{'PR-AUC':>8}{'F1':>8}"
        f"{'Recall':>8}{'Prec':>8}{'Acc':>8}"
    )
    lines = [head, "-" * len(head)]
    for c in metrics["candidates"]:
        for split in ("cv", "test"):
            m = c[split]
            lines.append(
                f"{c['name']:<26}{split:<6}{m['pr_auc']:>8.4f}{m['f1']:>8.4f}"
                f"{m['recall']:>8.4f}{m['precision']:>8.4f}{m['accuracy']:>8.4f}"
            )
    w = metrics["winner"]
    lines.append(f"winner: {w['name']} ({w['selection_rule']})")
    lines.append(f"metrics at {THRESHOLD_NOTE}")
    return "\n".join(lines)


def run(
    data_path: Path, reports_dir: Path, figures_dir: Path, quick: bool = False
) -> dict[str, Any]:
    if not data_path.exists():
        raise FileNotFoundError(
            f"{data_path} not found. Run `python ml/src/clean.py` first."
        )
    df = pd.read_parquet(data_path)
    metrics, oof, figs = compare(df, quick=quick)
    metrics = {
        "generated_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "versions": versions(),
        **metrics,
    }

    reports_dir.mkdir(parents=True, exist_ok=True)
    (reports_dir / "metrics.json").write_text(
        json.dumps(metrics, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    oof.to_parquet(
        reports_dir / "oof_probabilities.parquet", engine="pyarrow", index=False
    )
    plot_pr_curves(figs["curves"], figs["baseline"], figures_dir / "04_pr_curves.png")
    plot_confusion_matrices(
        figs["confusions"], figures_dir / "05_confusion_matrices.png"
    )
    return metrics


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=DEFAULT_DATA)
    p.add_argument("--reports-dir", type=Path, default=DEFAULT_REPORTS)
    p.add_argument("--figures-dir", type=Path, default=DEFAULT_FIGURES)
    p.add_argument("--quick", action="store_true", help="tiny grid, 3 folds (tests)")
    a = p.parse_args()
    t0 = time.time()
    try:
        m = run(a.data, a.reports_dir, a.figures_dir, a.quick)
    except FileNotFoundError as e:
        sys.exit(str(e))
    print(format_table(m))
    print(f"done in {time.time() - t0:.0f}s -> {a.reports_dir}")


if __name__ == "__main__":
    main()
