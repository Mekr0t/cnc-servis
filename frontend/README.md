# CNC Servis frontend

Run with a current Node.js LTS release.

```sh
npm ci
npm run dev
```

Open <http://localhost:5173>. Vite's default development mode uses sample data and can run by itself. Changes made to a sample machine's scenario are reflected in its detail and in Fleet overview on the five-second refresh cycle. To connect to FastAPI on port 8000, use `npm run dev -- --mode live`. The built app always uses the live API.

Run `npm run gen:api` with FastAPI running to regenerate TypeScript types from `/openapi.json`. With the backend OpenAPI snapshot in the checkout, `npm run gen:api:snapshot` regenerates the same types without starting FastAPI.

The secured UI uses the contract proposed in ENG-11. Regenerate its type file with `npm exec -- openapi-typescript ../docs/openapi-secured.json -o src/api/secured-schema.d.ts`. After the secured FastAPI endpoints are available, generate from the reviewed live `/openapi.json` and reconcile any naming or schema differences before release. Run sign-in and role checks in live mode through the web entry point. The default sample mode opens the demo without credentials.

```sh
npm run typecheck
npm run lint
npm run build
docker build -t cnc-servis-web .
```

The nginx image serves the SPA on port 80. Set `API_UPSTREAM` to the backend origin if it differs from `http://api:8000`. The root Compose file wires this up after the backend services are available.

The sample fleet follows the OpenAPI shapes for `GET /api/v1/analytics/fleet` and `GET /api/v1/machines`.

## Machine detail demo

Open a machine from the fleet or go to `/machines/3`. In the sample dashboard, the detail starts in Normal mode. Choose Overheat and apply it. The sample telemetry responds on the five-second refresh cycle, and the failure probability rises over about one minute. The demo scenario is held in memory while the application tab stays open.

The machine detail fixture covers detail, history, scenario and machine-filtered recommendation and work-order responses.

## Dispatcher demo

1. Open **Recommendations** and select **Reduce load** for CNC-05.
2. Choose a technician and a planned time, accept the recommendation and follow the link to the new work order.
3. Set the order to **In progress**, save the change and complete it. Return to the fleet and check that CNC-05 is now **OK**.

A rejection needs a non-blank note. The sample workflow holds its changes in memory until the app reloads. Live mode uses the documented dispatcher endpoints. Confirm their fixture responses against the API when issue #21 is available.


## What-if demo

Open **What-if simulator** and leave the default context and inputs. The sample starts with a cooling recommendation. With spindle speed at 1,310 rpm, raise torque from 52.3 Nm to 70 Nm. Power crosses 9,000 W and the preview shows a higher failure probability and a spindle-drive recommendation. **Reset inputs** returns to the original scenario.

Machine context is optional. The temperature controls use °C and the request uses K. Live mode sends only a stateless `POST /api/v1/predict` after 300 ms without input changes. The sample preview is illustrative. Verify model output and database non-persistence with the API in #18.

## Models & data

The **Models & data** screen uses independent requests to `GET /api/v1/analytics/dataset` and `GET /api/v1/models`. The development fixtures retain the observations and scores read by the page from the [dataset export](https://github.com/Mekr0t/cnc-servis/blob/0516e7e2b98d7931b6aae5ad5e927dd9d5f8e819/ml/reports/eda.json) and [training report](https://github.com/Mekr0t/cnc-servis/blob/625579ecd33e7a211226e88209dc578c6582e617/ml/reports/metrics.json). They are only loaded in sample mode; confirm the response shapes with the live API when #18 is available.

The training report evaluates candidates at the comparison threshold and the selected model at the cost-based threshold. The report exposes the selected candidate's comparison precision–recall curve. The chart marks the candidate's comparison operating point. The confusion matrix shows the cost-based evaluation.

## Digital twin demo

1. Open **CNC-04**, select **Digital twin**, and apply **Overheat** from the scenario control. In Sample data mode, the spindle becomes warmer and the cooling margin drops below the HDF reference as the reading changes.
2. Open **Work orders**, select the tool replacement on CNC-04 and complete it. Back in the digital twin, the tool turns green, the wear reading resets, and the tool-change count increases.
3. On **What-if simulator**, change tool wear and air temperature. The preview uses the input readings immediately and shows recommendation priority when the prediction returns.

The 3D view uses WebGL 2 and loads only when a twin is visible to the app. A 2D diagram is available on devices without WebGL 2 and via **Use 2D view**. Both views provide the same textual readings. Motion can be paused and follows the system's reduced-motion preference.
