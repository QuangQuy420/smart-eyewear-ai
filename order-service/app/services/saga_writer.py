"""Writes the saga events and saga log entries of an order.

Everything goes into the caller's transaction: an event is a row of the transactional outbox, which
`app/jobs/outbox_relay.py` publishes after the commit. An event therefore exists if and only if the
order change that caused it was committed, and a broker outage never fails a request.
"""
import hashlib
import logging
from typing import Any, Protocol
from uuid import UUID, uuid4

from app.core.clock import to_local, utc_now
from app.core.config import SagaChaosMode
from app.core.i18n import DEFAULT_LANGUAGE, Message
from app.core.notes import to_stored
from app.db.enums import OrderStatus, OutboxStatus, SagaLogLevel, SagaLogStage, SagaParty
from app.db.models import Order, OrderItem, OrderSagaLog, OrderStatusHistory, OutboxEvent
from app.messaging import topology
from app.schemas.common import to_json_number

logger = logging.getLogger(__name__)

AGGREGATE_ORDER = "ORDER"
# Not ORDER: a lost purchase event must not change the saga state of its order.
AGGREGATE_BEHAVIOR = "BEHAVIOR_EVENT"


class UnitOfWork(Protocol):
    """The part of `AsyncSession` the saga needs."""

    def add(self, instance: object) -> None: ...


def saga_log(
    order_id: UUID,
    stage: SagaLogStage,
    message: Message,
    source: SagaParty,
    target: SagaParty | None = None,
    *,
    level: SagaLogLevel = SagaLogLevel.INFO,
    error_detail: Message | str | None = None,
    retry_count: int | None = None,
) -> OrderSagaLog:
    return OrderSagaLog(
        id=uuid4(),
        order_id=order_id,
        stage=stage,
        level=level,
        message=to_stored(message),
        source_service=source,
        target_service=target,
        error_detail=to_stored(error_detail),
        retry_count=retry_count,
        occurred_at=utc_now(),
    )


def change_status(
    order: Order,
    status: OrderStatus,
    note: Message | str | None,
    changed_by: UUID | None = None,
) -> None:
    """Set the status and add the history entry the customer sees."""
    order.status = status
    order.status_histories.append(
        OrderStatusHistory(
            id=uuid4(),
            status=status,
            changed_by=changed_by,
            note=to_stored(note),
            changed_at=utc_now(),
        )
    )


