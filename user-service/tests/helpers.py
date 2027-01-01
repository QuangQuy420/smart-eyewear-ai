"""Helpers of the tests that use a real database."""
import uuid
from dataclasses import dataclass

from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import text

from app.db.session import get_engine

PASSWORD = "Passw0rd1"


def execute(client: TestClient, sql: str, **params: object) -> None:
    """Runs SQL on the event loop of the app, where its connection pool lives."""

    async def run() -> None:
        async with get_engine().begin() as connection:
            await connection.execute(text(sql), params)

    client.portal.call(run)


@dataclass
class Account:
    id: str
    username: str
    email: str
    headers: dict[str, str]


def login(client: TestClient, identifier: str, password: str = PASSWORD) -> dict[str, str]:
    """The `Authorization` header of a new session."""
    response = client.post(
        "/api/v1/auth/login", json={"identifier": identifier, "password": password}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['data']['accessToken']}"}


def register(client: TestClient) -> Account:
    username = f"user_{uuid.uuid4().hex[:12]}"
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"{username}@example.com",
            "username": username,
            "password": PASSWORD,
            "fullName": "Test User",
        },
    )
    assert response.status_code == 201, response.text
    user = response.json()["data"]
    return Account(user["id"], username, user["email"], login(client, username))


def error_code(response: Response) -> str:
    return response.json()["error"]["code"]
