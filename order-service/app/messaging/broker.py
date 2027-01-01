"""Connection to RabbitMQ: publishing with confirms, consuming with manual acks, reconnecting."""
import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime

import aio_pika
from aio_pika.abc import AbstractChannel, AbstractIncomingMessage, AbstractQueue
from aio_pika.exceptions import DeliveryError, PublishError

from app.core.config import Settings
from app.messaging.topology import declare_topology

logger = logging.getLogger(__name__)

_CONNECT_TIMEOUT_SECONDS = 3
_SETUP_TIMEOUT_SECONDS = 15
_RECONNECT_DELAY_SECONDS = 3
# Wait before a failed message goes back to the queue, doubled on every delivery. Without it an
# outage of a few seconds would use up the delivery limit and dead-letter good messages.
_REQUEUE_DELAY_SECONDS = 2
_MAX_REQUEUE_DELAY_SECONDS = 60
_STOP_TIMEOUT_SECONDS = 5

Handler = Callable[[AbstractIncomingMessage], Awaitable[None]]


class PublishFailed(Exception):
    """The broker did not take the message. It may still have arrived after a timeout."""


class MalformedMessage(Exception):
    """A redelivery cannot help: the message goes straight to the dead-letter queue."""


class RequeueNow(Exception):
    """Return the message to the queue without a delay."""


@dataclass(frozen=True)
class _Consumer:
    queue: str
    handler: Handler
    prefetch: int


