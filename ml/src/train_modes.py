"""Failure-mode model for the prescriptive engine (SPEC sections 4.1 and 4.3).

A multi-label Random Forest (native multi-output) for TWF, HDF, PWF and OSF
(RNF is not modelled). The outputs are unconditional probabilities
P(mode m fails | reading): all non-failure rows stay in the training data
because the engine multiplies p_m by the failure cost (risk_m = p_m * C_fail(m)).
Only training rows with failure == 1 and no mode set are dropped (their mode
is unknown). The test rows are the same as for the binary model (the split is
made once, in ``train.split_indices``).

Hyper-parameters are selected by macro average precision over the four modes on
out-of-fold probabilities of the training set; the test set is only reported.
Probabilities come from ``app.ml.inference.mode_probabilities``, the same code
path the API uses. Nothing is written to ml/artifacts/ here (see export.py).
"""

from __future__ import annotations

import io
import itertools
from pathlib import Path
from typing import Any

import joblib
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from app.ml.features import (  # noqa: E402
    FEATURES_DERIVED,
    FEATURES_RAW,
    LEAKAGE_COLUMNS,
    build_features,
)
from app.ml.inference import MODE_LABELS, mode_probabilities  # noqa: E402
from evaluate import DECIMALS, pr_curve_points  # noqa: E402
from sklearn.ensemble import RandomForestClassifier  # noqa: E402
from sklearn.metrics import (  # noqa: E402
    average_precision_score,
    brier_score_loss,
    precision_score,
    recall_score,
)
from sklearn.model_selection import StratifiedKFold  # noqa: E402

RANDOM_STATE = 42
THRESHOLD = 0.5
MODE_COLUMNS: list[str] = [m.lower() for m in MODE_LABELS]
FEATURE_COLUMNS: list[str] = [*FEATURES_RAW, *FEATURES_DERIVED]

GRID: dict[str, list[Any]] = {
    "n_estimators": [100],
    "max_depth": [8, 12, None],
    "min_samples_leaf": [1, 3],
    "class_weight": [None, "balanced_subsample"],
}
QUICK_GRID: dict[str, list[Any]] = {
    "n_estimators": [30],
    "max_depth": [6],
    "min_samples_leaf": [1],
    "class_weight": [None, "balanced_subsample"],
}
SELECTION_RULE = (
    "highest macro average precision over the four modes on out-of-fold "
    "probabilities of the training set (modes without positives are skipped); "
    "ties go to the first configuration in grid order"
)
CV_STRATIFICATION = (
    "StratifiedKFold(shuffle=True, random_state=42) on the 'any mode' flag "
    "(at least one of twf, hdf, pwf, osf set)"
)
ALGORITHM = "random_forest (native multi-output)"
NOTE = (
    "p_m are unconditional probabilities (non-failure rows kept); training rows "
    "with failure == 1 and no mode are dropped, the test set is not filtered"
)


def make_model(params: dict[str, Any], n_jobs: int) -> RandomForestClassifier:
    return RandomForestClassifier(**params, random_state=RANDOM_STATE, n_jobs=n_jobs)


