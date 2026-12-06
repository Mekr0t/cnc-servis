"""GET /models: the active model and the algorithm comparison.

The report is a subset of ml/reports/metrics.json (AI-04..AI-07); `active_model`
comes from the `ml_models` table.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common import Probability


class Confusion(BaseModel):
    tn: int
    fp: int
    fn: int
    tp: int


class Scores(BaseModel):
    threshold: Probability
    accuracy: float
    balanced_accuracy: float
    precision: float
    recall: float
    f1: float
    pr_auc: float
    roc_auc: float
    brier: float
    confusion: Confusion


class TestScores(Scores):
    recall_per_mode: dict[str, float | None] = Field(
        description="share of rows with the mode that were predicted positive; "
        "keys twf, hdf, pwf, osf, no_mode"
    )


class PrecisionRecallCurve(BaseModel):
    precision: list[float]
    recall: list[float]


class ModelCandidate(BaseModel):
    name: str
    algorithm: str
    feature_set: str
    features: list[str]
    cv: Scores
    test: TestScores
    pr_curve: PrecisionRecallCurve


class DatasetSplit(BaseModel):
    rows: int
    positives: int
    train_rows: int
    test_rows: int


class Winner(BaseModel):
    name: str
    selection_rule: str


class DummyReport(BaseModel):
    """DummyClassifier (always "no failure"): the baseline of every metric."""

    cv: Scores
    test: TestScores


class ThresholdCostPoint(BaseModel):
    threshold: Probability
    cost_eur: float = Field(description="FN * c_fn_eur + FP * c_fp_eur")
    fn: int
    fp: int


class ExpectedCost(BaseModel):
    at_threshold: float
    at_0_5: float
    never_alarm: float


class ThresholdReport(BaseModel):
    value: Probability = Field(description="the deployed, cost-based threshold")
    theoretical: Probability
    calibration: str
    c_fn_eur: float
    c_fp_eur: float
    selected_on: str = Field(description="data and rule the threshold was chosen on")
    expected_cost_eur: ExpectedCost = Field(
        description="expected cost on the data of `selected_on`"
    )
    curve: list[ThresholdCostPoint] = Field(
        description="expected cost per threshold (the cost-vs-threshold chart)"
    )
    test: TestScores
    pr_curve: PrecisionRecallCurve | None = Field(
        default=None,
        description="PR curve of the winner (the same as its entry in candidates)",
    )


class ModeScores(BaseModel):
    support: int
    pr_auc: float | None
    recall: float
    precision: float
    brier: float


class TopModeAccuracy(BaseModel):
    accuracy: float | None
    rows: int


class ModeTestReport(BaseModel):
    threshold: Probability
    per_mode: dict[str, ModeScores]
    top_mode_accuracy: TopModeAccuracy


class ModesReport(BaseModel):
    labels: list[str]
    test: ModeTestReport


class InputRange(BaseModel):
    min: float
    max: float


class InputRanges(BaseModel):
    """Training min/max of the raw inputs: the what-if sliders use these bounds."""

    split: str
    columns: dict[str, InputRange]


class ActiveModel(BaseModel):
    version: str
    algorithm: str
    threshold: Probability
    trained_at: datetime


class ModelsReport(BaseModel):
    """GET /models."""

    active_model: ActiveModel | None = Field(description="null without a model")
    dataset: DatasetSplit
    candidates: list[ModelCandidate]
    dummy: DummyReport
    winner: Winner
    threshold: ThresholdReport
    modes: ModesReport
    input_ranges: InputRanges
