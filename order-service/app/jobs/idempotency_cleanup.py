"""Deletes expired `Idempotency-Key` rows. Checkout ignores them already; this keeps the table
small."""
import logging

from app.core.clock import utc_now
from app.db.session import SessionFactory
from app.repositories.idempotency_repository import IdempotencyRepository

logger = logging.getLogger(__name__)

INTERVAL_SECONDS = 3600


class IdempotencyCleanupJob:
    def __init__(self, session_factory: SessionFactory) -> None:
        self._session_factory = session_factory

    async def run(self) -> None:
        async with self._session_factory.begin() as session:
            deleted = await IdempotencyRepository(session).delete_expired(utc_now())
        if deleted:
            logger.info("Deleted %d expired idempotency keys", deleted)
