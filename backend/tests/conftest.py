"""Tests use their own database: ``<name>_test`` next to the DATABASE_URL one.

The dev DB keeps its data and the running simulator never collides with the
tests. Set before the app is imported, because the settings are cached. A URL
whose database already ends with ``_test`` (CI) is used as it is.

Sign-in is off, so that the other tests need no session; test_auth.py turns it on.
"""

from __future__ import annotations

import os

from sqlalchemy.engine import make_url

from app.core.config import Settings

_url = make_url(os.environ.get("DATABASE_URL") or Settings().database_url)
if _url.database and not _url.database.endswith("_test"):
    _url = _url.set(database=f"{_url.database}_test")
os.environ["AUTH_ENABLED"] = "false"
os.environ["DATABASE_URL"] = _url.render_as_string(hide_password=False)
