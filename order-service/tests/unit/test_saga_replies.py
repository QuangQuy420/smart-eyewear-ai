"""Every reply against every state of an order, including late and repeated ones."""
from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from factories import VARIANT_ID, RecordingUnitOfWork, make_order

from app.core.clock import utc_now
from app.core.config import SagaChaosMode
from app.core.notes import render_stored
from app.db.enums import OrderStatus, PaymentStatus
from app.schemas.events import SagaReply
from app.services.saga_replies import SagaReplyHandler
from app.services.saga_writer import SagaWriter

PAYMENT_ID = UUID("00000000-0000-4000-8000-000000000077")


@pytest.fixture
def uow():
    return RecordingUnitOfWork()


def apply(uow, order, routing_key, chaos=SagaChaosMode.NONE, **fields):
    handler = SagaReplyHandler(SagaWriter(uow, chaos), transfer_timeout_minutes=15)
    return handler.apply(order, routing_key, SagaReply(order_id=order.id, **fields))


def notes(order, language="en"):
    return [render_stored(history.note, language) for history in order.status_histories]


def test_stock_reserved_asks_for_the_payment(uow):
    order = make_order(reconciliation_attempts=2, last_reconciliation_attempt_at=utc_now())

    apply(uow, order, "stock.reserved")

    assert order.status is OrderStatus.AWAITING_PAYMENT
    assert (order.reconciliation_attempts, order.last_reconciliation_attempt_at) == (0, None)
    assert order.payment_deadline is None
    assert uow.sent == ["payment.create.requested"]
    payload = uow.events[0].payload
    assert payload.pop("occurredAt").count(":") == 2
    assert payload == {
        "orderId": str(order.id),
        "userId": str(order.user_id),
        "orderCode": order.order_code,
        "amount": 2_100_000,
        "paymentMethod": "CARD",
    }
    assert uow.stages == ["STOCK_RESERVED", "PAYMENT_CREATE_REQUESTED"]
    assert notes(order) == ["Stock reserved, waiting for payment"]


def test_bank_transfer_gets_a_deadline(uow):
    order = make_order(payment_method="SEPAY")

    apply(uow, order, "stock.reserved")

    left = order.payment_deadline - utc_now()
    assert timedelta(minutes=14) < left <= timedelta(minutes=15)


def test_stock_reserved_after_cancel_releases_the_stock(uow):
    order = make_order(OrderStatus.CANCELLED)

    apply(uow, order, "stock.reserved")

    assert order.status is OrderStatus.CANCELLED
    assert uow.sent == ["stock.release.requested"]
    assert uow.events[0].payload["items"] == [{"variantId": str(VARIANT_ID), "quantity": 2}]


def test_stock_rejected_cancels_with_a_translatable_reason(uow):
    order = make_order()

    apply(
        uow,
        order,
        "stock.reserve.rejected",
        reason="Not enough stock for variant: v (requested 2, available 1)",
        reason_code="INSUFFICIENT_STOCK",
        reason_params={"items": [{"variantId": "v", "requested": 2, "available": 1}]},
    )

    assert order.status is OrderStatus.CANCELLED
    assert uow.sent == [], "nothing was reserved, so there is nothing to release"
    assert notes(order, "vi") == ["Không đủ hàng cho biến thể: v (yêu cầu 2, còn 1)"]
    [log] = uow.logs
    assert log.level == "WARN"
    assert render_stored(log.message, "en") == (
        "Stock reservation failed: Not enough stock for variant: v (requested 2, available 1)"
    )


def test_payment_completed_confirms_and_records_purchases(uow):
    order = make_order(OrderStatus.AWAITING_PAYMENT)

    removed = apply(
        uow, order, "payment.completed", payment_id=PAYMENT_ID, transaction_code="TXN-1"
    )

    assert (order.status, order.payment_status) == (OrderStatus.CONFIRMED, PaymentStatus.PAID)
    assert (order.payment_id, order.transaction_code) == (PAYMENT_ID, "TXN-1")
    assert removed == [VARIANT_ID]
    [purchase] = uow.events
    assert (purchase.exchange, purchase.routing_key) == ("behavior-events", "behavior.purchase")
    assert purchase.aggregate_type == "BEHAVIOR_EVENT"
    assert purchase.payload["eventType"] == "PURCHASE"
    assert purchase.payload["occurredAt"].endswith("Z")
    assert UUID(purchase.payload["eventId"]).version == 3


