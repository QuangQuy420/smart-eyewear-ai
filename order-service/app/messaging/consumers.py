"""Message handlers. The delivery rules (ack, requeue, dead-letter) are in `broker.py`."""
import json
import logging
from typing import Any, TypeVar
from uuid import UUID

from aio_pika.abc import AbstractIncomingMessage
from pydantic import BaseModel, ValidationError
from redis.exceptions import RedisError
from sqlalchemy.orm.exc import StaleDataError

from app.core.config import SagaChaosMode, Settings
from app.core.errors import AppError
from app.core.i18n import Message
from app.db.enums import SagaLogLevel, SagaLogStage, SagaParty
from app.db.session import SessionFactory
from app.messaging import topology
from app.messaging.broker import Broker, MalformedMessage, RequeueNow
from app.repositories.order_repository import OrderRepository
from app.schemas.events import ProductChanged, SagaReply
from app.services.cart_service import CartService
from app.services.saga_replies import SagaReplyHandler
from app.services.saga_writer import SagaWriter, saga_log

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

# Messages handled at the same time. A message uses at most one database connection, so these
# numbers count against the pool in `app/db/session.py`.
_SAGA_PREFETCH = 4
_DEAD_LETTER_PREFETCH = 1
_PRODUCT_PREFETCH = 2

# The order changed between our read and our write: read it again. Conflicts are rare and short, so
# a few tries are enough before the message goes back to the queue.
_CONFLICT_TRIES = 3


class SagaReplyConsumer:
    def __init__(
        self, session_factory: SessionFactory, carts: CartService, settings: Settings
    ) -> None:
        self._session_factory = session_factory
        self._carts = carts
        self._chaos_mode = settings.SAGA_CHAOS_MODE
        self._transfer_timeout_minutes = settings.PAYMENT_TRANSFER_TIMEOUT_MINUTES

    async def handle(self, message: AbstractIncomingMessage) -> None:
        if self._chaos_mode is SagaChaosMode.FORCE_DEAD_LETTER:
            raise RequeueNow("chaos mode FORCE_DEAD_LETTER")
        reply = _parse(SagaReply, message.body)
        for remaining in reversed(range(_CONFLICT_TRIES)):
            try:
                await self._apply(message.routing_key or "", reply)
                return
            except StaleDataError:
                if not remaining:
                    raise
                logger.info("Order %s changed meanwhile, trying again", reply.order_id)

    async def _apply(self, routing_key: str, reply: SagaReply) -> None:
        async with self._session_factory.begin() as session:
            order = await OrderRepository(session).get(reply.order_id)
            if order is None:
                logger.warning("Ignoring %s for unknown order %s", routing_key, reply.order_id)
                return
            handler = SagaReplyHandler(
                SagaWriter(session, self._chaos_mode), self._transfer_timeout_minutes
            )
            ordered_variant_ids = handler.apply(order, routing_key, reply)
        if ordered_variant_ids:
            await self._clean_cart(order.user_id, ordered_variant_ids)

    async def _clean_cart(self, user_id: UUID, variant_ids: list[UUID]) -> None:
        # After the commit, because Redis cannot roll back. A failure must not redeliver a payment
        # that is already confirmed.
        try:
            await self._carts.remove_items(user_id, variant_ids)
        except (AppError, RedisError, ValidationError) as exc:
            logger.warning("Cannot remove ordered items from the cart of %s: %s", user_id, exc)


class DeadLetterConsumer:
    """Makes dead saga messages of all services visible. It never sends them again."""

    def __init__(self, session_factory: SessionFactory) -> None:
        self._session_factory = session_factory

    async def handle(self, message: AbstractIncomingMessage) -> None:
        routing_key, count = _first_death(message)
        logger.warning(
            "Dead-lettered saga message: routing key %s, %d redeliveries, body %r",
            routing_key,
            count,
            message.body[:2000],
        )
        order_id = _order_id(message.body)
        if order_id is None:
            return
        text = Message("saga.deadLettered", {"event": routing_key, "count": count})
        async with self._session_factory.begin() as session:
            if await OrderRepository(session).exists(order_id):
                session.add(
                    saga_log(
                        order_id,
                        SagaLogStage.DEAD_LETTERED,
                        text,
                        SagaParty.MESSAGE_BROKER,
                        SagaParty.ORDER_SERVICE,
                        level=SagaLogLevel.WARN,
                        error_detail=text,
                    )
                )


class ProductEventConsumer:
    """Keeps the carts in step with product changes made by admins."""

    def __init__(self, carts: CartService) -> None:
        self._carts = carts

    async def handle(self, message: AbstractIncomingMessage) -> None:
        event = _parse(ProductChanged, message.body)
        if event.product_id is None:
            logger.warning("Ignoring %s without a productId", message.routing_key)
            return
        await self._carts.sync_product(event.product_id)


def register_consumers(
    broker: Broker, session_factory: SessionFactory, carts: CartService, settings: Settings
) -> None:
    broker.consume(
        topology.SAGA_QUEUE,
        SagaReplyConsumer(session_factory, carts, settings).handle,
        _SAGA_PREFETCH,
    )
    broker.consume(
        topology.SAGA_DLQ, DeadLetterConsumer(session_factory).handle, _DEAD_LETTER_PREFETCH
    )
    broker.consume(topology.PRODUCT_QUEUE, ProductEventConsumer(carts).handle, _PRODUCT_PREFETCH)


def _parse(model: type[T], body: bytes) -> T:
    try:
        return model.model_validate_json(body)
    except ValidationError as exc:
        raise MalformedMessage(str(exc)) from exc


def _first_death(message: AbstractIncomingMessage) -> tuple[str, int]:
    """Original routing key and number of redeliveries, from the broker's `x-death` header."""
    try:
        death: Any = message.headers["x-death"][0]
        return str(death["routing-keys"][0]), int(death["count"])
    except (LookupError, TypeError, ValueError):
        return message.routing_key or "unknown", 0


def _order_id(body: bytes) -> UUID | None:
    try:
        return UUID(json.loads(body)["orderId"])
    except (ValueError, LookupError, TypeError, AttributeError):
        return None
