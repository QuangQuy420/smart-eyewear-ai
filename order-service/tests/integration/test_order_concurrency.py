"""Saga replies, customers and jobs that change one order at the same time."""
import json
from datetime import timedelta
from types import SimpleNamespace

import pytest
from factories import ADMIN_ID, PRODUCT_ID, USER_ID, VARIANT_ID, make_order
from sqlalchemy import select, update
from sqlalchemy.orm.exc import StaleDataError

from app.core.clock import utc_now
from app.core.config import SagaChaosMode, get_settings
from app.db.enums import OrderStatus, OutboxStatus, PaymentStatus
from app.db.models import Order, OrderSagaLog, OutboxEvent, ReconciliationSettings
from app.jobs.reconciliation import ReconciliationJob
from app.messaging.broker import MalformedMessage, RequeueNow
from app.messaging.consumers import DeadLetterConsumer, SagaReplyConsumer
from app.repositories.order_repository import OrderRepository
from app.schemas.cart import AddCartItemRequest
from app.services.order_service import OrderService
from app.services.settings_service import SettingsService


def message(order_id, routing_key="payment.completed", headers=None, **fields):
    body = json.dumps({"orderId": str(order_id), **fields}).encode()
    return SimpleNamespace(routing_key=routing_key, body=body, headers=headers or {})


@pytest.fixture
def save(session_factory):
    async def _save(order):
        async with session_factory.begin() as session:
            session.add(order)
        return order

    return _save


@pytest.fixture
def load(session_factory):
    async def _load(order_id):
        async with session_factory() as session:
            return await OrderRepository(session).get(order_id)

    return _load


@pytest.fixture
def sent(session_factory):
    async def _sent():
        async with session_factory() as session:
            keys = await session.scalars(select(OutboxEvent.routing_key))
            return sorted(keys)

    return _sent


@pytest.fixture
def consumer(session_factory, carts):
    return SagaReplyConsumer(session_factory, carts, get_settings())


@pytest.fixture
def orders(session_factory):
    return OrderService(session_factory, SagaChaosMode.NONE)


@pytest.fixture
def change_during_load(monkeypatch, session_factory):
    """Lets another transaction change the order right after it was read, `times` times."""

    def _install(times, **values):
        original = OrderRepository.get
        left = times

        async def get(self, order_id, user_id=None):
            nonlocal left
            order = await original(self, order_id, user_id)
            if left:
                left -= 1
                async with session_factory.begin() as session:
                    await session.execute(
                        update(Order)
                        .where(Order.id == order_id)
                        .values(version=Order.version + 1, **values)
                    )
            return order

        monkeypatch.setattr(OrderRepository, "get", get)

    return _install


async def test_confirmed_order_leaves_the_cart_and_a_duplicate_changes_nothing(
    consumer, carts, save, load, sent
):
    await carts.add_item(
        USER_ID, AddCartItemRequest(product_id=PRODUCT_ID, variant_id=VARIANT_ID, quantity=2)
    )
    order = await save(make_order(OrderStatus.AWAITING_PAYMENT))

    await consumer.handle(message(order.id))
    await consumer.handle(message(order.id))

    assert (await load(order.id)).status is OrderStatus.CONFIRMED
    assert await sent() == ["behavior.purchase"]
    assert (await carts.get(USER_ID)).items == []


async def test_payment_that_races_a_cancellation_is_refunded(
    consumer, save, load, sent, change_during_load
):
    order = await save(make_order(OrderStatus.AWAITING_PAYMENT))
    change_during_load(1, status=OrderStatus.CANCELLED)

    await consumer.handle(message(order.id))

    saved = await load(order.id)
    assert (saved.status, saved.payment_status) == (OrderStatus.CANCELLED, PaymentStatus.PAID)
    assert await sent() == ["payment.refund.requested", "stock.restock.requested"]


async def test_reply_goes_back_to_the_queue_when_conflicts_do_not_stop(
    consumer, save, load, sent, change_during_load
):
    order = await save(make_order(OrderStatus.AWAITING_PAYMENT))
    change_during_load(3)

    with pytest.raises(StaleDataError):
        await consumer.handle(message(order.id))

    assert (await load(order.id)).status is OrderStatus.AWAITING_PAYMENT
    assert await sent() == []


