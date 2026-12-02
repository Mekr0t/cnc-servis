# CNC Servis screen wireframes

Open [the editable Excalidraw scene](cnc-servis.excalidraw) in Excalidraw. It contains six named desktop frames designed at 1280 × 720. The PNG exports below are ready to open in GitHub during the team sync. All values, users and company names in the frames are illustrative.

| Screen | Route | What to review |
| --- | --- | --- |
| [Fleet overview](fleet-overview.png) | `/` | Read the four fleet indicators, identify the most urgent machine and open its detail. |
| [Machine detail](machine-detail.png) | `/machines/:id` | Read the latest prediction and factors, compare telemetry with the threshold and switch the simulator scenario. The other tabs lead to recommendations, the digital twin and work order history. |
| [Recommendations](recommendations.png) | `/recommendations` | Filter by priority and status, compare the rationale and factors, then accept to create an order or reject with a note. |
| [Work orders](work-orders.png) | `/work-orders` | Filter the list, assign a technician, update status and complete an order. |
| [What-if simulator](what-if-simulator.png) | `/what-if` | Adjust the five numeric inputs and the quality variant in a machine context. Compare derived limits, probability, failure mode and the recommendation. |
| [Models & data](models-and-data.png) | `/models` | Inspect failure counts and speed versus torque. Compare algorithms with the dummy baseline and examine the selected model, threshold, confusion matrix and precision–recall curve. |

## Interaction notes

- Fleet and machine detail show the timestamp of the most recent data. In the application, refresh every five seconds and keep keyboard focus on the current control.
- Show a loading message on first load, an empty-state message when there are no results and a retry action when a request fails. During background refresh, keep the current content visible and show when it is stale.
- Keep priority and status text visible beside their colours. Show numeric values and units alongside sliders and provide a text or tabular alternative for charts.
- In the what-if screen, debounce prediction requests by 300 ms. Quality variant uses a discrete selector for L, M and H. Keep simulation controls separate from actions that save data.

## Team sync

- Martin verifies that the fleet, recommendation and work-order screens support the dispatcher's decisions and terminology.
- Roman verifies the model and dataset views, the threshold explanation, the treatment of failure modes and the what-if values and units.
- Record the team's decision and any requested changes in issue #12 after the sync.
