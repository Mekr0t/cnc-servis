"""Does SHAP surface the derived features? (SPEC section 4.6, AI-09)

Rebuilds the winner of ``reports/metrics.json`` deterministically (same split,
``random_state=42``, best parameters and calibration decision from the report,
fitted on the training split like the exported model), explains the TEST split
with ``app.ml.explain`` and writes ``reports/shap.json`` and
``reports/figures/09_shap_importance.png``:

* global ranking: mean |contribution| per feature;
* per failure mode (TWF, HDF, PWF, OSF): mean contribution per feature among
  the test rows that truly failed with that mode;
* for the test rows predicted as failure (probability >= the deployed
  threshold): the share whose ``top_factors`` (top 3) contain ``delta_t_k``,
  ``power_w`` and ``strain_min_nm``, overall and per true mode.

The mode labels are used ONLY to group the report, never as features.
Contributions are in the units of ``app.ml.explain`` (uncalibrated forest
probability for the calibrated random forest).
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "backend"))

import matplotlib  # noqa: E402

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import train as t  # noqa: E402
from app.ml.explain import Explainer, build_explainer, top_factors  # noqa: E402
from app.ml.features import build_features  # noqa: E402
from sklearn.base import BaseEstimator  # noqa: E402
from sklearn.calibration import CalibratedClassifierCV  # noqa: E402
from sklearn.metrics import average_precision_score, f1_score  # noqa: E402
from sklearn.model_selection import StratifiedKFold  # noqa: E402

DEFAULT_METRICS = t.DEFAULT_REPORTS / "metrics.json"
MODES: list[str] = ["twf", "hdf", "pwf", "osf"]
TOP_K = 3
KEY_FEATURES: list[str] = ["delta_t_k", "power_w", "strain_min_nm"]
DECIMALS = t.DECIMALS
VERIFY_TOLERANCE = 1e-4
LATENCY_ROWS = 30


def rebuild_winner(
    df: pd.DataFrame, metrics: dict[str, Any], idx_train: pd.Index
) -> tuple[BaseEstimator, list[str]]:
    """Refit the reported winner (and its calibration) on the training split."""
    winner = metrics["winner"]["name"]
    cand = next(c for c in metrics["candidates"] if c["name"] == winner)
    cols: list[str] = cand["features"]
    x_train = build_features(df).loc[idx_train, cols]
    y_train = df.loc[idx_train, "failure"].astype(int)
    pos = int(y_train.sum())
    est = t.make_estimator(cand["algorithm"], (len(y_train) - pos) / pos, n_jobs=-1)
    params = {
        (f"logisticregression__{k}" if cand["algorithm"] == "logreg" else k): v
        for k, v in cand["best_params"].items()
    }
    est.set_params(**params)
    if metrics["threshold"]["calibration"] == "isotonic":
        n_splits = metrics["cv"]["n_splits"]
        est = CalibratedClassifierCV(
            est,
            method="isotonic",
            cv=StratifiedKFold(n_splits, shuffle=True, random_state=t.RANDOM_STATE),
        )
    est.fit(x_train, y_train)
    return est, cols


def _r(v: float) -> float:
    return round(float(v), DECIMALS)


def analyse(
    df: pd.DataFrame, metrics: dict[str, Any], verify: bool = True
) -> tuple[dict[str, Any], Explainer, pd.DataFrame]:
    """Refit the winner, explain the test split and build the report dict.

    With ``verify`` the refit must reproduce the test PR-AUC and F1 (at the
    deployed threshold) recorded in ``metrics["threshold"]["test"]`` within
    ``VERIFY_TOLERANCE``, otherwise ``RuntimeError`` is raised. Returns
    (report, explainer, test feature frame).
    """
    idx_train, idx_test = t.split_indices(df)
    model, cols = rebuild_winner(df, metrics, idx_train)
    x_test = build_features(df).loc[idx_test, cols]
    threshold = float(metrics["threshold"]["value"])

    explainer = build_explainer(model, cols)
    contrib = explainer.contributions(x_test)
    proba = model.predict_proba(x_test)[:, 1]
    factors = top_factors(explainer, x_test, TOP_K)
    flagged = proba >= threshold

    y_test = df.loc[idx_test, "failure"].astype(int)
    refit = {
        "pr_auc": _r(average_precision_score(y_test, proba)),
        "f1": _r(f1_score(y_test, flagged.astype(int))),
    }
    reported = {k: float(metrics["threshold"]["test"][k]) for k in refit}
    if verify:
        for k, v in refit.items():
            if abs(v - reported[k]) > VERIFY_TOLERANCE:
                raise RuntimeError(
                    f"refit does not reproduce the winner: test {k} {v} vs "
                    f"{reported[k]} in metrics.json"
                )

    labels = df.loc[idx_test, MODES]  # grouping only, never a feature
    mean_abs = np.abs(contrib).mean(axis=0)
    ranking = sorted(zip(cols, mean_abs, strict=True), key=lambda p: -p[1])

    def share(rows: np.ndarray) -> dict[str, Any]:
        sel = [f for f, m in zip(factors, rows, strict=True) if m]
        out: dict[str, Any] = {"n": len(sel)}
        for feat in KEY_FEATURES:
            hit = sum(any(x["feature"] == feat for x in f) for f in sel)
            out[feat] = _r(hit / len(sel)) if sel else None
        return out

    per_mode: dict[str, Any] = {}
    for mode in MODES:
        rows = labels[mode].to_numpy() == 1
        mean_c = contrib[rows].mean(axis=0) if rows.any() else np.zeros(len(cols))
        per_mode[mode.upper()] = {
            "n_test_rows": int(rows.sum()),
            "mean_contribution": {c: _r(v) for c, v in zip(cols, mean_c, strict=True)},
            "ranking": [
                c
                for c, _ in sorted(zip(cols, mean_c, strict=True), key=lambda p: -p[1])
            ],
            "flagged_top3_share": share(rows & flagged),
        }

    report = {
        "random_state": t.RANDOM_STATE,
        "model": metrics["winner"]["name"],
        "method": explainer.method,
        "units": (
            "SHAP for class 1 in uncalibrated forest probability (mean over the "
            "inner forests of the calibrated model)"
            if explainer.method == "shap"
            else "global feature importance (not row specific)"
        ),
        "split": "test",
        "n_test_rows": len(idx_test),
        "threshold": threshold,
        "n_flagged": int(flagged.sum()),
        "refit_check": {
            "tolerance": VERIFY_TOLERANCE,
            "refit_test": refit,
            "metrics_json_test": reported,
        },
        "top_k": TOP_K,
        "global_mean_abs_contribution": [
            {"feature": c, "mean_abs": _r(v)} for c, v in ranking
        ],
        "per_mode": per_mode,
        "flagged_top3_share_overall": share(flagged),
        "note": "Mode labels group the report only; they are never model features.",
    }
    return report, explainer, x_test


def plot_importance(report: dict[str, Any], path: Path) -> None:
    glob = report["global_mean_abs_contribution"][::-1]
    modes = list(report["per_mode"])
    feats = [g["feature"] for g in report["global_mean_abs_contribution"]]
    mat = np.array(
        [[report["per_mode"][m]["mean_contribution"][f] for m in modes] for f in feats]
    )
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 4.2), width_ratios=[1.2, 1])
    a1.barh(
        [g["feature"] for g in glob], [g["mean_abs"] for g in glob], color="#4c78a8"
    )
    a1.set_xlabel("Mean |SHAP| (test set)")
    a1.set_title("Global importance")
    a1.grid(alpha=0.3, axis="x")
    im = a2.imshow(mat, cmap="Blues", aspect="auto", vmin=0)
    a2.set_xticks(
        range(len(modes)),
        [f"{m}\n(n={report['per_mode'][m]['n_test_rows']})" for m in modes],
    )
    a2.set_yticks(range(len(feats)), feats)
    for (i, j), v in np.ndenumerate(mat):
        a2.text(
            j,
            i,
            f"{v:.2f}",
            ha="center",
            va="center",
            fontsize=7,
            color="white" if v > mat.max() / 2 else "black",
        )
    a2.set_title("Mean SHAP among true failures")
    fig.colorbar(im, ax=a2, fraction=0.046)
    fig.suptitle(f"SHAP, {report['model']} (test set)")
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=100)
    plt.close(fig)


def measure_latency(explainer: Explainer, x: pd.DataFrame) -> dict[str, float]:
    """Per-row ``top_factors`` time in ms with a built explainer.

    Machine dependent, so it is printed by ``main`` but NOT written to
    ``shap.json`` (which stays reproducible).
    """
    top_factors(explainer, x.iloc[[0]], TOP_K)  # warm-up
    times = []
    for i in range(LATENCY_ROWS):
        t0 = time.perf_counter()
        top_factors(explainer, x.iloc[[i]], TOP_K)
        times.append((time.perf_counter() - t0) * 1000)
    return {
        "n_rows": LATENCY_ROWS,
        "per_row_ms_median": round(statistics.median(times), 2),
        "per_row_ms_max": round(max(times), 2),
    }


def run(
    data_path: Path,
    metrics_path: Path,
    reports_dir: Path,
    figures_dir: Path,
    verify: bool = True,
) -> dict[str, Any]:
    if not data_path.exists():
        raise FileNotFoundError(
            f"{data_path} not found. Run `python ml/src/clean.py` first."
        )
    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    df = pd.read_parquet(data_path)
    report, explainer, x_test = analyse(df, metrics, verify)
    reports_dir.mkdir(parents=True, exist_ok=True)
    (reports_dir / "shap.json").write_text(
        json.dumps(report, indent=2, sort_keys=False, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    plot_importance(report, figures_dir / "09_shap_importance.png")
    print("latency (not saved, machine dependent):", measure_latency(explainer, x_test))
    return report


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=t.DEFAULT_DATA)
    p.add_argument("--metrics", type=Path, default=DEFAULT_METRICS)
    p.add_argument("--reports-dir", type=Path, default=t.DEFAULT_REPORTS)
    p.add_argument("--figures-dir", type=Path, default=t.DEFAULT_FIGURES)
    a = p.parse_args()
    try:
        report = run(a.data, a.metrics, a.reports_dir, a.figures_dir)
    except FileNotFoundError as e:
        sys.exit(str(e))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
