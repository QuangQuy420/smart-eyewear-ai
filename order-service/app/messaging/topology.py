"""RabbitMQ names and declarations.

Contracts: `infra/contracts/order-checkout-saga.md`, `product-events.md`, `behavior-events.md`.
Other services declare the same exchanges, and RabbitMQ closes the channel when an existing
exchange or queue is declared with other arguments: do not change them alone.
"""
from aio_pika import ExchangeType
from aio_pika.abc import AbstractChannel

SAGA_EXCHANGE = "order-saga-events"
SAGA_QUEUE = "order-saga-events.order-service"
SAGA_DLX = "order-saga-events.dlx"
SAGA_DLQ = "order-saga-events.dlq"

STOCK_RESERVE_REQUESTED = "stock.reserve.requested"
STOCK_RESERVED = "stock.reserved"
STOCK_RESERVE_REJECTED = "stock.reserve.rejected"
STOCK_RELEASE_REQUESTED = "stock.release.requested"
STOCK_RESTOCK_REQUESTED = "stock.restock.requested"
PAYMENT_CREATE_REQUESTED = "payment.create.requested"
PAYMENT_COMPLETED = "payment.completed"
PAYMENT_FAILED = "payment.failed"
PAYMENT_REFUND_REQUESTED = "payment.refund.requested"
PAYMENT_REFUNDED = "payment.refunded"

_SAGA_REPLIES = (
    STOCK_RESERVED,
    STOCK_RESERVE_REJECTED,
    PAYMENT_COMPLETED,
    PAYMENT_FAILED,
    PAYMENT_REFUNDED,
)
# The outbox never gives these up: the money or the stock must come back. Both consumers are
# idempotent, so endless retries are safe.
RETRIED_UNTIL_SENT = frozenset({PAYMENT_REFUND_REQUESTED, STOCK_RESTOCK_REQUESTED})

PRODUCT_EXCHANGE = "product-events"
PRODUCT_QUEUE = "product-events.order-service"
PRODUCT_DLX = "product-events.dlx"
PRODUCT_DLQ = "product-events.dlq"
_PRODUCT_CHANGES = ("product.updated", "product.deleted")

BEHAVIOR_EXCHANGE = "behavior-events"
BEHAVIOR_ADD_TO_CART = "behavior.add_to_cart"
BEHAVIOR_PURCHASE = "behavior.purchase"


async def declare_topology(channel: AbstractChannel, delivery_limit: int) -> None:
    # Only the exchange: the queue belongs to recommendation-service.
    await channel.declare_exchange(BEHAVIOR_EXCHANGE, ExchangeType.TOPIC, durable=True)
    await _declare_consumed(
        channel, SAGA_EXCHANGE, SAGA_QUEUE, _SAGA_REPLIES, SAGA_DLX, SAGA_DLQ, delivery_limit
    )
    await _declare_consumed(
        channel,
        PRODUCT_EXCHANGE,
        PRODUCT_QUEUE,
        _PRODUCT_CHANGES,
        PRODUCT_DLX,
        PRODUCT_DLQ,
        delivery_limit,
    )


async def _declare_consumed(
    channel: AbstractChannel,
    exchange_name: str,
    queue_name: str,
    routing_keys: tuple[str, ...],
    dlx_name: str,
    dlq_name: str,
    delivery_limit: int,
) -> None:
    """A topic exchange with this service's quorum queue on it. Rejected messages, and messages
    redelivered more than `delivery_limit` times, go to the dead-letter queue."""
    dlx = await channel.declare_exchange(dlx_name, ExchangeType.FANOUT, durable=True)
    dlq = await channel.declare_queue(dlq_name, durable=True)
    await dlq.bind(dlx)
    exchange = await channel.declare_exchange(exchange_name, ExchangeType.TOPIC, durable=True)
    queue = await channel.declare_queue(
        queue_name,
        durable=True,
        arguments={
            "x-queue-type": "quorum",
            "x-dead-letter-exchange": dlx_name,
            "x-delivery-limit": delivery_limit,
        },
    )
    for routing_key in routing_keys:
        await queue.bind(exchange, routing_key=routing_key)
