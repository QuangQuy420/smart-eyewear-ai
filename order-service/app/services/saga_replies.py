"""State machine of the checkout saga: what a reply does to an order.

RabbitMQ delivers a message at least once, and a customer can cancel while a reply is on its way.
Every handler therefore looks at the current state of the order first; a late or repeated reply
changes nothing, or starts the compensation that is still missing.
"""
import logging
from collections.abc import Callable
from datetime import timedelta
from uuid import UUID

from app.core.clock import utc_now
from app.core.i18n import Message
from app.core.notes import event_reason
from app.db.enums import OrderStatus, PaymentStatus, SagaLogLevel, SagaLogStage, SagaParty
from app.db.models import Order
from app.messaging import topology
from app.schemas.events import SagaReply
from app.services.saga_writer import SagaWriter, change_status

logger = logging.getLogger(__name__)

# The payment method that waits for the customer to send money.
_BANK_TRANSFER = "SEPAY"


class SagaReplyHandler:
    """Applies one reply to one order, inside the caller's transaction."""

    def __init__(self, writer: SagaWriter, transfer_timeout_minutes: int) -> None:
        self._writer = writer
        self._transfer_timeout = timedelta(minutes=transfer_timeout_minutes)
        self._handlers: dict[str, Callable[[Order, SagaReply], None]] = {
            topology.STOCK_RESERVED: self._on_stock_reserved,
            topology.STOCK_RESERVE_REJECTED: self._on_stock_rejected,
            topology.PAYMENT_COMPLETED: self._on_payment_completed,
            topology.PAYMENT_FAILED: self._on_payment_failed,
            topology.PAYMENT_REFUNDED: self._on_payment_refunded,
        }

    def apply(self, order: Order, routing_key: str, reply: SagaReply) -> list[UUID]:
        """Returns the variants to take out of the customer's cart after the commit."""
        handler = self._handlers.get(routing_key)
        if handler is None:
            logger.warning("Ignoring a saga message with unknown routing key %s", routing_key)
            return []
        was_confirmed = order.status is OrderStatus.CONFIRMED
        handler(order, reply)
        if order.status is OrderStatus.CONFIRMED and not was_confirmed:
            # Only what was ordered: the customer may have left other items in the cart.
            return [item.variant_id for item in order.items]
        return []

    def _on_stock_reserved(self, order: Order, reply: SagaReply) -> None:
        if order.status is OrderStatus.CANCELLED:
            # Cancelled before this reply came: nobody else gives this reservation back.
            self._writer.request_stock_release(order)
            return
        if order.status is not OrderStatus.PENDING:
            _log_ignored(order, topology.STOCK_RESERVED)
            return
        # The payment step gets its own retries.
        order.reconciliation_attempts = 0
        order.last_reconciliation_attempt_at = None
        if order.payment_method == _BANK_TRANSFER:
            order.payment_deadline = utc_now() + self._transfer_timeout
        change_status(order, OrderStatus.AWAITING_PAYMENT, Message("order.awaitingPayment"))
        self._writer.log(
            order,
            SagaLogStage.STOCK_RESERVED,
            Message("saga.stockReserved"),
            SagaParty.PRODUCT_SERVICE,
            SagaParty.ORDER_SERVICE,
        )
        self._writer.request_payment(order)

    def _on_stock_rejected(self, order: Order, reply: SagaReply) -> None:
        if order.status is not OrderStatus.PENDING:
            _log_ignored(order, topology.STOCK_RESERVE_REJECTED)
            return
        reason = event_reason(
            reply.reason, reply.reason_code, reply.reason_params, "reason.outOfStock"
        )
        change_status(order, OrderStatus.CANCELLED, reason)
        self._writer.log(
            order,
            SagaLogStage.STOCK_RESERVE_REJECTED,
            Message("saga.stockReserveRejected", {"reason": reason}),
            SagaParty.PRODUCT_SERVICE,
            SagaParty.ORDER_SERVICE,
            level=SagaLogLevel.WARN,
            error_detail=reason,
        )

    def _on_payment_completed(self, order: Order, reply: SagaReply) -> None:
        if order.status is OrderStatus.CANCELLED:
            self._on_late_payment(order, reply)
            return
        if order.status is not OrderStatus.AWAITING_PAYMENT:
            _log_ignored(order, topology.PAYMENT_COMPLETED)
            return
        _set_paid(order, reply)
        change_status(order, OrderStatus.CONFIRMED, Message("order.paymentCompleted"))
        self._writer.record_purchases(order)
        self._writer.log(
            order,
            SagaLogStage.PAYMENT_COMPLETED,
            Message("saga.paymentCompleted"),
            SagaParty.PAYMENT_SERVICE,
            SagaParty.ORDER_SERVICE,
        )

    def _on_late_payment(self, order: Order, reply: SagaReply) -> None:
        """The order was cancelled while the payment was in flight: the money was taken, so give it
        back. Restock too, because product-service also gets `payment.completed` and may have
        committed the stock before the release of the cancellation arrived."""
        if order.payment_status in (PaymentStatus.PAID, PaymentStatus.REFUNDED):
            _log_ignored(order, topology.PAYMENT_COMPLETED)
            return
        _set_paid(order, reply)
        self._writer.log(
            order,
            SagaLogStage.PAYMENT_COMPLETED,
            Message("saga.latePayment"),
            SagaParty.PAYMENT_SERVICE,
            SagaParty.ORDER_SERVICE,
            level=SagaLogLevel.WARN,
        )
        self._writer.request_refund_and_restock(order, Message("reason.latePayment"))

    def _on_payment_failed(self, order: Order, reply: SagaReply) -> None:
        if order.status is not OrderStatus.AWAITING_PAYMENT:
            _log_ignored(order, topology.PAYMENT_FAILED)
            return
        reason = event_reason(
            reply.reason, reply.reason_code, reply.reason_params, "reason.paymentFailed"
        )
        order.payment_status = PaymentStatus.FAILED
        change_status(order, OrderStatus.CANCELLED, reason)
        self._writer.log(
            order,
            SagaLogStage.PAYMENT_FAILED,
            Message("saga.paymentFailed", {"reason": reason}),
            SagaParty.PAYMENT_SERVICE,
            SagaParty.ORDER_SERVICE,
            level=SagaLogLevel.WARN,
            error_detail=reason,
        )
        self._writer.request_stock_release(order)

    def _on_payment_refunded(self, order: Order, reply: SagaReply) -> None:
        if order.payment_status is not PaymentStatus.PAID:
            _log_ignored(order, topology.PAYMENT_REFUNDED)
            return
        order.payment_status = PaymentStatus.REFUNDED
        if order.payment_id is None:
            order.payment_id = reply.payment_id
        self._writer.log(
            order,
            SagaLogStage.PAYMENT_REFUNDED,
            Message("saga.refunded"),
            SagaParty.PAYMENT_SERVICE,
            SagaParty.ORDER_SERVICE,
        )


def _set_paid(order: Order, reply: SagaReply) -> None:
    order.payment_status = PaymentStatus.PAID
    order.payment_id = reply.payment_id
    order.transaction_code = reply.transaction_code


def _log_ignored(order: Order, routing_key: str) -> None:
    logger.warning(
        "Ignoring %s for order %s with status %s, payment %s",
        routing_key,
        order.id,
        order.status,
        order.payment_status,
    )
