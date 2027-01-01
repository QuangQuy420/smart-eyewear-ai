"""Publishing and consuming on a real RabbitMQ."""
import asyncio
import json

import aio_pika
import pytest

from app.core.config import get_settings
from app.messaging import topology
from app.messaging.broker import Broker, MalformedMessage, PublishFailed


@pytest.fixture
async def rabbit():
    """A broker with recording handlers, started on empty queues."""
    settings = get_settings()
    connection = await aio_pika.connect(
        host=settings.RABBITMQ_HOST,
        port=settings.RABBITMQ_PORT,
        login=settings.RABBITMQ_USER,
        password=settings.RABBITMQ_PASSWORD,
    )
    channel = await connection.channel()
    await topology.declare_topology(channel, settings.SAGA_QUEUE_DELIVERY_LIMIT)
    for name in (topology.SAGA_QUEUE, topology.SAGA_DLQ):
        await (await channel.get_queue(name)).purge()
    await connection.close()

    handled: asyncio.Queue = asyncio.Queue()
    dead: asyncio.Queue = asyncio.Queue()
    broker = Broker(settings)

    async def handle(message):
        handled.put_nowait(message)
        if message.body == b"bad":
            raise MalformedMessage("bad")
        if message.body == b"fails once" and not message.redelivered:
            raise RuntimeError("temporary")

    async def handle_dead(message):
        dead.put_nowait(message)

    broker.consume(topology.SAGA_QUEUE, handle, prefetch=2)
    broker.consume(topology.SAGA_DLQ, handle_dead, prefetch=1)
    broker.start()
    assert await broker.wait_connected(10)
    yield broker, handled, dead
    await broker.stop()


async def publish(broker, body, routing_key=topology.STOCK_RESERVED):
    await broker.publish(topology.SAGA_EXCHANGE, routing_key, body, "message-1", timeout=5)


async def test_confirmed_message_arrives_with_its_properties(rabbit):
    broker, handled, _ = rabbit

    await publish(broker, json.dumps({"a": "ă"}).encode())

    message = await asyncio.wait_for(handled.get(), 5)
    assert (message.content_type, message.content_encoding) == ("application/json", "UTF-8")
    assert (message.message_id, message.delivery_mode) == ("message-1", 2)


async def test_message_without_a_queue_is_a_failure(rabbit):
    broker, _, _ = rabbit

    with pytest.raises(PublishFailed, match="unroutable"):
        await publish(broker, b"x", "nobody.listens")

    await publish(broker, b"the channel still works")


async def test_malformed_message_is_dead_lettered(rabbit):
    broker, _, dead = rabbit

    await publish(broker, b"bad")

    message = await asyncio.wait_for(dead.get(), 5)
    assert message.headers["x-death"][0]["routing-keys"] == [topology.STOCK_RESERVED]


async def test_failed_message_is_delivered_again(rabbit):
    broker, handled, _ = rabbit

    await publish(broker, b"fails once")

    first = await asyncio.wait_for(handled.get(), 5)
    second = await asyncio.wait_for(handled.get(), 10)
    assert (first.redelivered, second.redelivered) == (False, True)


async def test_publish_without_a_connection_fails_at_once():
    with pytest.raises(PublishFailed):
        await publish(Broker(get_settings()), b"x")
