"""Pytest configuration using isolated temporary SQLite database per session."""

from __future__ import annotations

import os
import tempfile

import pytest
from fastapi.testclient import TestClient

# Force isolated test DB and demo mode BEFORE importing app modules
_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp.close()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp.name}"
os.environ["AEGIS_MODE"] = "demo"
os.environ["REDIS_ENABLED"] = "false"
os.environ["RATE_LIMIT_PER_MINUTE"] = "10000"
os.environ["JWT_SECRET_KEY"] = "test-secret-key-for-aegis-unit-tests-at-least-32-chars"

from app.database.seed import seed_database  # noqa: E402
from app.database.session import SessionLocal, init_db  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def setup_test_db():
    init_db()
    with SessionLocal() as db:
        seed_database(db)
    yield
    try:
        os.unlink(_tmp.name)
    except OSError:
        pass


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


def login_token(client: TestClient, email: str, password: str) -> str:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


@pytest.fixture()
def admin_headers(client: TestClient) -> dict[str, str]:
    tok = login_token(client, "admin@aegis.local", "AegisAdmin!2026")
    return {"Authorization": f"Bearer {tok}"}


@pytest.fixture()
def manager_headers(client: TestClient) -> dict[str, str]:
    tok = login_token(client, "manager@aegis.local", "AegisManager!2026")
    return {"Authorization": f"Bearer {tok}"}


@pytest.fixture()
def analyst_headers(client: TestClient) -> dict[str, str]:
    tok = login_token(client, "analyst@aegis.local", "AegisAnalyst!2026")
    return {"Authorization": f"Bearer {tok}"}
