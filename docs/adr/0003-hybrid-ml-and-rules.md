# ADR 0003 — Hybrid: ML model + domain rules and a transparent cost model

- **Status:** accepted
- **Date:** 2026-12-01
- **Decider:** Martin Saxa (domain expert), Roman Šafranko (AI expert)

## Context

A quick check showed that Random Forest captures almost all HDF, PWF and OSF failures, but only 3 of 46 tool-wear failures (TWF). In the dataset a tool fails at a random wear between 200 and 240 min. The prescriptive part must also **justify** its recommendations and take at least 2 factors into account.

## Decision

1. **Prediction:** an ML model (binary + failure-mode model) for HDF, PWF, OSF and the overall probability.
2. **Tool wear:** a domain tool-life rule (`TOOL_LIFE_LIMIT_MIN = 200`; ≤ 30 min to the limit → tool replacement P3, ≤ 10 min → P2).
3. **Prescription:** a transparent cost model (risk × cost × time × priority, SPEC §5), no "black box". Every recommendation has a factor breakdown and a textual rationale.

## Alternatives considered

- *An ML model that predicts the action directly*: we have no historical data on actions, so the rationale would be weak.
- *Optimization (linear programming) of the maintenance plan for the whole fleet*: interesting, but too much for 3 weeks. A possible future extension.

## Consequences

- The decision logic can be explained, tested (scenarios S1–S6) and defended.
- The parameters (prices, effectiveness) are estimates by the domain expert. We state this in the documentation and show how they would be calibrated from real service records.

## Note (2026-12-06): final training results

This note does not change the decision; the context above records the pre-training quick check as it was. The final results in `ml/reports/metrics.json` confirm it. The deployed model (Random Forest on raw + derived features, cost-based threshold 0.19) has a TWF recall of 0.1 on the test set (10 TWF rows), against 0.9655 for HDF and 1.0 for both PWF and OSF. The dedicated failure-mode model has a TWF recall of 0.0 both out-of-fold on the training set (36 rows) and on the test set (10 rows). The conclusion still holds: TWF is handled by the domain tool-life rule (decision point 2).
