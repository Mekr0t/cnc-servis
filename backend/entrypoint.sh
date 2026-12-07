#!/bin/sh
# Entrypoint of the api image: migrate and seed the DB, then run the command.
# The simulator uses the same image with RUN_MIGRATIONS=false (it never touches the DB).
set -eu

if [ "${RUN_MIGRATIONS:-true}" = "true" ]; then
  alembic upgrade head
  python -m app.seed
fi

exec "$@"
