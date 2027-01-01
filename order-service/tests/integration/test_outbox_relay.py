import asyncio
import json
from datetime import timedelta
from uuid import uuid4

import pytest
from factories import FakeBroker, make_order
from sqlalchemy import select, update
from sqlalchemy.exc import OperationalError

from app.core.clock import utc_now
from app.core.config import get_settings
from app.core.notes import render_stored
from app.db.enums import OutboxStatus
from app.db.models import Order, OrderSagaLog, OutboxEvent
from app.jobs.outbox_relay import OutboxRelay, backoff
from app.repositories.order_repository import OrderRepository

LAST_ATTEMPT = get_settings().OUTBOX_MAX_ATTEMPTS - 1


@pytest.fixture
def relay(session_factory, broker):
    return OutboxRelay(session_factory, broker, get_settings())


@pytest.fixture
def add_event(session_factory):
    async def _add(routing_key="stock.reserve.requested", attempts=0, order=None, **fields):
        now = utc_now()
        event = OutboxEvent(
            **{
                "id": uuid4(),
                "aggregate_type": "ORDER",
                "aggregate_id": order.id if order else uuid4(),
                "exchange": "order-saga-events",
                "routing_key": routing_key,
                "payload": {"note": "Kính"},
                "status": OutboxStatus.PENDING,
                "attempts": attempts,
                "next_attempt_at": now,
                "created_at": now,
                **fields,
            }
        )
        async with session_factory.begin() as session:
            if order is not None:
                session.add(order)
                await session.flush()
            session.add(event)
        return event.id

    return _add


@pytest.fixture
def load(session_factory):
    async def _load(event_id):
        async with session_factory() as session:
            return await session.get(OutboxEvent, event_id)

    return _load


async def test_due_event_is_published_once_with_its_id(relay, broker, add_event, load):
    event_id = await add_event()
    await add_event(next_attempt_at=utc_now() + timedelta(minutes=1))

    await relay.run()
    await relay.run()

    [(exchange, routing_key, body, message_id)] = broker.published
    assert (exchange, routing_key) == ("order-saga-events", "stock.reserve.requested")
    assert (json.loads(body), message_id) == ({"note": "Kính"}, str(event_id))
    event = await load(event_id)
    assert event.status is OutboxStatus.SENT
    assert event.sent_at is not None


async def test_failure_is_retried_later_and_does_not_block_others(relay, broker, add_event, load):
    broker.failing.add("payment.create.requested")
    failed_id = await add_event("payment.create.requested", attempts=2)
    sent_id = await add_event()

    await relay.run()

    failed = await load(failed_id)
    assert (failed.status, failed.attempts) == (OutboxStatus.PENDING, 3)
    assert failed.last_error == "no broker"
    assert timedelta(seconds=2) < failed.next_attempt_at - utc_now() <= timedelta(seconds=4)
    assert (await load(sent_id)).status is OutboxStatus.SENT


def test_backoff_doubles_up_to_a_minute():
    assert [backoff(n).seconds for n in (1, 2, 3, 6, 7, 1000)] == [1, 2, 4, 32, 60, 60]


async def test_release_that_is_given_up_stays_visible_on_the_order(
    relay, broker, add_event, load, session_factory
):
    broker.failing.add("*")
    order = make_order()
    event_id = await add_event("stock.release.requested", LAST_ATTEMPT, order)

    await relay.run()

    assert (await load(event_id)).status is OutboxStatus.FAILED
    async with session_factory() as session:
        saved = await session.get(Order, order.id)
        [log] = await session.scalars(select(OrderSagaLog))
    assert saved.stock_release_pending
    assert saved.version == order.version + 1
    assert (log.stage, log.level, log.retry_count) == ("OUTBOX_FAILED", "WARN", LAST_ATTEMPT + 1)
    assert "stock.release.requested" in render_stored(log.message, "vi")


@pytest.mark.parametrize("routing_key", ["payment.refund.requested", "stock.restock.requested"])
async def test_refund_and_restock_are_never_given_up(
    relay, broker, add_event, load, session_factory, routing_key
):
    broker.failing.add("*")
    event_id = await add_event(routing_key, LAST_ATTEMPT, make_order())

    for _ in range(2):
        await relay.run()
        async with session_factory.begin() as session:
            await session.execute(update(OutboxEvent).values(next_attempt_at=utc_now()))

    event = await load(event_id)
    assert (event.status, event.attempts) == (OutboxStatus.PENDING, LAST_ATTEMPT + 2)
    async with session_factory() as session:
        assert len(list(await session.scalars(select(OrderSagaLog)))) == 1, "logged only once"


async def test_release_is_not_given_up_when_the_order_cannot_be_updated(
    relay, broker, add_event, load, monkeypatch
):
    broker.failing.add("*")
    release_id = await add_event("stock.release.requested", LAST_ATTEMPT, make_order())
    other_id = await add_event("payment.create.requested", LAST_ATTEMPT)

    async def fail(*_):
        raise OperationalError("select", {}, Exception("database error"))

    monkeypatch.setattr(OrderRepository, "exists", fail)
    await relay.run()

    assert (await load(release_id)).status is OutboxStatus.PENDING
    assert (await load(other_id)).status is OutboxStatus.FAILED


async def test_two_relays_do_not_send_the_same_event(session_factory, add_event):
    class SlowBroker(FakeBroker):
        async def publish(self, *args):
            await asyncio.sleep(0.2)
            await super().publish(*args)

    ids = {str(await add_event()) for _ in range(5)}
    broker = SlowBroker()
    relays = [OutboxRelay(session_factory, broker, get_settings()) for _ in range(2)]

    await asyncio.gather(*(relay.run() for relay in relays))

    sent = [message[3] for message in broker.published]
    assert sorted(sent) == sorted(ids)
