# 7. Added value

CNC Servis lets a dispatcher inspect how operating conditions affect maintenance recommendations and trace decisions back to the data. The telemetry simulator produces repeatable scenarios, What-if explores alternatives, and the digital twin connects the readings to the parts of the machine. SHAP provides local model context when the API returns it.

## 7.1 Fleet telemetry simulator

With simulated failures enabled (`SIM_FAILURES=true`), a sustained failure condition in an active scenario can take a machine offline and create a corrective P1 work order. This is the simulated-failure path described in the [fleet simulator specification](../SPEC.md#6-fleet-simulator-generator-roman-runner-samuel) and the [integration chapter follow-up](https://github.com/Mekr0t/cnc-servis/pull/76).

The fleet simulator supplies periodic readings for air temperature, process temperature, spindle speed, torque and accumulated tool wear. It reads each machine’s configured scenario and sends readings through the ingestion endpoint. The [simulator specification](../SPEC.md#6-fleet-simulator-generator-roman-runner-samuel) defines the normal profile and the **Overheat**, **Overload**, **Power** and **Tool wear** variants.

In the overheating scenario, the difference between process and air temperature narrows and spindle speed falls. The detail screen marks the **8.6 K** temperature-difference reference and **1,380 rpm** speed reference, so both conditions can be read alongside the prediction. The tool-wear scenario illustrates the hybrid design. A service rule uses a **200 min** tool-life limit to support tool replacement independently of the model’s performance on wear failures. The rationale for that rule is recorded in [ADR 0003](../adr/0003-hybrid-ml-and-rules.md).

### Generator design

The dataset has no machine identifier and no time axis (Chapter [2](02-data.md)), so a fleet of live machines cannot be taken from it. The generator (`backend/app/sim/generator.py`) produces readings for a fleet of 6 machines instead, and the runner posts them to the ingestion endpoint. The generator is a pure function of its state and an injected random number generator; the loop, the timestamps and the configuration belong to the runner ([SPEC section 6](../SPEC.md#6-fleet-simulator-generator-roman-runner-samuel)).

**Normal mode** is built to reproduce the statistics of the dataset:

- **Air temperature** is an AR(1) process around 300 K with coefficient 0.995 and noise standard deviation 0.2 K. Its stationary standard deviation is 2 K, the value observed in the data.
- **Process temperature** is the air temperature plus a mean offset ΔT of 10 K and a fluctuation with a standard deviation of 1 K. The fluctuation is the sum of an independent AR(1) part (coefficient 0.95) and a small negative coupling (-0.35) to the air deviation, so that warmer air gives a slightly smaller ΔT, as in the dataset. The coupling is specified in [SPEC section 6](../SPEC.md#6-fleet-simulator-generator-roman-runner-samuel); it was introduced to match the spread of the process temperature (1.484 K in the data).
- **Torque** is drawn from N(40; 10) Nm and clipped to at least 3 Nm.
- **Rotational speed** follows the torque: 1,540 - 16 × (torque - 40) rpm plus noise with a standard deviation of 80 rpm. This produces the strong negative speed-torque correlation of the dataset.
- **Tool wear** grows each cycle by 2, 3 or 5 min for the quality variants L, M and H (multiplied by the runner's `SIM_WEAR_SCALE`). Each machine starts with a random wear between 0 and 150 min, so the machines are not synchronised.

**Scenarios** do not switch the readings abruptly. Each of **Overheat**, **Overload** and **Power** has an intensity between 0 and 1 that closes 30 % of the remaining gap per cycle towards 1 while the scenario is active and towards 0 afterwards. All quantities are blended between the normal and the target regime with this weight, so the machine drifts into a fault and recovers gradually.

- **Overheat:** the air temperature rises by up to 3.5 K, the mean ΔT falls to 8.0 K with a quarter of the normal fluctuation, and the speed is pinned near 1,300 rpm. Both HDF conditions (ΔT below 8.6 K, speed below 1,380 rpm) are then met.
- **Overload:** the torque is drawn from N(60; 5) Nm, and the speed keeps following the torque. Tool wear multiplied by this torque approaches the overstrain limit, the OSF condition.
- **Power:** one of two branches is chosen with equal probability when the scenario starts: a torque near 70 Nm at about 1,450 rpm (power above 9,000 W) or a torque near 10 Nm at about 1,500 rpm (power below 3,500 W).
- **Tool wear:** the wear increment is multiplied by 10. This scenario has no blending, because wear only accumulates.

### Validation against AI4I 2020

The model is trained on the dataset, so the readings of a machine in normal mode should be indistinguishable from it in the inputs the model sees. `ml/src/sim_check.py` simulates 6 machines for 5,000 cycles each (seed 42) and compares the result with the 10,000 dataset rows. Table 7.1 gives the result, which is stored in `ml/reports/sim_check.json`.

| Quantity | AI4I 2020 | Simulator (normal mode) |
|---|---|---|
| Air temperature, mean / std (K) | 300.005 / 2.000 | 299.671 / 2.125 |
| Process temperature, mean / std (K) | 310.006 / 1.484 | 309.762 / 1.537 |
| Temperature difference ΔT, mean / std (K) | 10.001 / 1.001 | 10.091 / 1.036 |
| Rotational speed, mean / std (rpm) | 1538.8 / 179.3 | 1540.6 / 179.0 |
| Torque, mean / std (Nm) | 39.99 / 9.97 | 39.97 / 10.01 |
| Speed-torque correlation | -0.875 | -0.893 |

*Table 7.1. Normal-mode simulator compared with the dataset (the same comparison as Table 3.6).*

The means and standard deviations agree closely, and the speed-torque correlation is preserved. The largest deviation is the mean air temperature (299.671 K against 300.005 K): a process with a coefficient of 0.995 mixes slowly, so the mean of a finite run varies from run to run. In normal mode the model therefore receives inputs from the distribution it was trained on, and the probabilities on the fleet are meaningful as a demonstration of the model.

Two limits apply. First, agreement with the dataset says nothing about real machines, because AI4I is itself synthetic (Section 2.1). The comparison shows that the simulator is a plausible input for the model, not that the model's behaviour on it equals its behaviour in a workshop. Second, the scenarios deliberately leave the training distribution: they are meant to trigger alarms, not to match the dataset.

The AI4I failure-generation rules (ΔT below 8.6 K with a speed below 1,380 rpm, power outside the band from 3,500 to 9,000 W, overstrain limits, a random wear limit between 200 and 240 min) appear in the generator only as `failure_modes`, which creates simulated failures when the optional `SIM_FAILURES` setting is on. They are never model features or labels (Section 2.5), and a unit test enforces that `app.ml` does not import `app.sim`.

## 7.2 Digital twin

The procedural milling machine uses primitives for the bed, table, column, spindle head and tool. The spindle glow responds to the cooling margin and process temperature, the speed determines the scaled rotation, and the tool changes colour with wear. P1 or P2 recommendations add a spindle warning. Numeric values and priority are also displayed next to the machine.

The same view is used on the machine detail page and in What-if. The detail view reads the latest telemetry and open recommendation priority. The preview uses the currently entered values and takes priority from the corresponding prediction. The scene supports a 2D fallback, pause and the system preference for reduced motion.

Figure 7.1 shows the 2D fallback during the sample CNC-04 Overheat scenario. Completing the sample tool-replacement order resets the wear to zero and increments the tool-change count. On the live path, the simulator reads the updated sequence after a tool-replacement work order completes and resets wear for subsequent readings.

![Two-dimensional digital twin of CNC-04 showing a cooling warning, a P2 recommendation and spindle and tool readings.](img/ui-demo/digital-twin.png)

*Figure 7.1. Digital twin fallback during the sample Overheat scenario. The side panel gives the numeric readings and priority.*

## 7.3 What-if prediction

The What-if screen sends the selected inputs to the stateless `POST /api/v1/predict` endpoint after a **300 ms** pause. The resulting preview leaves machine history and work orders untouched. It allows a dispatcher to compare changes in power, temperature difference, strain and tool life before choosing a service action.

For the sample example in [Figure 6.5](06-ui-and-demo.md#64-what-if-simulator), spindle power equals torque multiplied by angular speed. At 1,310 rpm, raising torque from 52.3 to 70 Nm crosses the **9,000 W** reference. The sample preview changes from **72%** and a speed adjustment to **88%** and a spindle-drive inspection. These values come from the [frontend demonstration fixture](https://github.com/Mekr0t/cnc-servis/blob/34041e0381b78338c067cea314f6774286f46feb/frontend/src/api/what-if-mock.ts). On the live deployment the trained model and recommendation engine supply the result for the chosen inputs.

## 7.4 Explaining a prediction

When the API supplies SHAP factors, the machine detail and What-if views show the leading contributors to the current prediction. The machine-detail view pairs the sensor value and its unit with the signed contribution. For an overheating example, the dispatcher can compare the temperature difference and spindle speed with their reference lines, then read the recommendation rationale to see the proposed action and cost.

The [explainability specification](../SPEC.md#46-explainability-should) scopes the computation and output. The interface has separate empty messages for a prediction below the threshold and a prediction for which factors are unavailable.
### How the contributions are computed

The contributions are SHAP values (Lundberg and Lee), computed with the `TreeExplainer` for tree models (`backend/app/ml/explain.py`). A SHAP value splits the difference between the model's output for a row and its average output into one signed share per feature. The deployed model is a Random Forest wrapped in an isotonic calibration (Chapter [3](03-predictive.md)), which `TreeExplainer` cannot explain directly. The explainer therefore explains each inner forest fitted during the calibration and averages the class-1 values. The contributions are in units of the uncalibrated forest probability. Isotonic calibration is monotonic, so the ranking of the features is meaningful, but the contributions do not add up to the calibrated `failure_probability` shown next to them. They should therefore be read as relative influence, not as percentage points of probability.

As specified in [SPEC section 4.6](../SPEC.md#46-explainability-should), the API returns the 3 features with the largest positive contribution, only when the failure probability reaches the decision threshold (0.19). Below the threshold the field is empty. The factors are computed in one place for both the What-if `/predict` call and reading ingest. Ingest stores them with the prediction, so the machine detail shows the factors of the latest stored prediction. If SHAP is unavailable or fails, the explainer falls back to the global `feature_importances_` of the forest (method `importance`). These do not depend on the row, so the features are the same for every prediction. Explainability therefore never breaks a prediction; it can only become less specific.

The explanation is only useful if it describes the deployed model. `ml/src/explain_check.py` refits the winner with `random_state = 42` on the training split, and checks that the test PR-AUC (0.8696) and F1 (0.7943) equal the values in `metrics.json` within 0.0001. The same script then explains all 2,000 test rows and writes `ml/reports/shap.json`, from which all numbers below are taken. At the threshold 0.19, 73 of the test rows are flagged as failures.

### What the model relies on

Figure 7.2 summarises the results: the left panel ranks the features by their mean absolute contribution, and the right panel shows the mean signed contribution among the test rows that truly failed with each mode. The mode labels only group the rows for this report; they are never inputs of the model.

![Global SHAP importance and mean SHAP contribution per failure mode](img/ml/09_shap_importance.png)

*Figure 7.2. Left: mean absolute SHAP contribution per feature on the test set. Right: mean SHAP contribution per feature among the test rows with each failure mode (n = rows with that mode).*

Table 7.2 lists the global ranking. The three derived features (Section 2.3) take ranks 1, 4 and 5 of 9, and the raw speed and torque, from which they are computed, take ranks 2 and 3. The air and process temperatures taken alone contribute little (0.026 and 0.017), as does the quality variant (0.009): the model uses the temperature difference, not the temperature level. Tool wear is in sixth place; it is a strong signal only for part of the failures, as the per-mode results show.

| Rank | Feature | Mean \|SHAP\| |
|---|---|---|
| 1 | `power_w` | 0.103 |
| 2 | `rotational_speed_rpm` | 0.102 |
| 3 | `torque_nm` | 0.080 |
| 4 | `strain_min_nm` | 0.068 |
| 5 | `delta_t_k` | 0.065 |
| 6 | `tool_wear_min` | 0.062 |
| 7 | `air_temp_k` | 0.026 |
| 8 | `process_temp_k` | 0.017 |
| 9 | `variant_code` | 0.009 |

*Table 7.2. Mean absolute SHAP contribution per feature on the test set (2,000 rows), in units of forest probability.*

The more specific question is whether each derived feature surfaces for the failure mode it encodes. Table 7.3 ranks the feature among the 9 by its mean contribution within the mode, and gives the share of the flagged rows of that mode in which it is among the 3 returned factors. HDF is expected to show `delta_t_k`, PWF `power_w` and OSF `strain_min_nm`.

| Mode | Test rows | Expected feature | Mean contribution | Rank of 9 | Flagged rows | In top 3 |
|---|---|---|---|---|---|---|
| HDF | 29 | `delta_t_k` | 0.173 | 2 | 28 | 0.964 |
| PWF | 13 | `power_w` | 0.240 | 1 | 13 | 1.000 |
| OSF | 16 | `strain_min_nm` | 0.229 | 1 | 16 | 1.000 |
| TWF | 10 | `tool_wear_min` | 0.074 | 1 | 1 | - |

*Table 7.3. Whether the explanation names the feature that encodes the failure mode. The share in the last column is not reported for TWF, because only one TWF row is flagged.*

For PWF and OSF the answer is clear: the derived feature has the largest mean contribution, and it is among the three factors for every flagged row. For HDF `delta_t_k` ranks second, behind the rotational speed (0.181), and appears among the three factors in 27 of the 28 flagged rows. This is consistent with the mechanism of the mode, which depends on both a small temperature difference and a low speed (the references of 8.6 K and 1,380 rpm in Section 7.1). Both features are named, and the dispatcher can compare them with their reference lines. The explanations thus follow the rules that generate the failures, although the model never sees the rules or the mode labels (Section 2.5). Because power is the product of torque and speed, credit is shared between a derived feature and its inputs, so the ranking of correlated features should not be over-read.

TWF is the exception. `tool_wear_min` ranks first by mean contribution (0.074), but the contribution is small and only 1 of the 10 TWF test rows reaches the threshold and is flagged. This matches the low TWF recall of the model: in the data a tool fails at a random wear between 200 and 240 min, so the readings hold almost no information about which worn tool will fail. It is a property of the data and not a defect of the explainer, and it is the reason for the deterministic tool-life rule ([ADR 0003](../adr/0003-hybrid-ml-and-rules.md)).

SHAP explains the model, not the machine. A large contribution means that the model reacts to the feature, not that the feature caused a physical fault, and the results hold for a model trained on synthetic data (Section 2.1).

## 7.5 AI assistant

The assistant answers questions about the live system, for example which machine is most at risk or why a recommendation has priority P1. It is opened from the *Assistant* button in the side menu and works on every page. On a machine detail page the panel also sends that machine, so the answer can refer to it. The assistant is read-only: it cannot accept recommendations or change machines and work orders, and it points the dispatcher to the Recommendations and Work orders pages instead. It answers in English or Slovak, following the language of the question; this is decided by one rule in the system prompt (Slovak only if the user writes Slovak, never another language), and the page names stay in English as in the interface.

The data flow has two steps. For each question the API builds a snapshot of the current state from the existing services (fleet summary, open recommendations, work orders, model metrics, and the detail of the selected machine) and puts it into the system prompt. It then makes one call to the Groq language model API (the model `openai/gpt-oss-120b`, chosen after a live comparison on the project's data because it answered faster and kept the page names in English) and returns the answer together with the list of sources it was based on, which the panel shows under the answer. The conversation is not stored; the browser sends the history with every request.

We chose context injection over tool calling because the fleet has only 6 machines, so the whole snapshot fits in one prompt. This gives one model call per question, no loop of tool calls and a simple, testable implementation ([ADR 0005](../adr/0005-llm-assistant-groq.md)).

The assistant has limits. It needs a Groq API key on the server; without it the endpoint answers 503 and the panel says that the assistant is not configured. It answers only from the snapshot, so it cannot know anything outside it, and like any language model it can still misread the data, so the figures should be checked on the screens. The free tier of the provider allows 8,000 tokens per minute and the snapshot is sent with every question, so it is kept compact: machines, recommendations and work orders are sent as tables (the column names once, then one row of values per record), and values already stated in a recommendation's rationale are not repeated, which shrank the system prompt on the demo data from 5,614 to 3,473 characters. The system prompt also defines the domain abbreviations (for example HDF is a heat dissipation failure), because the model once expanded HDF wrongly; when the limit is hit, the panel reports it as a request to try again later. The snapshot is sent to a third party, but it contains only synthetic fleet data.