def drop_unlabelled_failures(df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """Drop failures without any of the four modes; return (frame, n dropped)."""
    no_mode = (df["failure"] == 1) & (df[MODE_COLUMNS].sum(axis=1) == 0)
    return df.loc[~no_mode], int(no_mode.sum())


def proba_matrix(model: Any, x: pd.DataFrame) -> np.ndarray:
    """(n_rows, 4) probabilities via the shared inference code path."""
    rows = mode_probabilities(model, x)
    return np.array([[r[m] for m in MODE_LABELS] for r in rows], dtype=float)


def top_mode_accuracy(y: np.ndarray, proba: np.ndarray) -> dict[str, Any]:
    """Among rows with exactly one true mode: share where argmax p_m is it."""
    y = np.asarray(y).astype(int)
    single = y.sum(axis=1) == 1
    n = int(single.sum())
    if n == 0:
        return {"accuracy": None, "rows": 0}
    hit = np.argmax(proba[single], axis=1) == np.argmax(y[single], axis=1)
    return {"accuracy": round(float(hit.mean()), DECIMALS), "rows": n}


def per_mode_metrics(y: np.ndarray, proba: np.ndarray) -> dict[str, dict[str, Any]]:
    y = np.asarray(y).astype(int)
    out: dict[str, dict[str, Any]] = {}
    for j, label in enumerate(MODE_LABELS):
        yj, pj = y[:, j], proba[:, j]
        pred = (pj >= THRESHOLD).astype(int)
        support = int(yj.sum())
        out[label] = {
            "support": support,
            "pr_auc": (
                round(float(average_precision_score(yj, pj)), DECIMALS)
                if support
                else None
            ),
            "brier": round(float(brier_score_loss(yj, pj)), DECIMALS),
            "recall": round(float(recall_score(yj, pred, zero_division=0)), DECIMALS),
            "precision": round(
                float(precision_score(yj, pred, zero_division=0)), DECIMALS
            ),
        }
    return out


def summarize(y: np.ndarray, proba: np.ndarray) -> dict[str, Any]:
    per = per_mode_metrics(y, proba)
    aps = [m["pr_auc"] for m in per.values() if m["pr_auc"] is not None]
    briers = [m["brier"] for m in per.values()]
    return {
        "threshold": THRESHOLD,
        "per_mode": per,
        "recall_per_mode": {k: v["recall"] for k, v in per.items()},
        "macro_pr_auc": round(float(np.mean(aps)), DECIMALS) if aps else None,
        "mean_brier": round(float(np.mean(briers)), DECIMALS),
        "top_mode_accuracy": top_mode_accuracy(y, proba),
    }


def macro_ap(y: np.ndarray, proba: np.ndarray) -> float:
    aps = [
        average_precision_score(y[:, j], proba[:, j])
        for j in range(y.shape[1])
        if y[:, j].sum() > 0
    ]
    return float(np.mean(aps)) if aps else 0.0


def mean_brier(y: np.ndarray, proba: np.ndarray) -> float:
    return float(np.mean([brier_score_loss(y[:, j], proba[:, j]) for j in range(4)]))


def oof_proba(
    params: dict[str, Any],
    x: pd.DataFrame,
    y: np.ndarray,
    cv: StratifiedKFold,
    strat: np.ndarray,
    n_jobs: int,
) -> np.ndarray:
    out = np.zeros(y.shape, dtype=float)
    for tr, va in cv.split(x, strat):
        model = make_model(params, n_jobs).fit(x.iloc[tr], y[tr])
        out[va] = proba_matrix(model, x.iloc[va])
    return out


def plot_mode_pr_curves(
    curves: dict[str, dict[str, list[float]]], supports: dict[str, int], path: Path
) -> None:
    fig, ax = plt.subplots(figsize=(6, 4.5))
    for label, c in curves.items():
        ax.plot(c["recall"], c["precision"], label=f"{label} (n={supports[label]})")
    ax.set_xlabel("Recall")
    ax.set_ylabel("Precision")
    ax.set_ylim(0, 1.02)
    ax.set_title("Failure-mode precision-recall curves (test set)")
    ax.legend()
    ax.grid(alpha=0.3)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def train_modes(
    df: pd.DataFrame,
    idx_train: pd.Index,
    idx_test: pd.Index,
    figures_dir: Path | None = None,
    quick: bool = False,
) -> tuple[dict[str, Any], RandomForestClassifier]:
    """Fit the mode model; return the ``modes`` metrics block and the model."""
    n_splits = 3 if quick else 5
    # Single-threaded in quick runs for bit-identical results (see train.compare).
    n_jobs = 1 if quick else -1
    grid = QUICK_GRID if quick else GRID
    feats = build_features(df)[FEATURE_COLUMNS]
    assert not set(feats.columns) & set(LEAKAGE_COLUMNS), "leakage in features"

    train_df, dropped = drop_unlabelled_failures(df.loc[idx_train])
    x_train, x_test = feats.loc[train_df.index], feats.loc[idx_test]
    y_train = train_df[MODE_COLUMNS].to_numpy().astype(int)
    y_test = df.loc[idx_test, MODE_COLUMNS].to_numpy().astype(int)
    strat = (y_train.sum(axis=1) > 0).astype(int)
    cv = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=RANDOM_STATE)

    keys = list(grid)
    results: list[dict[str, Any]] = []
    for values in itertools.product(*grid.values()):
        params = dict(zip(keys, values, strict=True))
        oof = oof_proba(params, x_train, y_train, cv, strat, n_jobs)
        results.append({"params": params, "oof": oof, "score": macro_ap(y_train, oof)})

    best = max(results, key=lambda r: r["score"])  # max keeps the first on ties
    unweighted = [r for r in results if r["params"]["class_weight"] is None]
    best_unw = max(unweighted, key=lambda r: r["score"])
    weighted = [r for r in results if r["params"]["class_weight"] is not None]
    best_w = max(weighted, key=lambda r: r["score"])

    model = make_model(best["params"], n_jobs).fit(x_train, y_train)
    test_proba = proba_matrix(model, x_test)
    buf = io.BytesIO()
    joblib.dump(model, buf)

    if figures_dir is not None:
        curves = {
            label: pr_curve_points(y_test[:, j], test_proba[:, j])
            for j, label in enumerate(MODE_LABELS)
            if y_test[:, j].sum() > 0
        }
        supports = {lab: int(y_test[:, j].sum()) for j, lab in enumerate(MODE_LABELS)}
        plot_mode_pr_curves(curves, supports, figures_dir / "08_mode_pr_curves.png")

    block = {
        "algorithm": ALGORITHM,
        "labels": list(MODE_LABELS),
        "features": FEATURE_COLUMNS,
        "best_params": best["params"],
        "selection_rule": SELECTION_RULE,
        "cv": {
            "n_splits": n_splits,
            "stratified_on": CV_STRATIFICATION,
            "grid_size": len(results),
        },
        "dropped_rows": {
            "train": dropped,
            "reason": "failure == 1 and none of twf, hdf, pwf, osf set",
            "train_rows_used": len(train_df),
            "test_rows": len(idx_test),
        },
        "note": NOTE,
        "oof": summarize(y_train, best["oof"]),
        "test": summarize(y_test, test_proba),
        "class_weight_comparison": {
            "chosen_params": best["params"],
            "chosen_oof_mean_brier": mean_brier(y_train, best["oof"]),
            "chosen_oof_macro_pr_auc": best["score"],
            "balanced_subsample_params": best_w["params"],
            "balanced_subsample_oof_mean_brier": mean_brier(y_train, best_w["oof"]),
            "balanced_subsample_oof_macro_pr_auc": best_w["score"],
            "unweighted_params": best_unw["params"],
            "unweighted_oof_mean_brier": mean_brier(y_train, best_unw["oof"]),
            "unweighted_oof_macro_pr_auc": best_unw["score"],
            "calibration": "none (no per-mode calibration applied)",
        },
        "model_size_bytes": int(buf.getbuffer().nbytes),
    }
    return block, model
