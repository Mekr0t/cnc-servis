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
| `bash infra/azure/deploy.sh status` | Prints the URLs and the state of every part |
| `bash infra/azure/deploy.sh stop` | Stops the database and the apps. **Run it after every demo** |
| `bash infra/azure/deploy.sh start` | Starts them again. Run it at least 10 minutes before a demo |
| `bash infra/azure/deploy.sh destroy` | Deletes the whole resource group after you type its name. Run it after grading |

To check a deployment end to end (it changes demo data):

```bash
python scripts/smoke_test.py --api https://<web host>/api/v1
```

## Good to know

- **Region:** our subscription only allows Germany West Central, Switzerland North, Denmark East, Belgium Central and Norway East. Of these, Germany West Central and Norway East offer it no PostgreSQL ("The location is restricted") and Denmark East no Container Apps. The default is `switzerlandnorth`. Another one: `AZURE_LOCATION=belgiumcentral bash infra/azure/deploy.sh up`.
- **Images are built locally**, not by ACR Tasks, which student subscriptions usually cannot use.
- **The model is part of the api image.** After retraining, commit the artifacts and run `up` again.
- **Database password:** the script generates it and stores it only as a secret of the `api` app. Nobody needs to know it.
- **The database accepts connections from any Azure service** (ADR 0004), protected by the password and TLS.
- **The API has no login**, so anyone with the URL can change the demo data. This is another reason to stop it after a demo.
- **A stopped PostgreSQL server starts again by itself after 7 days**, so check `status` from time to time.

## When something fails

| Problem | What to do |
|---|---|
| `up` stopped half-way | Run it again, it continues where it stopped |
| `RequestDisallowedByAzure` or `...ByPolicy` | The region is not allowed, see above |
| The app is not healthy | `az containerapp logs show -g rg-cnc-servis -n api --tail 100` |
| Pulling the image is unauthorized | The new role is not effective yet, wait a minute and run `up` again |
