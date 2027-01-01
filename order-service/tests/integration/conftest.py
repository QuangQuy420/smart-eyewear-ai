"""Fixtures on real PostgreSQL, Redis and RabbitMQ. They delete all data they find there."""
import os
from pathlib import Path

import pytest
from alembic.config import Config
from factories import FakeBroker, FakeProducts, make_product
from redis.asyncio import Redis
from sqlalchemy import make_url, text

from alembic import command
from app.core.config import SagaChaosMode, get_settings
from app.db.session import Base, create_engine, create_session_factory
from app.repositories.cart_store import CartStore
from app.services.cart_service import CartService
from app.services.checkout_service import CheckoutService

_VARIABLES = ("TEST_DATABASE_URL", "TEST_REDIS_URL", "TEST_RABBITMQ_URL")
_SERVICE_ROOT = Path(__file__).parents[2]


def pytest_collection_modifyitems(items):
    missing = [name for name in _VARIABLES if not os.environ.get(name)]
    if missing:
        skip = pytest.mark.skip(reason=f"not set: {', '.join(missing)}")
        for item in items:
            if Path(__file__).parent in item.path.parents:
                item.add_marker(skip)


@pytest.fixture(scope="session")
def _migrated_database():
    database = make_url(get_settings().DATABASE_URL).database or ""
    assert "test" in database, "TEST_DATABASE_URL must name a test database: its data is deleted"
    config = Config(_SERVICE_ROOT / "alembic.ini")
    config.set_main_option("script_location", str(_SERVICE_ROOT / "alembic"))
    command.upgrade(config, "head")


@pytest.fixture
async def session_factory(_migrated_database):
    engine = create_engine(get_settings().DATABASE_URL)
    # The settings row comes from the migration.
    tables = ", ".join(name for name in Base.metadata.tables if name != "reconciliation_settings")
    async with engine.begin() as connection:
        await connection.execute(text(f"TRUNCATE {tables} CASCADE"))
    yield create_session_factory(engine)
    await engine.dispose()


@pytest.fixture
async def redis():
    client = Redis.from_url(get_settings().REDIS_URL, decode_responses=True)
    await client.flushdb()
    yield client
    await client.aclose()


@pytest.fixture
def products():
    return FakeProducts(make_product())


@pytest.fixture
def broker():
    return FakeBroker()


@pytest.fixture
def carts(redis, products, broker):
    return CartService(CartStore(redis, expiration_days=7), products, broker)


@pytest.fixture
def checkout_service(session_factory, carts, products):
    return CheckoutService(session_factory, carts, products, SagaChaosMode.NONE)
