import pytest
from factories import ADMIN_ID, USER_ID, RecordingUnitOfWork, make_order

from app.core.config import SagaChaosMode
from app.core.errors import BadRequestError
from app.core.i18n import Message, language_var
from app.db.enums import OrderStatus, PaymentStatus
from app.services.order_service import _TRANSITIONS, cancel_order, to_response
from app.services.saga_writer import SagaWriter, change_status


def cancel(order, reason="Changed my mind"):
    uow = RecordingUnitOfWork()
    cancel_order(SagaWriter(uow, SagaChaosMode.NONE), order, USER_ID, reason)
    return uow


@pytest.mark.parametrize("status", [OrderStatus.PENDING, OrderStatus.AWAITING_PAYMENT])
def test_cancel_of_an_unpaid_order_releases_the_stock(status):
    order = make_order(status)

    uow = cancel(order)

    assert order.status is OrderStatus.CANCELLED
    assert uow.sent == ["stock.release.requested"]


@pytest.mark.parametrize(
    ("reason", "sent_reason"),
    [("Changed my mind", "Changed my mind"), (None, "The order was cancelled")],
)
def test_cancel_of_a_paid_order_refunds_and_restocks(reason, sent_reason):
    order = make_order(OrderStatus.CONFIRMED, PaymentStatus.PAID)

    uow = cancel(order, reason)

    assert (order.status, order.payment_status) == (OrderStatus.CANCELLED, PaymentStatus.PAID)
    assert uow.sent == ["payment.refund.requested", "stock.restock.requested"]
    assert uow.events[0].payload["reason"] == sent_reason


@pytest.mark.parametrize(
    "status",
    [
        OrderStatus.PROCESSING,
        OrderStatus.SHIPPING,
        OrderStatus.DELIVERED,
        OrderStatus.COMPLETED,
        OrderStatus.CANCELLED,
    ],
)
def test_cancel_is_refused_once_the_order_is_processed(status):
    order = make_order(status)

    with pytest.raises(BadRequestError) as error:
        cancel(order)

    assert error.value.message.text("vi") == f"Không thể hủy đơn ở trạng thái {status}"
    assert (order.status, order.status_histories) == (status, [])


def test_admin_moves_an_order_one_step_at_a_time():
    allowed = {(current, target) for current, targets in _TRANSITIONS.items() for target in targets}
    assert allowed == {
        ("PENDING", "CANCELLED"),
        ("AWAITING_PAYMENT", "CANCELLED"),
        ("CONFIRMED", "CANCELLED"),
        ("CONFIRMED", "PROCESSING"),
        ("PROCESSING", "SHIPPING"),
        ("SHIPPING", "DELIVERED"),
        ("DELIVERED", "COMPLETED"),
    }


def test_notes_of_the_service_are_translated_and_typed_notes_are_not():
    typed = 'i18n:{"key":"order.created","params":{}}'
    order = make_order()
    change_status(order, OrderStatus.PENDING, Message("order.created"), changed_by=USER_ID)
    change_status(order, OrderStatus.AWAITING_PAYMENT, Message("order.awaitingPayment"))
    change_status(order, OrderStatus.CANCELLED, typed, changed_by=ADMIN_ID)

    language_var.set("vi")
    notes = [history.note for history in to_response(order).status_histories]

    assert notes == ["Đơn hàng được tạo", "Đã giữ hàng thành công, chờ thanh toán", typed]


def test_json_shape_of_an_order():
    order = make_order(payment_deadline=None)

    body = to_response(order).model_dump(mode="json", by_alias=True)

    assert body["totalAmount"] == 2_100_000
    assert body["items"][0]["unitPrice"] == 1_050_000
    assert body["paymentDeadline"] is None
    assert body["createdAt"][-1] != "Z"
    assert "+" not in body["createdAt"]
