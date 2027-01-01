"""A request uses at most one pooled connection, and none while bcrypt runs."""
from collections.abc import AsyncIterator
from concurrent.futures import ThreadPoolExecutor

import bcrypt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.db.session import get_db_session
from app.main import app
from tests.helpers import PASSWORD, Account, register


@pytest.fixture
def one_connection_engine(client: TestClient):
    """A second connection in one request would wait for itself and fail after 5 s."""
    engine = create_async_engine(
        get_settings().DATABASE_URL, pool_size=1, max_overflow=0, pool_timeout=5
    )
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    async def get_session() -> AsyncIterator[AsyncSession]:
        async with sessions() as session:
            yield session

    app.dependency_overrides[get_db_session] = get_session
    yield engine
    app.dependency_overrides.clear()
    client.portal.call(engine.dispose)


def test_requests_work_with_a_pool_of_one(
    client: TestClient, admin: Account, one_connection_engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    in_use_during_bcrypt: list[int] = []

    def recorded(function):
        def call(*args):
            in_use_during_bcrypt.append(one_connection_engine.pool.checkedout())
            return function(*args)

        return call

    monkeypatch.setattr(bcrypt, "hashpw", recorded(bcrypt.hashpw))
    monkeypatch.setattr(bcrypt, "checkpw", recorded(bcrypt.checkpw))

    user = register(client)
    address = {"receiverName": "An", "receiverPhone": "0901234567", "address": "1 Le Loi"}
    responses = [
        client.post("/api/v1/addresses", json=address, headers=user.headers),
        client.get("/api/v1/users", headers=admin.headers),
        client.get("/api/v1/roles", headers=admin.headers),
        client.put(
            "/api/v1/users/change-password",
            json={"currentPassword": PASSWORD, "newPassword": "NewPassw0rd"},
            headers=user.headers,
        ),
    ]
    assert [response.status_code for response in responses] == [200] * 4
    assert in_use_during_bcrypt == [0] * 4

    with ThreadPoolExecutor(8) as pool:
        statuses = list(
            pool.map(
                lambda _: client.get("/api/v1/users/me", headers=admin.headers).status_code,
                range(24),
            )
        )
    assert set(statuses) == {200}
