import numpy as np
import pytest
import threshold as th

Y = [0, 0, 0, 1, 1]
P = [0.1, 0.4, 0.6, 0.3, 0.9]


def test_cost_curve_hand_computed() -> None:
    c = th.cost_curve(Y, P, c_fn=10.0, c_fp=1.0, thresholds=[0.2, 0.5, 0.95])
    # t=0.2: pred 0,1,1,1,1 -> fp=2 fn=0 ; t=0.5: 0,0,1,0,1 -> fp=1 fn=1 ;
    # t=0.95: nothing positive -> fp=0 fn=2
    assert [(r["fp"], r["fn"], r["cost_eur"]) for r in c] == [
        (2, 0, 2.0),
        (1, 1, 11.0),
        (0, 2, 20.0),
    ]


def test_threshold_is_inclusive() -> None:
    c = th.cost_curve([1], [0.5], 10.0, 1.0, [0.5])
    assert c[0]["fn"] == 0


def test_select_minimum() -> None:
    t = th.select_threshold(Y, P, 10.0, 1.0, [0.2, 0.5, 0.95])
    assert t == 0.2


def test_select_tie_break_largest() -> None:
    t2 = th.select_threshold([0, 0], [0.1, 0.2], 10.0, 1.0, [0.3, 0.5])
    assert t2 == 0.5


def test_grid() -> None:
    assert th.THRESHOLD_GRID[0] == 0.01 and th.THRESHOLD_GRID[-1] == 0.99
    assert len(th.THRESHOLD_GRID) == 99


def test_theoretical() -> None:
    assert th.theoretical_threshold(1500, 100) == pytest.approx(0.0625)


def test_expected_cost() -> None:
    assert th.expected_cost(Y, P, 0.5, 10.0, 1.0) == 11.0


@pytest.mark.parametrize(
    "y,p,fn,fp",
    [
        ([0, 1], [0.5], 1.0, 1.0),
        ([0, 2], [0.5, 0.5], 1.0, 1.0),
        ([0, 1], [0.5, 0.5], 0.0, 1.0),
        ([0, 1], [0.5, 0.5], 1.0, -1.0),
        ([], [], 1.0, 1.0),
    ],
)
def test_value_errors(y: list[int], p: list[float], fn: float, fp: float) -> None:
    with pytest.raises(ValueError):
        th.cost_curve(y, p, fn, fp, np.array([0.5]))


def test_theoretical_value_error() -> None:
    with pytest.raises(ValueError):
        th.theoretical_threshold(0, 1)


def test_ci_must_go_red() -> None:
    assert 1 == 2
