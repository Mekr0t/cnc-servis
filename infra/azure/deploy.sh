#!/usr/bin/env bash
# Azure deployment of CNC Servis (ADR 0004, SPEC §8.1). See README.md.
#
#   bash infra/azure/deploy.sh plan     what would be created and the cost; changes nothing
#   bash infra/azure/deploy.sh up       create what is missing, build, push and deploy
#   bash infra/azure/deploy.sh release  deploy the checked-out commit to what `up` created
#   bash infra/azure/deploy.sh github   let GitHub Actions run `release` (once)
#   bash infra/azure/deploy.sh status   URLs and the state of every part
#   bash infra/azure/deploy.sh stop     stop the DB and the apps (saves credit)
#   bash infra/azure/deploy.sh start    start them again before a demo
#   bash infra/azure/deploy.sh destroy  delete the resource group (asks first)
#
# Idempotent: `up` can be repeated. Needs az (logged in), docker and git; works in
# Git Bash on Windows. It only ever touches the resource group $RG.
set -euo pipefail
export MSYS_NO_PATHCONV=1 # Git Bash would rewrite /subscriptions/... arguments
cd "$(dirname "${BASH_SOURCE[0]}")/../.."

RG=rg-cnc-servis
TAG=project=cnc-servis
# Azure for Students allows only a few regions (a policy of the subscription), and
# not all of them accept a new PostgreSQL server; see README.md.
LOCATION=${AZURE_LOCATION:-germanywestcentral}
DB_LOCATION=${AZURE_DB_LOCATION:-denmarkeast}
ENVIRONMENT=cae-cnc-servis
IDENTITY=id-cnc-servis
GITHUB_IDENTITY=id-cnc-github
GITHUB_REPO=Mekr0t/cnc-servis
DB_NAME=cnc
DB_USER=cncadmin
PROVIDERS=(Microsoft.App Microsoft.ContainerRegistry Microsoft.DBforPostgreSQL Microsoft.ManagedIdentity)

