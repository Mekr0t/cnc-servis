from pathlib import Path

import numpy as np
import pandas as pd
import train as t
import train_modes as tm
from app.ml.inference import MODE_LABELS
from test_train import run_once, synthetic


def test_top_mode_accuracy_hand_checked() -> None:
    # rows 0-2 have exactly one true mode, row 3 has two, row 4 none (ignored)
    y = np.array([[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 0, 1], [1, 1, 0, 0], [0, 0, 0, 0]])
    p = np.array(
        [
            [0.9, 0.1, 0.0, 0.0],  # hit
            [0.6, 0.3, 0.0, 0.0],  # miss (argmax TWF, truth HDF)
            [0.0, 0.0, 0.2, 0.8],  # hit
            [0.9, 0.0, 0.0, 0.0],
            [0.1, 0.1, 0.1, 0.1],
        ]
    )
    assert tm.top_mode_accuracy(y, p) == {"accuracy": round(2 / 3, 4), "rows": 3}
    assert tm.top_mode_accuracy(np.zeros((2, 4), int), p[:2])["accuracy"] is None


def test_drop_unlabelled_failures() -> None:
    df = pd.DataFrame(
        {
            "failure": [0, 1, 1, 1, 0],
            "twf": [0, 1, 0, 0, 0],
            "hdf": [0, 0, 0, 0, 0],
            "pwf": [0, 0, 1, 0, 0],
            "osf": [0, 0, 0, 0, 0],
        }
    )
    out, n = tm.drop_unlabelled_failures(df)
    assert n == 1
    assert list(out.index) == [0, 1, 2, 4]  # only the failure without a mode goes


def test_per_mode_metrics_hand_checked() -> None:
    y = np.array([[1, 0, 0, 0], [1, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]])
    p = np.array([[0.9, 0, 0, 0], [0.2, 0, 0, 0], [0.7, 0, 0, 0], [0.1, 0, 0, 0]])
    m = tm.per_mode_metrics(y, p)["TWF"]
    assert m["support"] == 2
    assert m["recall"] == 0.5
    assert m["precision"] == 0.5
    assert tm.per_mode_metrics(y, p)["HDF"]["pr_auc"] is None


def test_split_is_shared() -> None:
    df = synthetic()
    a, b = t.split_indices(df)
    assert len(a) + len(b) == len(df)
    assert not set(a) & set(b)


def test_quick_run_has_modes_block(tmp_path: Path) -> None:
    m = run_once(tmp_path, "a")
    modes = m["modes"]
    assert modes["labels"] == list(MODE_LABELS)
    for split in ("oof", "test"):
        assert set(modes[split]["recall_per_mode"]) == set(MODE_LABELS)
        assert set(modes[split]["per_mode"]) == set(MODE_LABELS)
        assert "top_mode_accuracy" in modes[split]
    assert modes["dropped_rows"]["train"] == 0
    assert modes["model_size_bytes"] > 0
    assert not {"failure", "twf", "hdf", "pwf", "osf", "rnf"} & set(modes["features"])
    assert (tmp_path / "a" / "figures" / "08_mode_pr_curves.png").exists()
