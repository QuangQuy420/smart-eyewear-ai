"""Async SQLAlchemy engine and session factory.

Rule for the whole service: one unit of work uses at most one pooled connection, and it never waits
for product-service, Redis or the broker while it holds that connection. Nobody can therefore hold
one connection while waiting for a second one, so the pool cannot deadlock.

The only exception to the second part is the outbox relay: it keeps its row locks while the broker
confirms the batch, which pins one connection for up to OUTBOX_CONFIRM_TIMEOUT_MS. The pool covers
that one, the two scheduled jobs, the consumers (see the prefetch counts in `app/messaging`) and
still leaves connections for HTTP requests. The maximum (15) stays under PgBouncer's
`default_pool_size` (20), with room for the migration connection at startup.
"""
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

SessionFactory = async_sessionmaker[AsyncSession]


class Base(DeclarativeBase):
    """Declarative base of the ORM models (see `app/db/models.py`)."""


def create_engine(database_url: str) -> AsyncEngine:
    return create_async_engine(
        database_url,
        pool_size=10,
        max_overflow=5,
        pool_timeout=10,
        pool_pre_ping=True,
        # Seconds. Without them, a lost network connection would block a background loop forever.
        connect_args={"timeout": 10, "command_timeout": 30},
    )


def create_session_factory(engine: AsyncEngine) -> SessionFactory:
    return async_sessionmaker(bind=engine, expire_on_commit=False)