def test_purchase_event_id_is_the_same_for_the_same_order_item(uow):
    order = make_order()
    SagaWriter(uow, SagaChaosMode.NONE).record_purchases(order)
    SagaWriter(uow, SagaChaosMode.NONE).record_purchases(order)

    first, second = uow.events
    assert first.payload["eventId"] == second.payload["eventId"]
    assert first.id != second.id


def test_late_payment_is_refunded_once(uow):
    order = make_order(OrderStatus.CANCELLED)

    removed = apply(uow, order, "payment.completed", payment_id=PAYMENT_ID)

    assert removed == []
    assert (order.status, order.payment_status) == (OrderStatus.CANCELLED, PaymentStatus.PAID)
    assert uow.sent == ["payment.refund.requested", "stock.restock.requested"]
    assert uow.events[0].payload["reason"] == "The payment arrived after the order was cancelled"

    apply(uow, order, "payment.completed", payment_id=uuid4())

    assert len(uow.sent) == 2
    assert order.payment_id == PAYMENT_ID


def test_payment_failed_cancels_and_releases_the_stock(uow):
    order = make_order(OrderStatus.AWAITING_PAYMENT, stock_release_pending=True)

    apply(uow, order, "payment.failed", reason="Card declined")

    assert (order.status, order.payment_status) == (OrderStatus.CANCELLED, PaymentStatus.FAILED)
    assert not order.stock_release_pending
    assert uow.sent == ["stock.release.requested"]
    assert uow.stages == ["PAYMENT_FAILED", "STOCK_RELEASE_REQUESTED"]
    assert notes(order) == ["Card declined"]


def test_refunded_marks_the_payment_once(uow):
    order = make_order(OrderStatus.CANCELLED, PaymentStatus.PAID)

    apply(uow, order, "payment.refunded", payment_id=PAYMENT_ID)
    apply(uow, order, "payment.refunded", payment_id=uuid4())

    assert (order.payment_status, order.payment_id) == (PaymentStatus.REFUNDED, PAYMENT_ID)
    assert uow.stages == ["PAYMENT_REFUNDED"]


@pytest.mark.parametrize(
    ("routing_key", "status", "payment_status"),
    [
        ("stock.reserved", OrderStatus.AWAITING_PAYMENT, PaymentStatus.UNPAID),
        ("stock.reserved", OrderStatus.CONFIRMED, PaymentStatus.PAID),
        ("stock.reserve.rejected", OrderStatus.AWAITING_PAYMENT, PaymentStatus.UNPAID),
        ("stock.reserve.rejected", OrderStatus.CANCELLED, PaymentStatus.UNPAID),
        ("payment.completed", OrderStatus.PENDING, PaymentStatus.UNPAID),
        ("payment.completed", OrderStatus.CONFIRMED, PaymentStatus.PAID),
        ("payment.completed", OrderStatus.SHIPPING, PaymentStatus.PAID),
        ("payment.completed", OrderStatus.CANCELLED, PaymentStatus.REFUNDED),
        ("payment.failed", OrderStatus.PENDING, PaymentStatus.UNPAID),
        ("payment.failed", OrderStatus.CONFIRMED, PaymentStatus.PAID),
        ("payment.failed", OrderStatus.CANCELLED, PaymentStatus.FAILED),
        ("payment.refunded", OrderStatus.CANCELLED, PaymentStatus.UNPAID),
        ("payment.unknown", OrderStatus.PENDING, PaymentStatus.UNPAID),
    ],
)
def test_reply_that_does_not_fit_the_state_changes_nothing(
    uow, routing_key, status, payment_status
):
    order = make_order(status, payment_status)

    removed = apply(uow, order, routing_key, payment_id=PAYMENT_ID, reason="x")

    assert (order.status, order.payment_status) == (status, payment_status)
    assert (removed, uow.added, order.status_histories, order.payment_id) == ([], [], [], None)


def test_chaos_mode_skips_the_payment_command(uow):
    order = make_order()

    apply(uow, order, "stock.reserved", chaos=SagaChaosMode.STUCK_PAYMENT)

    assert order.status is OrderStatus.AWAITING_PAYMENT
    assert uow.sent == []


def test_chaos_mode_skips_the_stock_command(uow):
    SagaWriter(uow, SagaChaosMode.STUCK_STOCK_RESERVE).request_stock(make_order())

    assert uow.sent == []
    assert uow.stages == ["STOCK_RESERVE_REQUESTED"]