async def test_cancellation_that_loses_a_race_writes_nothing(
    orders, save, load, sent, change_during_load
):
    order = await save(make_order(OrderStatus.AWAITING_PAYMENT))
    change_during_load(1, status=OrderStatus.CONFIRMED)

    with pytest.raises(StaleDataError):
        await orders.cancel(order.id, USER_ID, "Changed my mind")

    saved = await load(order.id)
    assert (saved.status, saved.status_histories) == (OrderStatus.CONFIRMED, [])
    assert await sent() == []


async def test_bad_and_unknown_messages(consumer, sent, monkeypatch):
    with pytest.raises(MalformedMessage):
        await consumer.handle(SimpleNamespace(routing_key="stock.reserved", body=b"{", headers={}))
    with pytest.raises(MalformedMessage):
        await consumer.handle(message("not-an-id"))
    await consumer.handle(message(ADMIN_ID))
    assert await sent() == []

    monkeypatch.setattr(consumer, "_chaos_mode", SagaChaosMode.FORCE_DEAD_LETTER)
    with pytest.raises(RequeueNow):
        await consumer.handle(message(ADMIN_ID))


async def test_dead_letter_is_written_to_the_saga_log(session_factory, save):
    order = await save(make_order())
    headers = {"x-death": [{"routing-keys": ["stock.reserved"], "count": 1}]}
    consumer = DeadLetterConsumer(session_factory)

    await consumer.handle(message(order.id, headers=headers))
    await consumer.handle(message(ADMIN_ID, headers=headers))
    await consumer.handle(SimpleNamespace(routing_key="", body=b"[1]", headers={}))

    async with session_factory() as session:
        [log] = await session.scalars(select(OrderSagaLog))
    assert (log.order_id, log.stage, log.source_service) == (
        order.id,
        "DEAD_LETTERED",
        "MESSAGE_BROKER",
    )
    assert "stock.reserved" in log.message


@pytest.fixture
async def reconciliation(session_factory):
    async with session_factory.begin() as session:
        await session.execute(
            update(ReconciliationSettings).values(
                interval_ms=60_000, stuck_threshold_minutes=2, max_attempts=3
            )
        )
    return lambda: ReconciliationJob(
        session_factory, SettingsService(session_factory), SagaChaosMode.NONE
    )


async def test_reconciliation_waits_for_events_that_are_not_sent_yet(
    reconciliation, save, load, sent, session_factory
):
    order = await save(make_order(age=timedelta(minutes=5)))

    await reconciliation().run()
    async with session_factory.begin() as session:
        await session.execute(
            update(Order).values(last_reconciliation_attempt_at=utc_now() - timedelta(minutes=5))
        )
    await reconciliation().run()

    assert await sent() == ["stock.reserve.requested"]
    assert (await load(order.id)).reconciliation_attempts == 1

    async with session_factory.begin() as session:
        await session.execute(update(OutboxEvent).values(status=OutboxStatus.SENT))
    await reconciliation().run()

    assert await sent() == ["stock.reserve.requested"] * 2
    assert (await load(order.id)).reconciliation_attempts == 2


async def test_reconciliation_failure_of_one_order_does_not_stop_the_others(
    reconciliation, save, load, change_during_load
):
    first = await save(make_order(age=timedelta(minutes=5)))
    second = await save(make_order(age=timedelta(minutes=5)))
    change_during_load(1)

    await reconciliation().run()

    attempts = [(await load(order.id)).reconciliation_attempts for order in (first, second)]
    assert sorted(attempts) == [0, 1]


async def test_reconciliation_follows_the_interval(reconciliation, save, sent):
    job = reconciliation()
    await job.run()
    await save(make_order(age=timedelta(minutes=5)))

    await job.run()

    assert await sent() == []


async def test_reconciliation_repairs_a_lost_release(reconciliation, save, load, sent):
    order = await save(
        make_order(OrderStatus.CANCELLED, age=timedelta(minutes=5), stock_release_pending=True)
    )

    await reconciliation().run()

    assert await sent() == ["stock.release.requested"]
    assert not (await load(order.id)).stock_release_pending
