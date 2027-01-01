"""Application configuration, loaded once from the environment (mirrors `.env.example`)."""
from enum import StrEnum
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class SagaChaosMode(StrEnum):
    """Fault injection for manual tests of the checkout saga. `NONE` has no effect."""

    NONE = "NONE"
    # `stock.reserve.requested` is skipped as if it had been sent: the order stays PENDING and the
    # reconciliation job retries it until it gives up.
    STUCK_STOCK_RESERVE = "STUCK_STOCK_RESERVE"
    # The same for `payment.create.requested`: the order stays AWAITING_PAYMENT.
    STUCK_PAYMENT = "STUCK_PAYMENT"
    # Every saga reply fails until the broker moves it to the dead-letter queue.
    FORCE_DEAD_LETTER = "FORCE_DEAD_LETTER"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    DATABASE_URL: str

    REDIS_URL: str
    CART_EXPIRATION_DAYS: int = Field(default=7, ge=1)

    PRODUCT_SERVICE_URL: str
    PRODUCT_SERVICE_TIMEOUT_SECONDS: float = 5.0

    # Shared secret for `/internal/*`. Empty = every internal call is rejected.
    INTERNAL_API_KEY: str

    RABBITMQ_HOST: str
    RABBITMQ_PORT: int = 5672
    RABBITMQ_USER: str = "guest"
    RABBITMQ_PASSWORD: str = "guest"

    # `x-delivery-limit` of both quorum queues. RabbitMQ refuses to declare an existing queue with
    # another value: delete the queue first to change it.
    SAGA_QUEUE_DELIVERY_LIMIT: int = Field(default=10, ge=1)
    SAGA_CHAOS_MODE: SagaChaosMode = SagaChaosMode.NONE

    # How long a bank-transfer (SEPAY) order holds its stock while waiting for the money.
    PAYMENT_TRANSFER_TIMEOUT_MINUTES: int = Field(default=15, ge=1)

    OUTBOX_POLL_INTERVAL_MS: int = Field(default=1000, ge=1)
    OUTBOX_BATCH_SIZE: int = Field(default=50, ge=1)
    OUTBOX_MAX_ATTEMPTS: int = Field(default=20, ge=1)
    OUTBOX_CONFIRM_TIMEOUT_MS: int = Field(default=5000, ge=1)

    # RabbitMQ connection, outbox relay and scheduled jobs. Router tests turn them off.
    BACKGROUND_TASKS_ENABLED: bool = True


@lru_cache
def get_settings() -> Settings:
    return Settings()
