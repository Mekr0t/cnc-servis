"""Metric helpers and figures for model evaluation (SPEC section 4.4).

Pure functions on arrays and data frames. The only I/O is in the explicit
``plot_*`` functions, which save a PNG.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.calibration import calibration_curve  # noqa: E402
from sklearn.metrics import (  # noqa: E402
    accuracy_score,
    average_precision_score,
    balanced_accuracy_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
)

DECIMALS = 4
MODES: list[str] = ["twf", "hdf", "pwf", "osf"]
ALL_MODE_COLUMNS: list[str] = [*MODES, "rnf"]
MAX_CURVE_POINTS = 100


def binary_metrics(
    y_true: Sequence[int] | np.ndarray,
    proba: Sequence[float] | np.ndarray,
    threshold: float,
) -> dict[str, Any]:
    """Metrics of the positive class for probabilities cut at ``threshold``."""
    y = np.asarray(y_true).astype(int)
    p = np.asarray(proba, dtype=float)
    pred = (p >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    return {
        "threshold": round(float(threshold), DECIMALS),
        "precision": round(float(precision_score(y, pred, zero_division=0)), DECIMALS),
        "recall": round(float(recall_score(y, pred, zero_division=0)), DECIMALS),
        "f1": round(float(f1_score(y, pred, zero_division=0)), DECIMALS),
        "pr_auc": round(float(average_precision_score(y, p)), DECIMALS),
        "roc_auc": round(float(roc_auc_score(y, p)), DECIMALS),
        "accuracy": round(float(accuracy_score(y, pred)), DECIMALS),
        "balanced_accuracy": round(float(balanced_accuracy_score(y, pred)), DECIMALS),
        "brier": round(float(brier_score_loss(y, p)), DECIMALS),
        "confusion": {
            "tn": int(tn),
            "fp": int(fp),
            "fn": int(fn),
            "tp": int(tp),
        },
    }


def recall_per_mode(
    labels: pd.DataFrame, y_pred: Sequence[int] | np.ndarray
) -> dict[str, float | None]:
    """Share of rows with a failure mode set that were predicted positive.

    ``labels`` has ``failure`` and the mode columns (``twf, hdf, pwf, osf`` and
    optionally ``rnf``). The extra key ``no_mode`` is the recall of rows with
    ``failure == 1`` and no mode at all. A mode without rows gives ``None``.
    """
    pred = np.asarray(y_pred).astype(bool)
    out: dict[str, float | None] = {}
    for m in MODES:
        mask = labels[m].to_numpy().astype(bool)
        out[m] = _share(pred, mask)
    present = [c for c in ALL_MODE_COLUMNS if c in labels.columns]
    no_mode = (labels["failure"].to_numpy() == 1) & (
        labels[present].to_numpy().sum(axis=1) == 0
    )
    out["no_mode"] = _share(pred, no_mode)
    return out


def _share(pred: np.ndarray, mask: np.ndarray) -> float | None:
    n = int(mask.sum())
    return round(float(pred[mask].sum()) / n, DECIMALS) if n else None


def pr_curve_points(
    y_true: Sequence[int] | np.ndarray,
    proba: Sequence[float] | np.ndarray,
    max_points: int = MAX_CURVE_POINTS,
) -> dict[str, list[float]]:
    """Precision-recall curve downsampled to at most ``max_points`` points."""
    precision, recall, _ = precision_recall_curve(
        np.asarray(y_true).astype(int), np.asarray(proba, dtype=float)
    )
    n = len(precision)
    if n > max_points:
        idx = np.unique(np.linspace(0, n - 1, max_points).round().astype(int))
        precision, recall = precision[idx], recall[idx]
    return {
        "precision": [round(float(v), DECIMALS) for v in precision],
        "recall": [round(float(v), DECIMALS) for v in recall],
    }


def plot_pr_curves(
    curves: Mapping[str, Mapping[str, Sequence[float]]],
    baseline: float,
    path: Path,
    title: str = "Precision-recall curves (test set)",
) -> None:
    """All candidates on one PR plot; ``baseline`` is the positive rate."""
    fig, ax = plt.subplots(figsize=(7, 5))
    for name, c in curves.items():
        ax.plot(c["recall"], c["precision"], label=name, linewidth=1.6)
    ax.axhline(baseline, color="grey", linestyle="--", linewidth=1, label="no skill")
    ax.set_xlabel("Recall")
    ax.set_ylabel("Precision")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1.02)
    ax.set_title(title)
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8, loc="upper right")
    _save(fig, path)


def plot_confusion_matrices(
    matrices: Mapping[str, Mapping[str, int]],
    path: Path,
    title: str = "Confusion matrices (test set, threshold 0.5)",
    ncols: int = 3,
) -> None:
    """Grid of confusion matrices, one per candidate."""
    n = len(matrices)
    ncols = min(ncols, max(n, 1))
    nrows = -(-n // ncols)
    fig, axes = plt.subplots(nrows, ncols, figsize=(3.6 * ncols, 3.4 * nrows))
    flat = np.atleast_1d(axes).ravel()
    for ax, (name, cm) in zip(flat, matrices.items(), strict=False):
        arr = np.array([[cm["tn"], cm["fp"]], [cm["fn"], cm["tp"]]])
        ax.imshow(arr, cmap="Blues")
        for (i, j), v in np.ndenumerate(arr):
            ax.text(
                j,
                i,
                str(v),
                ha="center",
                va="center",
                color="white" if v > arr.max() / 2 else "black",
            )
        ax.set_xticks([0, 1], ["pred 0", "pred 1"])
        ax.set_yticks([0, 1], ["true 0", "true 1"])
        ax.set_title(name, fontsize=9)
    for ax in flat[n:]:
        ax.axis("off")
    fig.suptitle(title)
    _save(fig, path)


def plot_cost_vs_threshold(
    curve: Sequence[Mapping[str, float]],
    markers: Mapping[str, float],
    path: Path,
    title: str = "Expected cost vs. threshold (out-of-fold, training set)",
) -> None:
    """Cost curve with vertical markers; ``markers`` maps a label to a threshold."""
    t = np.array([r["threshold"] for r in curve])
    cost = np.array([r["cost_eur"] for r in curve])
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(t, cost, color="#1f77b4", linewidth=1.8, label="expected cost")
    colors = ["#d62728", "#2ca02c", "#9467bd", "#ff7f0e"]
    for color, (label, thr) in zip(colors, markers.items(), strict=False):
        c = float(cost[int(np.argmin(np.abs(t - thr)))])
        ax.axvline(thr, color=color, linestyle="--", linewidth=1.3)
        ax.plot(
            [thr], [c], "o", color=color, label=f"{label}: {thr:.2f} -> {c:,.0f} EUR"
        )
    ax.set_xlabel("Threshold")
    ax.set_ylabel("Expected cost (EUR)")
    ax.set_title(title)
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8, loc="upper center")
    _save(fig, path)


def plot_calibration(
    y_true: Sequence[int] | np.ndarray,
    variants: Mapping[str, Sequence[float] | np.ndarray],
    path: Path,
    n_bins: int = 10,
    title: str = "Calibration (out-of-fold, training set)",
) -> None:
    """Reliability diagram per variant; the legend shows the Brier score."""
    y = np.asarray(y_true).astype(int)
    fig, ax = plt.subplots(figsize=(6, 5.5))
    ax.plot([0, 1], [0, 1], color="grey", linestyle="--", linewidth=1, label="perfect")
    for name, proba in variants.items():
        p = np.asarray(proba, dtype=float)
        frac, mean = calibration_curve(y, p, n_bins=n_bins, strategy="uniform")
        brier = brier_score_loss(y, p)
        ax.plot(
            mean, frac, marker="o", linewidth=1.6, label=f"{name} (Brier {brier:.4f})"
        )
    ax.set_xlabel("Mean predicted probability")
    ax.set_ylabel("Observed failure rate")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1.02)
    ax.set_title(title)
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8, loc="upper left")
    _save(fig, path)


def _save(fig: Any, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
