# 6. User interface and demonstration

The dispatcher follows each machine from fleet status to a maintenance decision and a completed work order. The interface uses text labels alongside colours for machine states and recommendation priorities. Numeric and currency values use English (United Kingdom) formatting. Temperatures are presented in °C, and temperature differences are presented in K.

**Review figures.** The images in Chapters 6 and 7 are offline renders of the compiled frontend at [commit `34041e0`](https://github.com/Mekr0t/cnc-servis/commit/34041e0381b78338c067cea314f6774286f46feb). They use sample telemetry, recommendations and work orders, or snapshots of the project’s analysis reports. The final submission needs captures from the verified deployment.

## 6.1 Fleet overview

The fleet overview shows how many machines are in each state, how many P1 and P2 recommendations are open, and the expected and avoided loss totals. Each machine card gives its status, current failure probability and primary recommendation when available. The list puts the most urgent states first and opens the corresponding machine detail from each card.

The sample fleet in Figure 6.1 shows a P1 recommendation for CNC-05 and a machine in maintenance. This lets the dispatcher see which machine needs attention and what action is proposed.

![Fleet dashboard with six machines and priority, expected-loss and avoided-loss indicators.](img/ui-demo/fleet-overview.png)

*Figure 6.1. Fleet overview in sample mode.*

## 6.2 Machine detail

The detail view shows the latest prediction and a time series for failure probability, the decision threshold and sensor readings. Separate plots show air and process temperatures, their difference, spindle speed, torque and tool wear. The temperature-difference and speed plots include the heat-dissipation references. Expand **View chart data as tables** to read the values directly.

Figure 6.2 shows the sample overheating scenario for CNC-03. The **Recommendations**, **Digital twin** and **Work order history** tabs connect the reading to follow-up work. The scenario control changes the simulated telemetry profile. Chapter [7](07-added-value.md) explains how the twin and prediction panel use those readings.

![Machine detail for CNC-03 with the overheating scenario, telemetry charts and a prediction with top factors.](img/ui-demo/machine-detail.png)

*Figure 6.2. Machine detail during the sample Overheat scenario.*

## 6.3 Recommendations and work orders

Use **Recommendations** to filter by priority and status. Selecting a recommendation reveals the rationale, expected loss, estimated action cost and net benefit, plus a deadline and any available downtime factors. When accepting a proposal, the dispatcher can add a technician, planned time and note. Rejection requires a reason. Figure 6.3 shows the P1 recommendation for CNC-05 before acceptance.

![Recommendation list and the detail for Reduce load on CNC-05, including the costs and acceptance form.](img/ui-demo/recommendations.png)

*Figure 6.3. Review of a proposed recommendation before creating an order.*

Acceptance creates a work order. The confirmation links to the order directly. In **Work orders**, the dispatcher can update the assignment, planned time and state, move the order to **In progress**, and record the actual cost and notes when completing it. Figure 6.4 shows the completion form. The fleet view refreshes after the change so the outcome is visible in the same workflow.

![Work-order list with an in-progress order selected and a form for actual cost, completion notes and confirmation.](img/ui-demo/work-orders.png)

*Figure 6.4. Completing the service order created for CNC-05.*

## 6.4 What-if simulator

Choose an optional machine context and a quality variant, then adjust air and process temperature, spindle speed, torque and tool wear. The preview shows failure probability, the model threshold, failure modes, derived values and recommended actions. Figure 6.5 shows the sample preview after spindle power crosses the upper reference. Chapter [7](07-added-value.md) explains the calculation and how preview requests are separated from the service workflow.

![What-if inputs alongside a high-power prediction and a recommendation to inspect the spindle drive.](img/ui-demo/what-if-power.png)

*Figure 6.5. Sample What-if prediction above the upper power reference.*

## 6.5 Models & data

The **Dataset analysis** section shows failure and failure-mode counts and a speed-versus-torque plot. The mode filter and data table let the reader inspect individual readings. The power reference curves give context for the spread of the measured points, as shown in Figure 6.6.

![Dataset analysis with failure counts and a speed-versus-torque scatter plot with power reference curves.](img/ui-demo/dataset-analysis.png)

*Figure 6.6. Dataset analysis from the project’s AI4I export.*

The **Model performance** section shows the active model when the live API reports it. The comparison table includes the dummy and logistic-regression baselines. Figure 6.7 shows the report’s selected Random Forest and its **19% cost-based operating threshold** in the confusion matrix. The exported comparison PR curve is labelled with its **50% comparison threshold**. This distinction keeps metrics from different evaluations clear. The always-healthy dummy achieves **96.6% accuracy** on the held-out set, which motivates showing F1 and PR-AUC alongside accuracy. These figures come from the [training report snapshot](https://github.com/Mekr0t/cnc-servis/blob/625579ecd33e7a211226e88209dc578c6582e617/ml/reports/metrics.json).

![Model comparison table, the 19 percent confusion matrix, the precision–recall curve and per-mode recall.](img/ui-demo/model-performance.png)

*Figure 6.7. Model comparison and the cost-based evaluation from the project report.*

## 6.6 Demo walkthrough

The [team’s demo plan](../PLAN.md#8-demo-scenario--8-min) starts on the fleet, applies **Overheat** to CNC-03, inspects the prediction and twin, and follows a recommendation through work-order completion. The What-if power example and the model comparison close the walkthrough.

For the sample-mode rehearsal, use this sequence:

1. Open CNC-03 from the fleet, apply **Overheat** and watch the cooling margin, spindle speed and failure probability change. Open its **Digital twin** tab to show the same telemetry in the machine view.
2. Open **Recommendations**, select **Reduce load** for CNC-05, accept and follow the confirmation link. Assign a technician, set the order to **In progress**, then complete it. Back on the fleet, CNC-05 shows **OK** in the sample workflow.
3. In **What-if simulator**, keep spindle speed at 1,310 rpm and move torque from 52.3 to 70 Nm. Point out the power reference and the changed recommendation. Open **Models & data** to compare the selected model with the always-healthy baseline.

At the live rehearsal, verify that sensor ingest, recommendation creation, acceptance and completion use the deployed services. Check the projector layout at 1280 × 720 and the twin on the demo laptop. Take the final captures for this report after those checks pass.
