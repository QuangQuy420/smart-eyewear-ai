"""FastAPI entrypoint: builds the services, runs the background work and mounts the routers."""
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from redis.asyncio import Redis
from redis.asyncio.retry import Retry
from redis.backoff import NoBackoff

from app.core.config import Settings, get_settings
from app.core.exception_handlers import UnexpectedErrorMiddleware, register_exception_handlers
from app.core.request_context import RequestContextMiddleware, configure_logging
from app.db.session import SessionFactory, create_engine, create_session_factory
from app.jobs import idempotency_cleanup, reconciliation
from app.jobs.idempotency_cleanup import IdempotencyCleanupJob
from app.jobs.outbox_relay import OutboxRelay
from app.jobs.periodic import PeriodicJob
from app.jobs.reconciliation import ReconciliationJob
from app.messaging.broker import Broker
from app.messaging.consumers import register_consumers
from app.repositories.cart_store import CartStore
from app.repositories.product_client import ProductClient
from app.routers import admin, carts, internal, orders
from app.routers.dependencies import Services
from app.services.cart_service import CartService
from app.services.checkout_service import CheckoutService
from app.services.order_service import OrderService
from app.services.saga_log_service import SagaLogService
from app.services.settings_service import SettingsService

_REDIS_TIMEOUT_SECONDS = 3


def _build_services(
    settings: Settings,
    session_factory: SessionFactory,
    redis: Redis,
    http: httpx.AsyncClient,
    broker: Broker,
) -> Services:
    products = ProductClient(http)
    cart_service = CartService(CartStore(redis, settings.CART_EXPIRATION_DAYS), products, broker)
    return Services(
        carts=cart_service,
        checkout=CheckoutService(session_factory, cart_service, products, settings.SAGA_CHAOS_MODE),
        orders=OrderService(session_factory, settings.SAGA_CHAOS_MODE),
        saga_logs=SagaLogService(session_factory),
        settings=SettingsService(session_factory),
    )


def _build_jobs(
    settings: Settings, session_factory: SessionFactory, broker: Broker, services: Services
) -> list[PeriodicJob]:
    relay = OutboxRelay(session_factory, broker, settings)
    reconciler = ReconciliationJob(session_factory, services.settings, settings.SAGA_CHAOS_MODE)
    cleanup = IdempotencyCleanupJob(session_factory)
    return [
        PeriodicJob("outbox-relay", relay.run, settings.OUTBOX_POLL_INTERVAL_MS / 1000),
        PeriodicJob("reconciliation", reconciler.run, reconciliation.WAKE_UP_SECONDS),
        PeriodicJob("idempotency-cleanup", cleanup.run, idempotency_cleanup.INTERVAL_SECONDS),
    ]


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    engine = create_engine(settings.DATABASE_URL)
    session_factory = create_session_factory(engine)
    redis = Redis.from_url(
        settings.REDIS_URL,
        decode_responses=True,
        socket_timeout=_REDIS_TIMEOUT_SECONDS,
        socket_connect_timeout=_REDIS_TIMEOUT_SECONDS,
        # A repeated SET NX after a lost answer would find its own lock.
        retry=Retry(NoBackoff(), 0),
    )
    http = httpx.AsyncClient(
        base_url=settings.PRODUCT_SERVICE_URL, timeout=settings.PRODUCT_SERVICE_TIMEOUT_SECONDS
    )
    broker = Broker(settings)
    services = _build_services(settings, session_factory, redis, http, broker)
    app.state.services = services
    register_consumers(broker, session_factory, services.carts, settings)
    jobs = _build_jobs(settings, session_factory, broker, services)

    # Nothing here waits for the database or the broker: each part connects, and reconnects, in the
    # background.
    if settings.BACKGROUND_TASKS_ENABLED:
        broker.start()
        for job in jobs:
            job.start()

    yield

    # The jobs first, because the relay publishes through the broker.
    for job in jobs:
        await job.stop()
    await broker.stop()
    await http.aclose()
    await redis.aclose()
    await engine.dispose()


configure_logging()

app = FastAPI(title="order-service", lifespan=lifespan, redirect_slashes=False)
app.add_middleware(UnexpectedErrorMiddleware)
# Added last, so it runs first: the error responses need the language and the request id.
app.add_middleware(RequestContextMiddleware)
register_exception_handlers(app)
for router in (carts.router, orders.router, admin.router, internal.router):
    app.include_router(router)


@app.get("/health", tags=["health"])
async def health() -> dict[str, str]:
    """Liveness for Docker. Does not touch the database, Redis or the broker."""
    return {"status": "ok"}