log() { printf '\n==> %s\n' "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
azq() { az "$@" --only-show-errors -o tsv | tr -d '\r'; } # az on Windows prints CRLF
azrun() { az "$@" --only-show-errors -o none; }
app_exists() { [ -n "$(azq containerapp list -g $RG --query "[?name=='$1'].name")" ]; }
app_fqdn() { azq containerapp show -g $RG -n "$1" --query properties.configuration.ingress.fqdn; }
db_exists() { [ -n "$(azq postgres flexible-server list -g $RG --query "[?name=='$PG'].name")" ]; }
db_state() { azq postgres flexible-server show -g $RG -n "$PG" --query state; }
# The simulator runner arrives with ARCH-08; without it the app is skipped.
has_simulator() { [ -f backend/app/sim/runner.py ]; }

init() {
  command -v az >/dev/null || die "the Azure CLI (az) is not installed"
  SUBSCRIPTION=$(azq account show --query id) || die "run: az login"
  # ACR and PostgreSQL names are global, so they get a suffix from the subscription.
  local suffix
  suffix=$(printf %s "$SUBSCRIPTION" | sha256sum | cut -c1-6)
  ACR=cncservis$suffix
  # With the region: a failed create blocks the name for the other regions.
  PG=psql-cnc-$DB_LOCATION-$suffix
}

require_group() {
  [ "$(azq group exists -n $RG)" = true ] || die "$RG does not exist: run '$0 up' first"
  # Never stop or delete a group this script did not create.
  [ "$(azq group show -n $RG --query tags.project)" = cnc-servis ] || die "$RG has no tag $TAG"
}

plan() {
  cat <<PLAN
Subscription   $(azq account show --query name)
Resource group $RG ($LOCATION, database in $DB_LOCATION), exists: $(azq group exists -n $RG)

Created by 'up'                                    Approx. cost (USD, list prices)
  PostgreSQL  $PG, B1ms, 32 GB   0.62/day (storage alone 0.14 when stopped)
  Registry    $ACR, Basic             0.17/day
  Container Apps environment, no Log Analytics      0
  api         0.5 vCPU, 1 GiB, 1 replica            0.40-1.30/day
  web         0.25 vCPU, 0.5 GiB, scales to 0       only while used
  simulator   0.25 vCPU, 0.5 GiB, 1 replica         0.20-0.65/day
  Managed identity (pulls the images)               0
Container Apps have a monthly free grant on top. Azure for Students may also cover
the B1ms server. 'stop' leaves about 0.31/day, 'destroy' leaves nothing.
PLAN
}

provision() {
  local p
  for p in "${PROVIDERS[@]}"; do
    if [ "$(azq provider show -n "$p" --query registrationState)" != Registered ]; then
      log "Registering $p"
      azrun provider register -n "$p" --wait
    fi
  done

  if [ "$(azq group exists -n $RG)" = true ]; then
    require_group
  else
    log "Resource group $RG ($LOCATION)"
    azrun group create -n $RG -l "$LOCATION" --tags $TAG
  fi

  if [ -z "$(azq acr list -g $RG --query "[?name=='$ACR'].name")" ]; then
    log "Container registry $ACR"
    azrun acr create -g $RG -n "$ACR" -l "$LOCATION" --sku Basic --admin-enabled false --tags $TAG
  fi
  ACR_ID=$(azq acr show -g $RG -n "$ACR" --query id)
  ACR_SERVER=$(azq acr show -g $RG -n "$ACR" --query loginServer)

  if [ -z "$(azq identity list -g $RG --query "[?name=='$IDENTITY'].name")" ]; then
    log "Managed identity $IDENTITY"
    azrun identity create -g $RG -n $IDENTITY -l "$LOCATION" --tags $TAG
  fi
  IDENTITY_ID=$(azq identity show -g $RG -n $IDENTITY --query id)
  local principal
  principal=$(azq identity show -g $RG -n $IDENTITY --query principalId)
  if [ -z "$(azq role assignment list --scope "$ACR_ID" --query "[?principalId=='$principal' && roleDefinitionName=='AcrPull'].id")" ]; then
    log "Role AcrPull on the registry"
    azrun role assignment create --assignee-object-id "$principal" \
      --assignee-principal-type ServicePrincipal --role AcrPull --scope "$ACR_ID"
    sleep 30 # role assignments take a moment to become effective
  fi

  DB_PASSWORD=
  if ! db_exists; then
    log "PostgreSQL $PG in $DB_LOCATION (takes about 5 minutes)"
    DB_PASSWORD=Cnc1$(openssl rand -hex 20)
    # 0.0.0.0 = the firewall rule "allow Azure services" (ADR 0004).
    azrun postgres flexible-server create -g $RG -n "$PG" -l "$DB_LOCATION" --version 16 \
      --tier Burstable --sku-name Standard_B1ms --storage-size 32 --storage-auto-grow Disabled \
      --zonal-resiliency Disabled --backup-retention 7 --public-access 0.0.0.0 \
      --admin-user $DB_USER --admin-password "$DB_PASSWORD" --tags $TAG --yes
  fi
  start_db
  if [ -z "$(azq postgres flexible-server db list -g $RG --server-name "$PG" --query "[?name=='$DB_NAME'].name")" ]; then
    azrun postgres flexible-server db create -g $RG --server-name "$PG" -n $DB_NAME
  fi

  if [ -z "$(azq containerapp env list -g $RG --query "[?name=='$ENVIRONMENT'].name")" ]; then
    log "Container Apps environment $ENVIRONMENT (takes a few minutes)"
    azrun containerapp env create -g $RG -n $ENVIRONMENT -l "$LOCATION" --logs-destination none --tags $TAG
  fi
}

# The part of `up` that GitHub Actions may do (deploy.yml): no new resources.
release() {
  require_group
  app_exists api || die "nothing is deployed yet: run '$0 up' first"
  [ "$(db_state)" = Ready ] || die "the database is $(db_state): run '$0 start' first"
  DB_PASSWORD=
  ACR_SERVER=$(azq acr show -g $RG -n "$ACR" --query loginServer)
  IDENTITY_ID=$(azq identity show -g $RG -n $IDENTITY --query id)
  build_push
  deploy_apps
  wait_healthy
  status
}

# grant PRINCIPAL ROLE SCOPE
grant() {
  if [ -z "$(azq role assignment list --scope "$3" --query "[?principalId=='$1' && roleDefinitionName=='$2'].id")" ]; then
    log "Role $2"
    azrun role assignment create --assignee-object-id "$1"       --assignee-principal-type ServicePrincipal --role "$2" --scope "$3"
  fi
}

# OIDC: a workflow on the branch main of $GITHUB_REPO may log in as $GITHUB_IDENTITY,
# which can only push images, change the apps and assign the runtime identity $IDENTITY
# to them (Reader, Container Apps Contributor, AcrPush, Managed Identity Operator).
# No password is stored anywhere.
github() {
  require_group
  command -v gh >/dev/null || die "the GitHub CLI (gh) is not installed"
  if [ -z "$(azq identity list -g $RG --query "[?name=='$GITHUB_IDENTITY'].name")" ]; then
    log "Managed identity $GITHUB_IDENTITY"
    azrun identity create -g $RG -n $GITHUB_IDENTITY -l "$LOCATION" --tags $TAG
  fi
  local subject principal rg_id identity_id
  # The prefix differs by repository (repo:owner/name or the one with numeric ids).
  subject=$(gh api "repos/$GITHUB_REPO/actions/oidc/customization/sub" --jq ".sub_claim_prefix // \"repo:$GITHUB_REPO\"")
  azrun identity federated-credential create -g $RG --identity-name $GITHUB_IDENTITY -n github-main     --issuer https://token.actions.githubusercontent.com     --subject "$subject:ref:refs/heads/main" --audiences api://AzureADTokenExchange

  principal=$(azq identity show -g $RG -n $GITHUB_IDENTITY --query principalId)
  rg_id=$(azq group show -n $RG --query id)
  grant "$principal" Reader "$rg_id"
  grant "$principal" "Container Apps Contributor" "$rg_id"
  grant "$principal" AcrPush "$(azq acr show -g $RG -n "$ACR" --query id)"
  # Updating an app assigns the runtime identity to it (LinkedAuthorizationFailed otherwise).
  identity_id=$(azq identity show -g $RG -n $IDENTITY --query id)
  grant "$principal" "Managed Identity Operator" "$identity_id"

  log "GitHub secrets"
  azq identity show -g $RG -n $GITHUB_IDENTITY --query clientId | gh secret set AZURE_CLIENT_ID -R $GITHUB_REPO
  azq account show --query tenantId | gh secret set AZURE_TENANT_ID -R $GITHUB_REPO
  azq account show --query id | gh secret set AZURE_SUBSCRIPTION_ID -R $GITHUB_REPO
}

build_push() {
  # A dirty tree gets its own tag, so a tag without a suffix is always that commit.
  local version
  version=$(git rev-parse --short HEAD)
  [ -z "$(git status --porcelain)" ] || version=$version-dirty-$(date +%H%M%S)
  API_IMAGE=$ACR_SERVER/cnc-api:$version
  WEB_IMAGE=$ACR_SERVER/cnc-web:$version
  [ -f ml/artifacts/current/model_binary.joblib ] || die "no model in ml/artifacts/current (it is baked into the image)"

  log "Building $version"
  docker build --platform linux/amd64 -f backend/Dockerfile --target api -t "$API_IMAGE" .
  docker build --platform linux/amd64 -t "$WEB_IMAGE" frontend
  log "Pushing to $ACR_SERVER"
  azrun acr login -n "$ACR"
  docker push -q "$API_IMAGE"
  docker push -q "$WEB_IMAGE"
}

# create_app NAME IMAGE [options]: an app that pulls with the managed identity
create_app() {
  local name=$1 image=$2
  shift 2
  azrun containerapp create -g $RG -n "$name" --environment $ENVIRONMENT --image "$image" \
    --user-assigned "$IDENTITY_ID" --registry-server "$ACR_SERVER" --registry-identity "$IDENTITY_ID" \
    --max-replicas 1 --tags $TAG "$@"
}

deploy_apps() {
  # Sign-in (ARCH-14): the api and the simulator share a token. It is generated
  # once and lives only in their secrets; an api without sign-in ignores it.
  local domain token= sim_env
  domain=$(azq containerapp env show -g $RG -n $ENVIRONMENT --query properties.defaultDomain)
  if app_exists api; then
    token=$(azq containerapp secret list -g $RG -n api --show-values --query "[?name=='simulator-token'].value")
  fi
  token=${token:-$(openssl rand -hex 32)}
  sim_env=SIMULATOR_TOKEN=secretref:simulator-token

  log "App api"
  if app_exists api; then
    # The DB password lives only in this app's secret; an update keeps it.
    [ -z "$DB_PASSWORD" ] || azrun containerapp secret set -g $RG -n api --secrets "database-url=$(database_url)"
    azrun containerapp secret set -g $RG -n api --secrets "simulator-token=$token"
    azrun containerapp update -g $RG -n api --image "$API_IMAGE" --min-replicas 1       --set-env-vars $sim_env "TRUSTED_ORIGINS=https://web.$domain"
  else
    if [ -z "$DB_PASSWORD" ]; then
      # The server is there but the app with the secret is not: set a new password.
      DB_PASSWORD=Cnc1$(openssl rand -hex 20)
      azrun postgres flexible-server update -g $RG -n "$PG" --admin-password "$DB_PASSWORD" --yes
    fi
    create_app api "$API_IMAGE" --ingress external --target-port 8000 --min-replicas 1 \
      --cpu 0.5 --memory 1.0Gi \
      --secrets "database-url=$(database_url)" "simulator-token=$token"       --env-vars DATABASE_URL=secretref:database-url $sim_env "TRUSTED_ORIGINS=https://web.$domain"
  fi
  local api
  api=https://$(app_fqdn api)

  log "App web"
  if app_exists web; then
    azrun containerapp update -g $RG -n web --image "$WEB_IMAGE" --set-env-vars "API_UPSTREAM=$api"
  else
    create_app web "$WEB_IMAGE" --ingress external --target-port 80 --min-replicas 0 \
      --cpu 0.25 --memory 0.5Gi --env-vars "API_UPSTREAM=$api"
  fi

  if has_simulator; then
    log "App simulator"
    if app_exists simulator; then
      azrun containerapp secret set -g $RG -n simulator --secrets "simulator-token=$token"
      azrun containerapp update -g $RG -n simulator --image "$API_IMAGE" --min-replicas 1         --set-env-vars $sim_env
    else
      # By path: az cannot pass an argument that starts with a dash (python -m ...).
      create_app simulator "$API_IMAGE" --min-replicas 1 --cpu 0.25 --memory 0.5Gi \
        --command python --args app/sim/runner.py \
        --secrets "simulator-token=$token"         --env-vars PYTHONPATH=/app "API_URL=$api/api/v1" SIM_TICK_SECONDS=15 $sim_env
    fi
  fi
}

database_url() {
  printf 'postgresql+psycopg://%s:%s@%s.postgres.database.azure.com:5432/%s?sslmode=require' \
    "$DB_USER" "$DB_PASSWORD" "$PG" "$DB_NAME"
}

start_db() {
  if [ "$(db_state)" = Stopped ]; then
    log "Starting PostgreSQL"
    azrun postgres flexible-server start -g $RG -n "$PG"
  fi
}

wait_healthy() {
  local url i
  url=https://$(app_fqdn web)/api/v1/health
  log "Waiting for $url"
  for i in $(seq 1 40); do
    # Through web, so this also checks the nginx proxy.
    if curl -fsS --max-time 20 "$url" 2>/dev/null; then
      echo
      return
    fi
    sleep 10
  done
  die "not healthy; see: az containerapp logs show -g $RG -n api --tail 100"
}

status() {
  require_group
  if db_exists; then echo "PostgreSQL  $(db_state)"; fi
  azq containerapp list -g $RG \
    --query "[].join('  ', [name, properties.provisioningState, properties.template.containers[0].image])"
  if app_exists web; then
    echo "Application https://$(app_fqdn web)"
    echo "Swagger     https://$(app_fqdn api)/docs"
  fi
}

# set_min_replicas N: api and simulator (web always scales to 0 by itself)
set_min_replicas() {
  local name
  for name in simulator api; do
    if app_exists $name; then azrun containerapp update -g $RG -n $name --min-replicas "$1"; fi
  done
}

init
case "${1:-}" in
plan) plan ;;
up)
  docker info >/dev/null 2>&1 || die "Docker is not running"
  provision
  build_push
  deploy_apps
  wait_healthy
  status
  ;;
release) release ;;
github) github ;;
status) status ;;
stop)
  require_group
  log "Stopping"
  set_min_replicas 0
  if [ "$(db_state)" = Ready ]; then azrun postgres flexible-server stop -g $RG -n "$PG"; fi
  echo "Stopped. Azure starts a stopped PostgreSQL server again after 7 days."
  ;;
start)
  require_group
  start_db
  set_min_replicas 1
  wait_healthy
  status
  ;;
destroy)
  require_group
  az resource list -g $RG --query "[].{name:name, type:type}" -o table
  read -r -p "This deletes everything above, the database included. Type $RG to confirm: " answer
  [ "$answer" = $RG ] || die "not confirmed, nothing deleted"
  azrun group delete -n $RG --yes --no-wait
  echo "Deletion started."
  ;;
*)
  sed -n '2,14p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
  exit 1
  ;;
esac
