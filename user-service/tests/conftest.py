"""Settings for every test, and the fixtures of the tests that need a database.

All settings are forced: CI has no `.env`, and a local one must not change the results. Tests that
use `client` need `TEST_DATABASE_URL` and are skipped without it. The schema of that database is
dropped first, so its name must contain "test".
"""
import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "")

os.environ["DATABASE_URL"] = (
    TEST_DATABASE_URL or "postgresql+asyncpg://app:app@localhost:5432/no_database"
)
# Base64 of 32 bytes.
os.environ["JWT_SECRET"] = "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY="
os.environ["JWT_EXPIRES_IN"] = "1h"
os.environ["INTERNAL_API_KEY"] = "test-internal-key"
os.environ["LOG_LEVEL"] = "DEBUG"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import make_url  # noqa: E402

from app.main import app  # noqa: E402
from tests.helpers import Account, execute, login, register  # noqa: E402


@pytest.fixture(scope="session")
def _migrated_client() -> Iterator[TestClient]:
    if not TEST_DATABASE_URL:
        pytest.skip("TEST_DATABASE_URL is not set")
    if "test" not in (make_url(TEST_DATABASE_URL).database or ""):
        pytest.fail("the database in TEST_DATABASE_URL is wiped: its name must contain 'test'")

    with TestClient(app, raise_server_exceptions=False) as client:
        execute(client, "DROP SCHEMA public CASCADE")
        execute(client, "CREATE SCHEMA public")
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=Path(__file__).parent.parent,
            check=True,
        )
        yield client


@pytest.fixture
def client(_migrated_client: TestClient) -> TestClient:
    return _migrated_client


@pytest.fixture
def user(client: TestClient) -> Account:
    return register(client)


@pytest.fixture
def admin(client: TestClient) -> Account:
    headers = login(client, "admin", "Admin@123")
    me = client.get("/api/v1/users/me", headers=headers).json()["data"]
    return Account(me["userId"], me["username"], me["email"], headers)
