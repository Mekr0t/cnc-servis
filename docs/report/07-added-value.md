# 7. Added value

CNC Servis lets a dispatcher inspect how operating conditions affect maintenance recommendations and trace decisions back to the data. The telemetry simulator produces repeatable scenarios, What-if explores alternatives, and the digital twin connects the readings to the parts of the machine. SHAP provides local model context when the API returns it.

## 7.1 Fleet telemetry simulator

With simulated failures enabled (`SIM_FAILURES=true`), a sustained failure condition in an active scenario can take a machine offline and create a corrective P1 work order. This is the simulated-failure path described in the [fleet simulator specification](../SPEC.md#6-fleet-simulator-generator-roman-runner-samuel) and the [integration chapter follow-up](https://github.com/Mekr0t/cnc-servis/pull/76).

The fleet simulator supplies periodic readings for air temperature, process temperature, spindle speed, torque and accumulated tool wear. It reads each machine’s configured scenario and sends readings through the ingestion endpoint. The [simulator specification](../SPEC.md#6-fleet-simulator-generator-roman-runner-samuel) defines the normal profile and the **Overheat**, **Overload**, **Power** and **Tool wear** variants.

In the overheating scenario, the difference between process and air temperature narrows and spindle speed falls. The detail screen marks the **8.6 K** temperature-difference reference and **1,380 rpm** speed reference, so both conditions can be read alongside the prediction. The tool-wear scenario illustrates the hybrid design. A service rule uses a **200 min** tool-life limit to support tool replacement independently of the model’s performance on wear failures. The rationale for that rule is recorded in [ADR 0003](../adr/0003-hybrid-ml-and-rules.md).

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

The [explainability specification](../SPEC.md#46-explainability-should) scopes the computation and output. The interface has separate empty messages for a prediction below the threshold and a prediction for which factors are unavailable. The treatment of SHAP in stored prediction history is tracked in [PR #54](https://github.com/Mekr0t/cnc-servis/pull/54).
