# Verify the secured demo

Use a reviewed build with the secured backend (PR #95), account UI (#89), and machine management UI (#91). The secured smoke test reuses the HTTP and polling helpers from `scripts/smoke_test.py` and adds authorization, archival and session checks. Run it on a disposable demo database. It registers one machine, completes a work order, archives the machine, and disables the disposable dispatcher it creates. If the run stops early, inspect that machine and any open work order before repeating.

## Clean Compose checkout

Use a checkout that includes the secured backend, frontend and smoke tests.

```powershell
git clone https://github.com/Mekr0t/cnc-servis.git cnc-servis-secured-check
Set-Location cnc-servis-secured-check
git rev-parse HEAD
Copy-Item .env.example .env
```

Set `AUTH_ENABLED=true` in the local `.env` file and set `SIMULATOR_TOKEN` to a random secret of at least 32 characters. `TRUSTED_ORIGINS` defaults to the local web and Vite addresses. Keep credentials out of Git and test evidence. Stop any other stack using the configured ports before starting this stack.

```powershell
docker compose --project-name cnc-secured-check config --quiet
docker compose --project-name cnc-secured-check up --build -d
docker compose --project-name cnc-secured-check ps
docker compose --project-name cnc-secured-check exec api python -m app.accounts create ADMIN_USERNAME
```

Check that the run uses a fresh Compose volume and that the web, API, database and simulator are running. Replace `ADMIN_USERNAME` with the username you want to provision. The operator command prompts for a password of at least 12 characters.

```powershell
python scripts/secured_smoke_test.py --web http://localhost:8080 --admin ADMIN_USERNAME
```

Use the browser at the same web origin. Sign in as an administrator using the keyboard, create a dispatcher account, open the active fleet and register a machine. Edit it and confirm it is available in the active fleet. In a separate browser context, sign in as the dispatcher and open `/accounts` directly. Confirm the access-denied screen, then use an active machine's scenario controls. Verify the archive conflict on an open work order and, after completion, confirm the record remains visible through **Archived machines**. Disable the dispatcher from the admin context and confirm their next request returns to sign-in. Test session expiry by opening a deep link, waiting for the configured session to end, then signing in and verifying the original route.

## Reviewed Azure deployment

Coordinate the deployed revision, demo window, credentials and shutdown with Samuel (#23, #33). Use the nginx **web** host. Confirm that the deployment reports the reviewed revision and the simulator is running before making writes. Run the same automated and browser checks using HTTPS.

```powershell
python scripts/secured_smoke_test.py --web https://REVIEWED_WEB_HOST --admin ADMIN_USERNAME
```

## Evidence

Record the Git revision or deployment revision, timestamp, environment, and each PASS or failure from the script. Record the browser results separately. Include the failing request's status or the observed UI text, with credentials, cookies and tokens removed.

| Environment | Result for ENG-14 |
|---|---|
| Clean Compose | Pending on a reviewed build with sign-in enabled. |
| Reviewed Azure demo | Pending on a reviewed deployment with sign-in enabled. See [Azure deployment](../infra/azure/README.md). |
