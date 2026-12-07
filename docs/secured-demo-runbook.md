# Verify the secured demo

Use the reviewed, integrated revisions for accounts and sessions (#88, #89) and machine management (#90, #91). Keep the clean-clone and smoke checks from #32 (PR #75). The secured smoke test reuses the ARCH-10 HTTP and polling helpers and adds authorization, archival and session checks. Run it on a disposable demo database. It registers one machine, completes a work order, archives the machine, and disables the disposable dispatcher it creates. If the run stops early, inspect that machine and any open work order before repeating.

## Clean Compose checkout

Use a checkout that includes the secured backend, frontend and smoke tests.

```powershell
git clone https://github.com/Mekr0t/cnc-servis.git cnc-servis-secured-check
Set-Location cnc-servis-secured-check
git rev-parse HEAD
Copy-Item .env.example .env
```

Configure the simulator secret using the secured backend's environment instructions and provision an administrator at the step specified by its operator instructions. Keep those credentials out of Git and test evidence. Stop any other stack using the configured ports before starting this stack.

```powershell
docker compose --project-name cnc-secured-check config --quiet
docker compose --project-name cnc-secured-check up --build -d
docker compose --project-name cnc-secured-check ps
```

Check that the run uses a fresh Compose volume and that the web, API, database and simulator are running.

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
| Clean Compose | Pending. The local Docker Linux engine was unavailable and the secured backend dependencies were open at preparation time. |
| Reviewed Azure demo | Pending. A reviewed deployment containing #88 and #90 was unavailable at preparation time. |
