# CNC Servis screen wireframes

Open [the editable Excalidraw scene](cnc-servis.excalidraw) in Excalidraw. It contains six named desktop frames designed at 1280 × 720. The PNG exports below are ready to open in GitHub during the team sync. Company names, operational values and the binary-model operating point are examples for design review.

| Screen | Route | What to review |
| --- | --- | --- |
| [Fleet overview](fleet-overview.png) | `/` | Read the four fleet indicators, identify the most urgent machine and open its detail. Failure probability is a percentage and expected loss is in euros. |
| [Machine detail](machine-detail.png) | `/machines/:id` | Read the latest prediction and factors, compare the temperature difference and spindle speed with their reference limits, and switch the simulator scenario. The other tabs lead to recommendations, the digital twin and work order history. |
| [Recommendations](recommendations.png) | `/recommendations` | Compare the primary action and its alternatives for the same expected loss. Accept one action to create an order or reject it with a reason. |
| [Work orders](work-orders.png) | `/work-orders` | Assign a technician and save progress. Use Complete order to mark the order Done. |
| [What-if simulator](what-if-simulator.png) | `/what-if` | Adjust the five numeric inputs and the quality variant in a machine context. Compare the power and temperature references, the variant-specific strain limit, overlapping mode probabilities and the recommendation. |
| [Models & data](models-and-data.png) | `/models` | Inspect failure counts and speed versus torque. Compare algorithms with logistic regression and dummy baselines. Review the cost-based threshold, Brier score, confusion matrix, precision–recall curve and per-mode recall. |

## Interaction notes

- Fleet and machine detail show the timestamp of the most recent data. In the application, refresh every five seconds and keep keyboard focus on the current control.
- Show a loading message on first load, an empty-state message when there are no results and a retry action when a request fails. During background refresh, keep the current content visible and show when it is stale.
- Keep priority and status text visible beside their colours. Show numeric values and units alongside sliders and provide a text or tabular alternative for charts.
- In the what-if screen, debounce prediction requests by 300 ms. Bound the sliders to the AI4I input ranges and keep the quality variant as a discrete L/M/H selector. The strain references for L/M/H are 11,000, 12,000 and 13,000 min·Nm. Keep simulation controls separate from actions that save data.
- Display up to three SHAP factors with values when the prediction reaches the model threshold. Show the empty state below that threshold. Use the 200-minute tool-life rule to communicate tool-wear actions in what-if. The model comparison can show TWF recall as a diagnostic even when the rule drives the action.
- The dataset figures use the [AI-02 EDA export](https://github.com/Mekr0t/cnc-servis/blob/0516e7e2b98d7931b6aae5ad5e927dd9d5f8e819/ml/reports/eda.json). The scatter plot uses its 1,998-point sample with translucent points. The cleaned data keeps 1 RNF label after fixing 18 records that had an RNF flag without a failure. Failure modes can overlap, and RNF is excluded from modelling.
- The precision–recall curve shows the illustrative 30% operating point and a no-skill line at the rounded dataset prevalence. Fill the model table, confusion matrix and per-mode recall from held-out test results. The separate reference finding of 3 out of 46 TWF detections is from [ADR 0003](../../../adr/0003-hybrid-ml-and-rules.md).

## Team sync

- Martin verifies that the fleet, recommendation and work-order screens support the dispatcher's decisions and terminology.
- Roman has reviewed the ML and what-if screens on PR #46. Confirm the revised frames with him.
- Record the team's decision and any requested changes in issue #12 after the sync.
