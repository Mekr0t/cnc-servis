# Azure deployment

`deploy.sh` runs the same containers as Docker Compose on Azure Container Apps, with a managed PostgreSQL server ([ADR 0004](../../docs/adr/0004-azure-deployment.md), [SPEC §8.1](../../docs/SPEC.md)). Everything is in one resource group, `rg-cnc-servis`.

## Before the first run

1. Install the [Azure CLI](https://learn.microsoft.com/cli/azure/install-azure-cli) and start Docker Desktop.
2. Run `az login` and choose the subscription **Azure for Students**. You need the role Owner, because the script assigns a role to the identity that pulls the images.

On Windows, run the commands in Git Bash.

## Commands

| Command | What it does |
|---|---|
| `bash infra/azure/deploy.sh plan` | Shows what would be created and what it costs. Changes nothing |
| `bash infra/azure/deploy.sh up` | Creates what is missing, builds and pushes the images of the **checked-out commit**, deploys them. Repeat it to deploy a new version |
| `bash infra/azure/deploy.sh release` | Builds, pushes and deploys the checked-out commit, but creates nothing. GitHub Actions runs this |
| `bash infra/azure/deploy.sh github` | Once: allows GitHub Actions to deploy, see below |
| `bash infra/azure/deploy.sh status` | Prints the URLs and the state of every part |
| `bash infra/azure/deploy.sh stop` | Stops the database and the apps. **Run it after every demo** |
| `bash infra/azure/deploy.sh start` | Starts them again. Run it at least 10 minutes before a demo |
| `bash infra/azure/deploy.sh destroy` | Deletes the whole resource group after you type its name. Run it after grading |

To check a deployment end to end (it changes demo data):

```bash
python scripts/smoke_test.py --api https://<web host>/api/v1
```

## Deployment from GitHub Actions

The workflow [`deploy.yml`](../../.github/workflows/deploy.yml) deploys:

- **automatically**, after every push to `main` that passed CI;
- **by hand**: GitHub → Actions → Deploy → Run workflow, on the branch `main`. This also runs the demo scenario, which changes the demo data.

It never starts a stopped deployment, so a merge cannot spend the credit unnoticed. While the database is stopped, an automatic run does nothing and a manual run fails.

The owner of the subscription sets it up once with `bash infra/azure/deploy.sh github`, which needs the [GitHub CLI](https://cli.github.com/). The command creates the identity `id-cnc-github` and the repository secrets `AZURE_CLIENT_ID`, `AZURE_TENANT_ID` and `AZURE_SUBSCRIPTION_ID`. These are identifiers, not passwords: only a workflow on `main` of our repository can log in with them (OIDC). The identity can push images and manage the apps, but it cannot start, stop or delete the database.

To take the access away again:

```bash
az identity delete -g rg-cnc-servis -n id-cnc-github
```

## After the demo and after grading

1. **After every demo:** `deploy.sh stop`. About $0.31 a day remains for storage and the registry.
2. **Once a week:** `deploy.sh status`, because Azure starts a stopped database again after 7 days.
3. **After grading:** `deploy.sh destroy`, then delete the three `AZURE_*` secrets in GitHub.

The spending is in the Azure portal under Cost Management, with a delay of about a day. The remaining credit is at <https://www.microsoftazuresponsorships.com/Balance>.

## Good to know

- **Region:** our subscription only allows Germany West Central, Switzerland North, Denmark East, Belgium Central and Norway East. No single one of them gave us everything: on 7 Dec 2026 only Denmark East could create the small PostgreSQL server, and Denmark East has no Container Apps. So the apps are in Germany West Central and the database in Denmark East. For the first `up` in other regions, set `AZURE_LOCATION` and `AZURE_DB_LOCATION`. The region is part of the database server name, so set the same values for every later command.
- **Images are built locally**, not by ACR Tasks, which student subscriptions usually cannot use.
- **The model is part of the api image.** After retraining, commit the artifacts and run `up` again.
- **Database password:** the script generates it and stores it only as a secret of the `api` app. Nobody needs to know it.
- **The database accepts connections from any Azure service** (ADR 0004), protected by the password and TLS.
- **Sign-in** comes with ARCH-14 (SPEC §3). Until it is deployed, anyone with the URL can change the demo data, which is another reason to stop it after a demo. After it is deployed:
  - Create the first admin: `az containerapp exec -g rg-cnc-servis -n api --command "python -m app.accounts create NAME"`.
  - For the demo scenario in GitHub Actions, create a dispatcher called `smoke` in the app and store its password as the repository secret `SMOKE_PASSWORD`.
  - The token of the simulator needs no care: the script generates it.
- **A stopped PostgreSQL server starts again by itself after 7 days**, so check `status` from time to time.

## When something fails

| Problem | What to do |
|---|---|
| `up` stopped half-way | Run it again, it continues where it stopped |
| `RequestDisallowedByAzure` or `...ByPolicy` | The region is not allowed, see above |
| `location is restricted`, `SkuNotAvailable` or `RegionalAllocationFailed` for PostgreSQL | The region does not offer this server to us now, try another `AZURE_DB_LOCATION` |
| The app is not healthy | `az containerapp logs show -g rg-cnc-servis -n api --tail 100` |
| Pulling the image is unauthorized | The new role is not effective yet, wait a minute and run `up` again |
