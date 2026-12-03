"""Train and compare Random Forest vs. XGBoost (SPEC sections 4.3 and 4.4).

data/processed/ai4i_clean.parquet -> ml/reports/metrics.json,
ml/reports/oof_probabilities.parquet, ml/reports/figures/04_*.png, 05_*.png

Writes nothing to ml/artifacts/ unless --artifacts-dir is given (opt-in
export, export.py). The algorithm
comparison is made at threshold 0.5. For the winner, probability calibration
(isotonic, kept only if it lowers the out-of-fold Brier score) and the
cost-based decision threshold (threshold.py) are chosen on out-of-fold
probabilities of the training set; the test set is only used for reporting.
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
    plot_calibration,
    plot_confusion_matrices,
    plot_cost_vs_threshold,
    plot_pr_curves,
    pr_curve_points,
    recall_per_mode,
)
from export import export_artifacts  # noqa: E402
from sklearn.base import BaseEstimator, clone  # noqa: E402
from sklearn.calibration import CalibratedClassifierCV  # noqa: E402
from sklearn.dummy import DummyClassifier  # noqa: E402
from sklearn.ensemble import RandomForestClassifier  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.metrics import brier_score_loss  # noqa: E402
from sklearn.model_selection import (  # noqa: E402
    GridSearchCV,
    StratifiedKFold,
    cross_val_predict,
    train_test_split,
)
from sklearn.pipeline import make_pipeline  # noqa: E402
from sklearn.preprocessing import StandardScaler  # noqa: E402
from threshold import (  # noqa: E402
    C_FN_EUR,
    C_FP_EUR,
    THRESHOLD_GRID,
    cost_curve,
    expected_cost,
    select_threshold,
    theoretical_threshold,
)
from train_modes import train_modes  # noqa: E402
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
THRESHOLD_NOTE = (
    "algorithm comparison at threshold 0.5; the deployed threshold is the "
    "cost-based one in the top-level 'threshold' key"
)
CALIBRATION_RULE = (
    "use isotonic calibration (CalibratedClassifierCV, same CV splitter) iff its "
    "out-of-fold Brier score on the training set is strictly lower than the "
    "uncalibrated one"
)
THRESHOLD_SELECTED_ON = (
    "out-of-fold probabilities of the chosen variant on the training set; "
    f"minimum of FN*{C_FN_EUR:g} + FP*{C_FP_EUR:g} EUR over the grid "
    "0.01..0.99 (step 0.01); predicted positive = proba >= threshold"
)
THRESHOLD_TIE_BREAK = (
    "ties in expected cost go to the largest threshold (fewer false alarms)"
)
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


def choose_threshold(
    est: BaseEstimator,
    x_train: pd.DataFrame,
    y_train: pd.Series,
    x_test: pd.DataFrame,
    y_test: pd.Series,
    labels_test: pd.DataFrame,
    oof_proba: np.ndarray,
    test_proba: np.ndarray,
    cv: StratifiedKFold,
    n_splits: int,
) -> tuple[dict[str, Any], np.ndarray, dict[str, Any], BaseEstimator]:
    """Calibration decision and cost-based threshold for the winner.

    Everything is decided on out-of-fold probabilities of the training set; the
    test set is only evaluated afterwards. Returns (metrics block, calibrated
    OOF probabilities, figure inputs, final model). The final model is the
    fitted calibrated variant if calibration was chosen, else ``est``.
    """
    calibrated = CalibratedClassifierCV(
        clone(est),
        method="isotonic",
        cv=StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=RANDOM_STATE),
    )
    cal_oof = cross_val_predict(
        calibrated, x_train, y_train, cv=cv, method="predict_proba"
    )[:, 1]
    brier_oof_raw = float(brier_score_loss(y_train, oof_proba))
    brier_oof_cal = float(brier_score_loss(y_train, cal_oof))

    # Both variants are fitted on the full training set for the test report.
    calibrated.fit(x_train, y_train)
    cal_test = calibrated.predict_proba(x_test)[:, 1]
    brier_test_raw = float(brier_score_loss(y_test, test_proba))
    brier_test_cal = float(brier_score_loss(y_test, cal_test))

    use_cal = brier_oof_cal < brier_oof_raw
    chosen_oof = cal_oof if use_cal else oof_proba
    chosen_test = cal_test if use_cal else test_proba

    thr = select_threshold(y_train, chosen_oof, C_FN_EUR, C_FP_EUR, THRESHOLD_GRID)
    theo = theoretical_threshold(C_FN_EUR, C_FP_EUR)
    curve = cost_curve(y_train, chosen_oof, C_FN_EUR, C_FP_EUR, THRESHOLD_GRID)

    test = binary_metrics(y_test, chosen_test, thr)
    test["recall_per_mode"] = recall_per_mode(
        labels_test, (chosen_test >= thr).astype(int)
    )
    test["expected_cost_eur"] = expected_cost(y_test, chosen_test, thr)
    test["expected_cost_eur_at_0_5"] = expected_cost(y_test, chosen_test, THRESHOLD)
    test["expected_cost_eur_never_alarm"] = float(y_test.sum()) * C_FN_EUR

    block = {
        "value": thr,
        "c_fn_eur": C_FN_EUR,
        "c_fp_eur": C_FP_EUR,
        "theoretical": theo,
        "selected_on": THRESHOLD_SELECTED_ON,
        "tie_break": THRESHOLD_TIE_BREAK,
        "calibration": "isotonic" if use_cal else "none",
        "calibration_rule": CALIBRATION_RULE,
        "brier": {
            "oof_uncalibrated": brier_oof_raw,
            "oof_calibrated": brier_oof_cal,
            "test_uncalibrated": brier_test_raw,
            "test_calibrated": brier_test_cal,
        },
        "expected_cost_eur": {
            "at_threshold": expected_cost(y_train, chosen_oof, thr),
            "at_0_5": expected_cost(y_train, chosen_oof, THRESHOLD),
            "never_alarm": float(y_train.sum()) * C_FN_EUR,
        },
        "curve": curve,
        "test": test,
    }
    figs = {
        "cost_curve": curve,
        "cost_markers": {
            "chosen": thr,
            "threshold 0.5": THRESHOLD,
            "theoretical": theo,
        },
        "calibration": {
            "y": y_train.to_numpy(),
            "uncalibrated": oof_proba,
            "calibrated": cal_oof,
        },
    }
    return block, cal_oof, figs, (calibrated if use_cal else est)


def split_indices(df: pd.DataFrame) -> tuple[pd.Index, pd.Index]:
    """The one stratified 80/20 split, shared by the binary and the mode model."""
    idx_train, idx_test = train_test_split(
        df.index,
        test_size=TEST_SIZE,
        stratify=df["failure"].astype(int),
        random_state=RANDOM_STATE,
    )
    return idx_train, idx_test


RANGE_COLUMNS: list[str] = [
    "air_temp_k",
    "process_temp_k",
    "rotational_speed_rpm",
    "torque_nm",
    "tool_wear_min",
]


def input_ranges(df: pd.DataFrame, idx_train: pd.Index) -> dict[str, Any]:
    """Min/max of the raw numeric inputs over the training rows (K, rpm, Nm, min).

    The frontend bounds the what-if sliders to this range (SPEC section 4.5).
    """
    train = df.loc[idx_train]
    return {
        "split": "train",
        "columns": {
            c: {"min": train[c].min(), "max": train[c].max()} for c in RANGE_COLUMNS
        },
    }


def compare(
    df: pd.DataFrame, quick: bool = False
) -> tuple[dict[str, Any], pd.DataFrame, dict[str, Any], BaseEstimator]:
    """Run the whole comparison.

    Returns (metrics, OOF frame, figure inputs, final binary model fitted on
    the training split).
    """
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

    idx_train, idx_test = split_indices(df)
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
    fitted: dict[str, dict[str, Any]] = {}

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
        fitted[name] = {"est": est, "cols": cols, "test_proba": test_proba}
        if algorithm != "dummy":
            test_curves[name] = curve
            test_cms[name] = test["confusion"]

    contenders = [c for c in candidates if c["algorithm"] != "dummy"]
    best = max(contenders, key=lambda c: (c["cv"]["pr_auc"], c["cv"]["f1"]))
    dummy = next(c for c in candidates if c["algorithm"] == "dummy")

    win = fitted[best["name"]]
    wcols = win["cols"]
    thr_block, cal_oof, thr_figs, final_model = choose_threshold(
        win["est"],
        feats_all.loc[idx_train, wcols],
        y_train,
        feats_all.loc[idx_test, wcols],
        y_test,
        labels_test,
        oof[f"proba_{best['name']}"].to_numpy(),
        win["test_proba"],
        cv,
        n_splits,
    )
    oof[f"proba_{best['name']}_calibrated"] = cal_oof

    metrics: dict[str, Any] = {
        "random_state": RANDOM_STATE,
        "dataset": {
            "rows": len(df),
            "positives": int(y.sum()),
            "train_rows": len(idx_train),
            "test_rows": len(idx_test),
        },
        "input_ranges": input_ranges(df, idx_train),
        "cv": {"n_splits": n_splits, "scoring": SCORING},
        "threshold_note": THRESHOLD_NOTE,
        "candidates": candidates,
        "dummy": {"cv": dummy["cv"], "test": dummy["test"]},
        "winner": {"name": best["name"], "selection_rule": SELECTION_RULE},
        "threshold": thr_block,
    }
    figs = {
        "curves": test_curves,
        "confusions": test_cms,
        "baseline": float(y_test.mean()),
        **thr_figs,
    }
    return _plain(metrics), oof, figs, final_model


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
    lines.append(THRESHOLD_NOTE)
    t = metrics["threshold"]
    lines.append(
        f"deployed threshold {t['value']:.2f} (theoretical {t['theoretical']:.4f}), "
        f"calibration: {t['calibration']}, "
        f"OOF cost {t['expected_cost_eur']['at_threshold']:.0f} EUR "
        f"(at 0.5: {t['expected_cost_eur']['at_0_5']:.0f}, "
        f"never alarm: {t['expected_cost_eur']['never_alarm']:.0f})"
    )
    return "\n".join(lines)


def run(
    data_path: Path,
    reports_dir: Path,
    figures_dir: Path,
    quick: bool = False,
    artifacts_dir: Path | None = None,
) -> dict[str, Any]:
    if not data_path.exists():
        raise FileNotFoundError(
            f"{data_path} not found. Run `python ml/src/clean.py` first."
        )
    df = pd.read_parquet(data_path)
    metrics, oof, figs, binary_model = compare(df, quick=quick)
    idx_train, idx_test = split_indices(df)
    modes_block, modes_model = train_modes(
        df, idx_train, idx_test, figures_dir, quick=quick
    )
    metrics["modes"] = _plain(modes_block)
    now = datetime.now(UTC)
    metrics = {
        "generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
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
    plot_cost_vs_threshold(
        figs["cost_curve"],
        figs["cost_markers"],
        figures_dir / "06_cost_vs_threshold.png",
    )
    cal = figs["calibration"]
    plot_calibration(
        cal["y"],
        {"uncalibrated": cal["uncalibrated"], "isotonic": cal["calibrated"]},
        figures_dir / "07_calibration.png",
    )
    if artifacts_dir is not None:
        export_artifacts(binary_model, modes_model, metrics, artifacts_dir, now)
    return metrics


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=DEFAULT_DATA)
    p.add_argument("--reports-dir", type=Path, default=DEFAULT_REPORTS)
    p.add_argument("--figures-dir", type=Path, default=DEFAULT_FIGURES)
    p.add_argument(
        "--artifacts-dir",
        type=Path,
        default=None,
        help="export model_*.joblib + metadata.json here (default: no export; "
        "ml/artifacts/current is written only by the trainer container)",
    )
    p.add_argument("--quick", action="store_true", help="tiny grid, 3 folds (tests)")
    a = p.parse_args()
    t0 = time.time()
    try:
        m = run(a.data, a.reports_dir, a.figures_dir, a.quick, a.artifacts_dir)
    except FileNotFoundError as e:
        sys.exit(str(e))
    print(format_table(m))
    print(f"done in {time.time() - t0:.0f}s -> {a.reports_dir}")


if __name__ == "__main__":
    main()
