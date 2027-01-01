from datetime import timedelta

import pytest
from factories import RecordingUnitOfWork, make_order

from app.core.clock import utc_now
from app.core.config import SagaChaosMode
from app.core.notes import render_stored
from app.db.enums import OrderStatus
from app.jobs.reconciliation import reconcile_saga_step, reconcile_stock_release
from app.schemas.order import ReconciliationSettingsResponse
from app.services.saga_writer import SagaWriter

SETTINGS = ReconciliationSettingsResponse(
    interval_ms=60_000,
    stuck_threshold_minutes=2,
    max_attempts=3,
    updated_at=utc_now(),
    updated_by=None,
)
STUCK = timedelta(minutes=3)


def run(step, order):
    uow = RecordingUnitOfWork()
    step(SagaWriter(uow, SagaChaosMode.NONE), order, SETTINGS)
    return uow


@pytest.mark.parametrize(
    ("status", "command", "target"),
    [
        (OrderStatus.PENDING, "stock.reserve.requested", "PRODUCT_SERVICE"),
        (OrderStatus.AWAITING_PAYMENT, "payment.create.requested", "PAYMENT_SERVICE"),
    ],
)
def test_stuck_order_gets_its_command_again(status, command, target):
    order = make_order(status, age=STUCK)

    uow = run(reconcile_saga_step, order)

    assert uow.sent == [command]
    assert order.reconciliation_attempts == 1
    [log] = uow.logs
    assert (log.stage, log.target_service, log.retry_count) == ("RECONCILIATION_RESENT", target, 1)
    assert run(reconcile_saga_step, order).added == [], "the next try waits for the threshold"


def test_order_that_just_changed_is_left_alone():
    assert run(reconcile_saga_step, make_order(age=timedelta(minutes=1))).added == []


@pytest.mark.parametrize(
    "order",
    [
        make_order(OrderStatus.CONFIRMED, age=STUCK),
        make_order(reconciliation_exhausted=True, age=STUCK),
    ],
)
def test_order_that_left_the_saga_meanwhile_is_skipped(order):
    assert run(reconcile_saga_step, order).added == []


def test_order_is_cancelled_after_the_last_attempt():
    order = make_order(age=STUCK, reconciliation_attempts=3)

    uow = run(reconcile_saga_step, order)

    assert (order.status, order.reconciliation_exhausted) == (OrderStatus.CANCELLED, True)
    assert uow.sent == ["stock.release.requested"]
    assert uow.stages == ["RECONCILIATION_EXHAUSTED", "STOCK_RELEASE_REQUESTED"]
    assert render_stored(uow.logs[0].error_detail, "vi") == "Đã hết 3 lần thử tự động"


@pytest.mark.parametrize(
    ("deadline_in", "status", "sent"),
    [
        # Waiting for the customer: asked again, but without counting an attempt.
        (timedelta(minutes=5), OrderStatus.AWAITING_PAYMENT, ["payment.create.requested"]),
        # Inside the grace period.
        (timedelta(minutes=-1), OrderStatus.AWAITING_PAYMENT, ["payment.create.requested"]),
        (timedelta(minutes=-3), OrderStatus.CANCELLED, ["stock.release.requested"]),
    ],
)
def test_bank_transfer_waits_until_its_deadline(deadline_in, status, sent):
    order = make_order(
        OrderStatus.AWAITING_PAYMENT,
        age=STUCK,
        reconciliation_attempts=0,
        payment_deadline=utc_now() + deadline_in,
    )

    uow = run(reconcile_saga_step, order)

    assert (order.status, uow.sent, order.reconciliation_attempts) == (status, sent, 0)
    if status is OrderStatus.CANCELLED:
        assert render_stored(uow.logs[0].message, "vi") == (
            "Quá thời hạn chuyển khoản, đơn hàng tự động hủy, đã gửi yêu cầu nhả hàng"
        )


def test_lost_stock_release_is_sent_again():
    order = make_order(OrderStatus.CANCELLED, age=STUCK, stock_release_pending=True)

    uow = run(reconcile_stock_release, order)

    assert uow.sent == ["stock.release.requested"]
    assert not order.stock_release_pending


def test_stock_release_of_an_exhausted_order_never_stops():
    order = make_order(
        OrderStatus.CANCELLED,
        age=STUCK,
        stock_release_pending=True,
        reconciliation_exhausted=True,
        reconciliation_attempts=9,
    )

    uow = run(reconcile_stock_release, order)

    assert uow.sent == ["stock.release.requested"]
    assert uow.stages == ["RECONCILIATION_RESENT"]
