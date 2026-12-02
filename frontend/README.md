# CNC Servis frontend

Run with a current Node.js LTS release.

```sh
npm ci
npm run dev
```

Open <http://localhost:5173>. Vite's default development mode uses the health fixture and can run by itself. To connect to FastAPI on port 8000, use `npm run dev -- --mode live`. The built app always uses the live API.

Run `npm run gen:api` with FastAPI running to regenerate TypeScript types from `/openapi.json`. Until the full API contract is available, `npm run gen:api:mock` regenerates types from the checked-in health fixture.

```sh
npm run typecheck
npm run lint
npm run build
docker build -t cnc-servis-web .
```

The nginx image serves the SPA on port 80. Set `API_UPSTREAM` to the backend origin if it differs from `http://api:8000`. The root Compose file wires this up after the backend services are available.
