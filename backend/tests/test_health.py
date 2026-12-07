"""GET /api/v1/health (walking skeleton, ARCH-02).

Uses the real database from DATABASE_URL (the compose db, or the CI service).
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.main import app

URL = "/api/v1/health"


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def _use_model_dir(model_dir: Path) -> None:
    app.dependency_overrides[get_settings] = lambda: Settings(model_dir=model_dir)


def test_health_without_model(client: TestClient, tmp_path: Path) -> None:
    _use_model_dir(tmp_path)
    r = client.get(URL)
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "db": True, "model_version": None}


def test_health_reports_model_version(client: TestClient, tmp_path: Path) -> None:
    (tmp_path / "metadata.json").write_text(
        json.dumps({"version": "2026-12-09-rf-v1"}), encoding="utf-8"
    )
    _use_model_dir(tmp_path)
    assert client.get(URL).json()["model_version"] == "2026-12-09-rf-v1"


@pytest.mark.parametrize("content", ["{not json", "[]", '{"version": 3}'])
def test_health_ignores_invalid_metadata(
    client: TestClient, tmp_path: Path, content: str
) -> None:
    (tmp_path / "metadata.json").write_text(content, encoding="utf-8")
    _use_model_dir(tmp_path)
    r = client.get(URL)
    assert r.status_code == 200
    assert r.json()["model_version"] is None


class _DownSession:
    def execute(self, *args: object, **kwargs: object) -> None:
        raise OperationalError("SELECT 1", {}, Exception("connection refused"))


def test_health_when_db_is_down(client: TestClient, tmp_path: Path) -> None:
    _use_model_dir(tmp_path)
    app.dependency_overrides[get_db] = lambda: _DownSession()
    r = client.get(URL)
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "db": False, "model_version": None}
