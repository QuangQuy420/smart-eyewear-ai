"""Settings for the tests: every required value is set here, because CI has no `.env`.

The `TEST_*` addresses are for the integration tests, which are skipped without them.
"""
import os
from urllib.parse import urlsplit

_rabbitmq = urlsplit(os.environ.get("TEST_RABBITMQ_URL", "amqp://guest:guest@localhost:5672/"))

os.environ.update(
    DATABASE_URL=os.environ.get(
        "TEST_DATABASE_URL", "postgresql+asyncpg://app:app@localhost:5432/order_test"
    ),
    REDIS_URL=os.environ.get("TEST_REDIS_URL", "redis://localhost:6379"),
    PRODUCT_SERVICE_URL="http://product-service:3002",
    INTERNAL_API_KEY="test-internal-key",
    RABBITMQ_HOST=_rabbitmq.hostname or "localhost",
    RABBITMQ_PORT=str(_rabbitmq.port or 5672),
    RABBITMQ_USER=_rabbitmq.username or "guest",
    RABBITMQ_PASSWORD=_rabbitmq.password or "guest",
    SAGA_CHAOS_MODE="NONE",
    BACKGROUND_TASKS_ENABLED="false",
)