class SagaWriter:
    def __init__(self, unit_of_work: UnitOfWork, chaos_mode: SagaChaosMode) -> None:
        self._unit_of_work = unit_of_work
        self._chaos_mode = chaos_mode

    def log(self, order: Order, *args: Any, **kwargs: Any) -> None:
        """Add a saga log entry; the arguments are those of `saga_log`."""
        self._unit_of_work.add(saga_log(order.id, *args, **kwargs))

    # Commands that start a step. The reconciliation job uses the two `send_` methods to repeat one
    # without a new entry for the step itself.

    def request_stock(self, order: Order) -> None:
        self.send_stock_reserve(order)
        self.log(
            order,
            SagaLogStage.STOCK_RESERVE_REQUESTED,
            Message("saga.stockReserveRequested"),
            SagaParty.ORDER_SERVICE,
            SagaParty.PRODUCT_SERVICE,
        )

    def request_payment(self, order: Order) -> None:
        self.send_payment_create(order)
        self.log(
            order,
            SagaLogStage.PAYMENT_CREATE_REQUESTED,
            Message("saga.paymentRequested"),
            SagaParty.ORDER_SERVICE,
            SagaParty.PAYMENT_SERVICE,
        )

    def request_stock_release(
        self,
        order: Order,
        message: Message = Message("saga.stockReleaseRequested"),
        level: SagaLogLevel = SagaLogLevel.INFO,
    ) -> None:
        self.send_stock_release(order)
        self.log(
            order,
            SagaLogStage.STOCK_RELEASE_REQUESTED,
            message,
            SagaParty.ORDER_SERVICE,
            SagaParty.PRODUCT_SERVICE,
            level=level,
        )

    def request_refund_and_restock(self, order: Order, reason: Message | str) -> None:
        """Give back the money and the stock of a paid order. `payment_status` stays PAID until
        payment-service answers."""
        self._enqueue_saga_event(
            order,
            topology.PAYMENT_REFUND_REQUESTED,
            reason=reason.text(DEFAULT_LANGUAGE) if isinstance(reason, Message) else reason,
        )
        self.log(
            order,
            SagaLogStage.PAYMENT_REFUND_REQUESTED,
            Message("saga.refundRequested"),
            SagaParty.ORDER_SERVICE,
            SagaParty.PAYMENT_SERVICE,
        )
        self._enqueue_saga_event(order, topology.STOCK_RESTOCK_REQUESTED)
        self.log(
            order,
            SagaLogStage.STOCK_RESTOCK_REQUESTED,
            Message("saga.restockRequested"),
            SagaParty.ORDER_SERVICE,
            SagaParty.PRODUCT_SERVICE,
        )

    def send_stock_reserve(self, order: Order) -> None:
        if self._chaos_mode is SagaChaosMode.STUCK_STOCK_RESERVE:
            logger.warning("Chaos mode: not sending stock.reserve.requested for %s", order.id)
            return
        self._enqueue_saga_event(order, topology.STOCK_RESERVE_REQUESTED, items=_saga_items(order))

    def send_payment_create(self, order: Order) -> None:
        if self._chaos_mode is SagaChaosMode.STUCK_PAYMENT:
            logger.warning("Chaos mode: not sending payment.create.requested for %s", order.id)
            return
        self._enqueue_saga_event(
            order,
            topology.PAYMENT_CREATE_REQUESTED,
            userId=str(order.user_id),
            orderCode=order.order_code,
            amount=to_json_number(order.total_amount),
            paymentMethod=order.payment_method,
        )

    def send_stock_release(self, order: Order) -> None:
        """Always safe: product-service ignores it when nothing is reserved for the order."""
        self._enqueue_saga_event(order, topology.STOCK_RELEASE_REQUESTED, items=_saga_items(order))
        # The outbox keeps the event now. The relay sets the flag again if it has to give up.
        order.stock_release_pending = False

    def record_purchases(self, order: Order) -> None:
        """One PURCHASE behavior event per item."""
        for item in order.items:
            self._enqueue(
                topology.BEHAVIOR_EXCHANGE,
                topology.BEHAVIOR_PURCHASE,
                AGGREGATE_BEHAVIOR,
                order.id,
                _purchase_event(order, item),
            )

    def _enqueue_saga_event(self, order: Order, routing_key: str, **fields: Any) -> None:
        self._enqueue(
            topology.SAGA_EXCHANGE,
            routing_key,
            AGGREGATE_ORDER,
            order.id,
            {
                "orderId": str(order.id),
                "occurredAt": to_local(utc_now()).isoformat(),
                **fields,
            },
        )

    def _enqueue(
        self,
        exchange: str,
        routing_key: str,
        aggregate_type: str,
        aggregate_id: UUID,
        payload: dict[str, Any],
    ) -> None:
        now = utc_now()
        self._unit_of_work.add(
            OutboxEvent(
                id=uuid4(),
                aggregate_type=aggregate_type,
                aggregate_id=aggregate_id,
                exchange=exchange,
                routing_key=routing_key,
                payload=payload,
                status=OutboxStatus.PENDING,
                attempts=0,
                next_attempt_at=now,
                created_at=now,
            )
        )


def behavior_event(
    event_id: UUID, event_type: str, user_id: UUID, product_id: UUID, context: dict[str, Any]
) -> dict[str, Any]:
    return {
        "eventId": str(event_id),
        "eventType": event_type,
        "userId": str(user_id),
        "productId": str(product_id),
        "occurredAt": utc_now().isoformat().replace("+00:00", "Z"),
        "source": "order-service",
        "context": context,
    }


def _purchase_event(order: Order, item: OrderItem) -> dict[str, Any]:
    return behavior_event(
        _purchase_event_id(order.id, item.variant_id),
        "PURCHASE",
        order.user_id,
        item.product_id,
        {
            "orderId": str(order.id),
            "variantId": str(item.variant_id),
            "quantity": item.quantity,
        },
    )


def _purchase_event_id(order_id: UUID, variant_id: UUID) -> UUID:
    """The same id every time for one order item, so that recommendation-service stores it once.
    A name-based UUID (version 3) without a namespace, as the event contract defines it."""
    name = f"purchase:{order_id}:{variant_id}".encode()
    return UUID(bytes=hashlib.md5(name, usedforsecurity=False).digest(), version=3)


def _saga_items(order: Order) -> list[dict[str, Any]]:
    return [
        {"variantId": str(item.variant_id), "quantity": item.quantity} for item in order.items
    ]

