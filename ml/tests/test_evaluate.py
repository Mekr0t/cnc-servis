from pathlib import Path

import evaluate as ev
import numpy as np
import pandas as pd
import pytest


def test_binary_metrics_hand_example() -> None:
    # pred at 0.5: [1, 1, 0, 0, 0, 1]; TP=2 FP=1 FN=1 TN=2
    y = [1, 0, 1, 0, 0, 1]
    p = [0.9, 0.6, 0.4, 0.1, 0.2, 0.7]
    m = ev.binary_metrics(y, p, 0.5)
    assert m["confusion"] == {"tn": 2, "fp": 1, "fn": 1, "tp": 2}
    assert m["precision"] == pytest.approx(2 / 3, abs=1e-4)
    assert m["recall"] == pytest.approx(2 / 3, abs=1e-4)
    assert m["f1"] == pytest.approx(2 / 3, abs=1e-4)
    assert m["accuracy"] == pytest.approx(4 / 6, abs=1e-4)
    assert m["balanced_accuracy"] == pytest.approx(2 / 3, abs=1e-4)
    assert m["threshold"] == 0.5
    assert 0 <= m["pr_auc"] <= 1 and 0 <= m["roc_auc"] <= 1 and m["brier"] >= 0


def test_binary_metrics_threshold_changes_prediction() -> None:
    m = ev.binary_metrics([1, 0], [0.4, 0.1], 0.3)
    assert m["confusion"]["tp"] == 1 and m["confusion"]["tn"] == 1


def test_recall_per_mode() -> None:
    labels = pd.DataFrame(
        {
            "failure": [1, 1, 1, 1, 1, 0],
            "twf": [1, 0, 0, 0, 0, 0],
            "hdf": [0, 1, 1, 0, 0, 0],
            "pwf": [0, 0, 0, 0, 0, 0],
            "osf": [0, 0, 0, 1, 0, 0],
            "rnf": [0, 0, 0, 0, 0, 0],
        }
    )
    pred = [0, 1, 0, 1, 1, 0]
    r = ev.recall_per_mode(labels, pred)
    assert r["twf"] == 0.0
    assert r["hdf"] == 0.5
    assert r["pwf"] is None
    assert r["osf"] == 1.0
    assert r["no_mode"] == 1.0


def test_pr_curve_downsampled() -> None:
    rng = np.random.default_rng(0)
    y = rng.integers(0, 2, 2000)
    p = rng.random(2000)
    c = ev.pr_curve_points(y, p, max_points=100)
    assert len(c["precision"]) == len(c["recall"]) <= 100
    small = ev.pr_curve_points([0, 1, 1], [0.2, 0.6, 0.9])
    assert len(small["recall"]) <= 100


def test_figures_written(tmp_path: Path) -> None:
    curve = {"precision": [1.0, 0.5], "recall": [0.0, 1.0]}
    ev.plot_pr_curves({"a": curve}, 0.1, tmp_path / "pr.png")
    cm = {"tn": 5, "fp": 1, "fn": 1, "tp": 3}
    ev.plot_confusion_matrices({"a": cm, "b": cm}, tmp_path / "cm.png")
    assert (tmp_path / "pr.png").stat().st_size > 0
    assert (tmp_path / "cm.png").stat().st_size > 0
