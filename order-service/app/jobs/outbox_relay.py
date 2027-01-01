"""Publishes the events of the transactional outbox (ADR 0003).

Delivery is at least once: when the broker has a message but the SENT update cannot be committed,
the next run sends it again with the same message id.
"""
import asyncio
import json
import logging
from datetime import timedelta

from sqlalchemy import update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utc_now
from app.core.config import Settings
from app.core.i18n import Message
from app.db.enums import OutboxStatus, SagaLogLevel, SagaLogStage, SagaParty
from app.db.models import Order, OutboxEvent
from app.db.session import SessionFactory
from app.messaging.broker import Broker, PublishFailed
from app.messaging.topology import RETRIED_UNTIL_SENT, STOCK_RELEASE_REQUESTED
from app.repositories.order_repository import OrderRepository
from app.repositories.outbox_repository import OutboxRepository
from app.services.saga_writer import AGGREGATE_BEHAVIOR, AGGREGATE_ORDER, saga_log

logger = logging.getLogger(__name__)

_CONNECT_WAIT_SECONDS = 3
_MAX_BACKOFF_SECONDS = 60
_MAX_ERROR_LENGTH = 1000


class OutboxRelay:
    def __init__(self, session_factory: SessionFactory, broker: Broker, settings: Settings) -> None:
        self._session_factory = session_factory
        self._broker = broker
        self._batch_size = settings.OUTBOX_BATCH_SIZE
        self._max_attempts = settings.OUTBOX_MAX_ATTEMPTS
        self._confirm_timeout = settings.OUTBOX_CONFIRM_TIMEOUT_MS / 1000

    async def run(self) -> None:
        """Publish one batch of due events."""
        # Before the transaction, so that a short reconnect does not cost the events an attempt and
        # no connection waits for it. When the broker stays away, every due event counts a failure.
        await self._broker.wait_connected(_CONNECT_WAIT_SECONDS)
        # The row locks are held until the commit, so another instance cannot send the same events.
        async with self._session_factory.begin() as session:
            batch = await OutboxRepository(session).lock_due_batch(utc_now(), self._batch_size)
            # All at once: one slow confirm must not delay the rest.
            errors = await asyncio.gather(*(self._publish(event) for event in batch))
            # Only now, when the broker has answered: this may lock order rows.
            for event, error in zip(batch, errors, strict=True):
                if error is None:
                    event.status = OutboxStatus.SENT
                    event.sent_at = utc_now()
                else:
                    await self._record_failure(session, event, error)

    async def _publish(self, event: OutboxEvent) -> str | None:
        """Returns the error, or None when the broker has the message."""
        try:
            await self._broker.publish(
                event.exchange,
                event.routing_key,
                json.dumps(event.payload, ensure_ascii=False).encode(),
                str(event.id),
                self._confirm_timeout,
            )
        except PublishFailed as exc:
            logger.warning(
                "Cannot publish outbox event %s (%s): %s", event.id, event.routing_key, exc
            )
            return str(exc)
        return None

    async def _record_failure(self, session: AsyncSession, event: OutboxEvent, error: str) -> None:
        event.attempts += 1
        event.last_error = error[:_MAX_ERROR_LENGTH]
        never_give_up = event.routing_key in RETRIED_UNTIL_SENT
        if event.attempts >= self._max_attempts and not never_give_up:
            logged = await self._tell_order(session, event, "saga.eventFailed")
            # A release is given up only when the order remembers that it is still missing:
            # otherwise nobody would send it again and the reserved stock would be lost.
            if logged or event.routing_key != STOCK_RELEASE_REQUESTED:
                event.status = OutboxStatus.FAILED
                return
        if never_give_up and event.attempts == self._max_attempts:
            await self._tell_order(session, event, "saga.eventStillRetrying")
        event.next_attempt_at = utc_now() + backoff(event.attempts)

    async def _tell_order(self, session: AsyncSession, event: OutboxEvent, key: str) -> bool:
        """Write the failure to the saga log of the order, and ask the reconciliation job for a new
        stock release if that is the event that failed. Returns whether this was saved.

        It runs in a savepoint of the batch transaction: an error here does not undo the batch, and
        no second connection is needed."""
        logger.error(
            "Outbox event %s (%s) of %s failed %d times: %s",
            event.id,
            event.routing_key,
            event.aggregate_id,
            event.attempts,
            event.last_error,
        )
        # Both kinds of events have the order id as aggregate id.
        if event.aggregate_type not in (AGGREGATE_ORDER, AGGREGATE_BEHAVIOR):
            return True
        try:
            async with session.begin_nested():
                if not await OrderRepository(session).exists(event.aggregate_id):
                    return True
                if event.routing_key == STOCK_RELEASE_REQUESTED:
                    # The new version makes a concurrent writer of this order load it again.
                    await session.execute(
                        update(Order)
                        .where(Order.id == event.aggregate_id)
                        .values(
                            stock_release_pending=True,
                            version=Order.version + 1,
                            updated_at=utc_now(),
                        )
                        .execution_options(synchronize_session=False)
                    )
                session.add(
                    saga_log(
                        event.aggregate_id,
                        SagaLogStage.OUTBOX_FAILED,
                        Message(key, {"event": event.routing_key}),
                        SagaParty.ORDER_SERVICE,
                        level=SagaLogLevel.WARN,
                        error_detail=event.last_error,
                        retry_count=event.attempts,
                    )
                )
            return True
        except SQLAlchemyError:
            logger.exception("Cannot save the failure of outbox event %s", event.id)
            return False


def backoff(attempts: int) -> timedelta:
    """1 s, 2 s, 4 s... up to 60 s."""
    return timedelta(seconds=min(2 ** min(attempts - 1, 30), _MAX_BACKOFF_SECONDS))
