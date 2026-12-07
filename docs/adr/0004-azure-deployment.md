# ADR 0004 — Azure deployment

- **Status:** accepted (first deployed on 2026-12-07)
- **Date:** 2026-12-01
- **Decider:** Samuel Šarkan (architect)

## Context

The system must later run deployed on Azure, not only locally. Local development stays on Docker Compose (ADR 0001). The team has an Azure for Students subscription with limited credit, 4 people and ~3 weeks, so the hosted setup must be cheap, simple and reproducible, and it should reuse the images we already build.

## Decision

- **Azure Container Apps** (one Consumption environment) running the same images as Compose:
  - `web`: nginx + built SPA, external ingress (HTTPS, port 80). The nginx proxy target is configurable via the env var `API_UPSTREAM` (envsubst through the official nginx image `templates/`); the default is `http://api:8000` locally and `https://` + the FQDN of the `api` app on Azure.
  - `api`: FastAPI, external ingress on port 8000 (Swagger for the demo), min replicas 1 during the demo period. The entrypoint still runs `alembic upgrade head` + seed.
  - `simulator`: the same backend image, no ingress, exactly 1 replica; `API_URL` points to the api app. On Azure it runs with `SIM_TICK_SECONDS=15` and is stopped (scale to 0 / `SIM_ENABLED=false`) when we are not demoing.
  - `trainer` is **not** deployed. Training stays local via `docker compose --profile train run --rm trainer`, and the artifacts are committed in `ml/artifacts/current/`.
- **Model artifacts baked into the api image** (`COPY ml/artifacts/current /models/current`) instead of the Compose bind mount. The backend image build context therefore becomes the repo root (`context: .`, `dockerfile: backend/Dockerfile`). Compose may keep the bind mount as a dev override. Fallback if the artifacts get too big: an Azure Files volume.
- **Azure Database for PostgreSQL – Flexible Server**, PostgreSQL 16, Burstable B1ms, 32 GB. TLS is required, so `DATABASE_URL` gets `?sslmode=require`; the firewall allows Azure services. The server is stopped when not in use.
- **Azure Container Registry** (Basic) for the images.
- **Secrets** (DB password / `DATABASE_URL`) exist only as Container Apps secrets, never in the repo.
- **CD:** GitHub Actions workflow `.github/workflows/deploy.yml` (manual `workflow_dispatch`, later also on push to `main`): build → push to ACR → `az containerapp update`. Authentication via an OIDC federated credential (no long-lived secret).
- **Provisioning:** an idempotent az CLI script `infra/azure/deploy.sh` + `infra/azure/README.md` (resource group `rg-cnc-servis`, apps in Germany West Central, database in Denmark East: a policy of the student subscription allows five regions, and only Denmark East could create the B1ms server).
- **Subscription and cost:** Azure for Students credit. Rough cost: PostgreSQL B1ms ≈ $13–15/month, ACR Basic ≈ $5/month, Container Apps mostly within the monthly free grant. The resource group is deleted after grading.
- **New env vars** (documented in SPEC §8 and `.env.example`): `API_UPSTREAM` (web, default `http://api:8000`). `DATABASE_URL` may be set directly (overrides the composition from `POSTGRES_*`), which is needed on Azure.

## Alternatives considered

- *App Service with multi-container*: Docker Compose support is being retired.
- *AKS*: too complex and costly for 4 students and 3 weeks.
- *Azure Container Instances*: no managed ingress or revisions; Compose integration is retired.
- *Static Web Apps for the frontend*: possible, but the nginx container keeps parity with local Compose and the `/api` proxy.

## Consequences

- CORS is unnecessary in production because `web` proxies `/api` (same origin).
- DB retention matters more (simulator data volume on a small server).
- The clean-clone test also includes an Azure deploy.
- The demo can run from the public URL, with local Compose as a backup.
- The credit is limited: stop PostgreSQL and the simulator when not demoing, and delete the resource group after grading.
