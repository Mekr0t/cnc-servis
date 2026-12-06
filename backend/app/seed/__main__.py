"""python -m app.seed (called by entrypoint.sh after the migrations)."""

import logging

from app.seed import run

logging.basicConfig(level=logging.INFO)
run()