class Broker:
    """Owns one connection and restores it, with all its consumers, whenever it or one of its
    channels is lost."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._consumers: list[_Consumer] = []
        self._publish_channel: AbstractChannel | None = None
        self._connected = asyncio.Event()
        self._stopping = asyncio.Event()
        self._supervisor: asyncio.Task[None] | None = None
        self._consuming: list[tuple[AbstractQueue, str]] = []
        self._in_progress: set[asyncio.Task[None]] = set()

    def consume(self, queue: str, handler: Handler, prefetch: int) -> None:
        """Register a consumer, before `start()`. Up to `prefetch` messages are handled at the same
        time. A handler that returns acks the message; one that raises gives it back."""
        self._consumers.append(_Consumer(queue, handler, prefetch))

    def start(self) -> None:
        self._supervisor = asyncio.create_task(self._supervise(), name="rabbitmq")

    async def stop(self) -> None:
        """Finish the messages in progress, then disconnect."""
        self._stopping.set()
        for queue, tag in self._consuming:
            try:
                await queue.cancel(tag, timeout=1)
            except Exception as exc:
                logger.warning("Cannot cancel the consumer of %s: %s", queue.name, exc)
        if self._in_progress:
            await asyncio.wait(self._in_progress, timeout=_STOP_TIMEOUT_SECONDS)
        if self._supervisor is not None:
            self._supervisor.cancel()
            await asyncio.gather(self._supervisor, return_exceptions=True)

    async def wait_connected(self, timeout: float) -> bool:
        try:
            async with asyncio.timeout(timeout):
                await self._connected.wait()
        except TimeoutError:
            return False
        return True

    async def publish(
        self, exchange: str, routing_key: str, body: bytes, message_id: str, timeout: float
    ) -> None:
        """Returns once the broker has confirmed the message and routed it to a queue. Raises
        `PublishFailed` in every other case; does not wait for a reconnect."""
        channel = self._publish_channel
        if channel is None:
            raise PublishFailed("Not connected to RabbitMQ")
        message = aio_pika.Message(
            body,
            content_type="application/json",
            content_encoding="UTF-8",
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            message_id=message_id,
            timestamp=datetime.now(UTC),
        )
        try:
            target = await channel.get_exchange(exchange, ensure=False)
            await target.publish(message, routing_key, mandatory=True, timeout=timeout)
        except PublishError as exc:
            raise PublishFailed(f"No queue takes the message (unroutable): {exc}") from exc
        except DeliveryError as exc:
            raise PublishFailed(f"The broker refused the message (nack): {exc}") from exc
        except TimeoutError as exc:
            raise PublishFailed("No confirm from the broker in time") from exc
        except Exception as exc:
            raise PublishFailed(f"Cannot send to RabbitMQ: {exc!r}") from exc

    async def _supervise(self) -> None:
        while True:
            try:
                await self._run_connection()
                logger.warning("Lost the connection to RabbitMQ")
            except Exception as exc:
                logger.warning("Cannot use RabbitMQ: %r", exc)
            await asyncio.sleep(_RECONNECT_DELAY_SECONDS)

    async def _run_connection(self) -> None:
        """Connect, declare, consume; returns when the connection or a channel is lost."""
        lost = asyncio.Event()

        def on_lost(*_: object) -> None:
            lost.set()

        connection = await aio_pika.connect(
            host=self._settings.RABBITMQ_HOST,
            port=self._settings.RABBITMQ_PORT,
            login=self._settings.RABBITMQ_USER,
            password=self._settings.RABBITMQ_PASSWORD,
            timeout=_CONNECT_TIMEOUT_SECONDS,
        )
        try:
            async with asyncio.timeout(_SETUP_TIMEOUT_SECONDS):
                connection.close_callbacks.add(on_lost)
                publish_channel = await connection.channel(
                    publisher_confirms=True, on_return_raises=True
                )
                publish_channel.close_callbacks.add(on_lost)
                await declare_topology(publish_channel, self._settings.SAGA_QUEUE_DELIVERY_LIMIT)
                # Before the consumers: their handlers may publish.
                self._publish_channel = publish_channel
                for consumer in self._consumers:
                    channel = await connection.channel()
                    channel.close_callbacks.add(on_lost)
                    # The broker ends a consumer whose queue was deleted, but keeps the channel.
                    underlay = await channel.get_underlay_channel()
                    underlay.on_consumer_cancel_callbacks.add(on_lost)
                    await channel.set_qos(prefetch_count=consumer.prefetch)
                    queue = await channel.get_queue(consumer.queue, ensure=False)
                    tag = await queue.consume(self._callback(consumer.handler))
                    self._consuming.append((queue, tag))
            self._connected.set()
            logger.info("Connected to RabbitMQ, consuming %d queues", len(self._consumers))
            await lost.wait()
        finally:
            self._connected.clear()
            self._publish_channel = None
            self._consuming.clear()
            async with asyncio.timeout(_CONNECT_TIMEOUT_SECONDS):
                await connection.close()

    def _callback(self, handler: Handler) -> Handler:
        async def on_message(message: AbstractIncomingMessage) -> None:
            task = asyncio.create_task(self._process(handler, message))
            self._in_progress.add(task)
            task.add_done_callback(self._in_progress.discard)

        return on_message

    async def _process(self, handler: Handler, message: AbstractIncomingMessage) -> None:
        try:
            requeue: bool | None = None
            try:
                await handler(message)
            except MalformedMessage as exc:
                logger.error("Dead-lettering a bad message (%s): %s", message.routing_key, exc)
                requeue = False
            except RequeueNow as exc:
                logger.warning("Requeuing a message (%s): %s", message.routing_key, exc)
                requeue = True
            except Exception:
                logger.exception("Cannot handle a message (%s), requeuing it", message.routing_key)
                await self._wait_before_requeue(message)
                requeue = True
            if requeue is None:
                await message.ack()
            else:
                await message.nack(requeue=requeue)
        except Exception as exc:
            # The channel is gone, so the broker delivers the message again.
            logger.warning("Cannot settle a message (%s): %r", message.routing_key, exc)

    async def _wait_before_requeue(self, message: AbstractIncomingMessage) -> None:
        # Set by quorum queues from the second delivery on.
        deliveries = message.headers.get("x-delivery-count", 0)
        exponent = min(deliveries, 10) if isinstance(deliveries, int) else 0
        delay = min(_REQUEUE_DELAY_SECONDS * 2**exponent, _MAX_REQUEUE_DELAY_SECONDS)
        try:
            async with asyncio.timeout(delay):
                await self._stopping.wait()
        except TimeoutError:
            pass
