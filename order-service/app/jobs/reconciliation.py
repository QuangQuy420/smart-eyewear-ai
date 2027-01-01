"""Repairs orders that are stuck in the checkout saga.

The outbox makes sure that a command is sent, but a consumer can still lose a message. This job
sends the last command again; the other services ignore one they have already handled. An order that
does not move after the configured number of attempts is cancelled and its stock released.
"""
import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from uuid import UUID

from app.core.clock import utc_now
from app.core.config import SagaChaosMode
from app.core.i18n import Message
from app.db.enums import OrderStatus, SagaLogLevel, SagaLogStage, SagaParty
from app.db.models import Order
from app.db.session import SessionFactory
from app.messaging.topology import RETRIED_UNTIL_SENT
from app.repositories.order_repository import OrderRepository
from app.repositories.outbox_repository import OutboxRepository
from app.schemas.order import ReconciliationSettingsResponse
from app.services.saga_writer import SagaWriter, change_status
from app.services.settings_service import SettingsService

logger = logging.getLogger(__name__)

WAKE_UP_SECONDS = 10

_SAGA_STATUSES = (OrderStatus.PENDING, OrderStatus.AWAITING_PAYMENT)
# A transfer made in the last seconds needs a moment to be reported by the bank.
_TRANSFER_GRACE = timedelta(minutes=2)

_Step = Callable[[SagaWriter, Order, ReconciliationSettingsResponse], None]


class ReconciliationJob:
    def __init__(
        self, session_factory: SessionFactory, settings: SettingsService, chaos_mode: SagaChaosMode
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings
        self._chaos_mode = chaos_mode
        self._last_run_at: datetime | None = None

    async def run(self) -> None:
        """Called every `WAKE_UP_SECONDS`; works only when the configured interval has passed, so a
        change by an admin is used without a restart."""
        settings = await self._settings.get()
        now = utc_now()
        interval = timedelta(milliseconds=settings.interval_ms)
        if self._last_run_at is not None and now - self._last_run_at < interval:
            return
        self._last_run_at = now

        async with self._session_factory() as session:
            in_saga = await OrderRepository(session).ids_in_saga(_SAGA_STATUSES)
        for order_id in in_saga:
            await self._process(order_id, settings, reconcile_saga_step)

        async with self._session_factory() as session:
            to_release = await OrderRepository(session).ids_with_pending_stock_release()
        for order_id in to_release:
            await self._process(order_id, settings, reconcile_stock_release)

    async def _process(
        self, order_id: UUID, settings: ReconciliationSettingsResponse, step: _Step
    ) -> None:
        """One transaction per order, so a failure or a version conflict only skips that order until
        the next run."""
        try:
            async with self._session_factory.begin() as session:
                order = await OrderRepository(session).get(order_id)
                # An event that still waits in the outbox will be sent, so the order is not stuck.
                # Without this check a long broker outage would cancel orders. Refund and restock
                # events may wait for a long time and must not block the other steps.
                if order is None or await OutboxRepository(session).has_pending(
                    order_id, RETRIED_UNTIL_SENT
                ):
                    return
                step(SagaWriter(session, self._chaos_mode), order, settings)
        except Exception:
            logger.exception("Cannot reconcile order %s", order_id)


def reconcile_saga_step(
    writer: SagaWriter, order: Order, settings: ReconciliationSettingsResponse
) -> None:
    """Repeat the command of an order that waits for a reply."""
    # Checked again: a reply may have moved the order since the list was read.
    if order.status not in _SAGA_STATUSES or order.reconciliation_exhausted:
        return
    if order.status is OrderStatus.AWAITING_PAYMENT and order.payment_deadline is not None:
        _reconcile_transfer(writer, order, order.payment_deadline, settings)
        return
    if not _is_stuck(order, settings):
        return
    if order.reconciliation_attempts >= settings.max_attempts:
        _give_up(writer, order, settings)
        return
    _count_attempt(writer, order, _resend(writer, order))


def reconcile_stock_release(
    writer: SagaWriter, order: Order, settings: ReconciliationSettingsResponse
) -> None:
    """Repeat a stock release that the outbox gave up on."""
    if not order.stock_release_pending or not _is_stuck(order, settings):
        return
    # An order that was given up before keeps trying: its stock must come back.
    if (
        not order.reconciliation_exhausted
        and order.reconciliation_attempts >= settings.max_attempts
    ):
        _give_up(writer, order, settings)
        return
    writer.send_stock_release(order)
    _count_attempt(writer, order, SagaParty.PRODUCT_SERVICE)


def _reconcile_transfer(
    writer: SagaWriter,
    order: Order,
    deadline: datetime,
    settings: ReconciliationSettingsResponse,
) -> None:
    """A bank-transfer order is not stuck, it waits for the customer. The payment command is
    repeated without counting attempts: payment-service ignores it while the money is missing, and
    answers again if its `payment.completed` was lost. Money that comes after the cancellation is
    refunded as a late payment."""
    if utc_now() > deadline + _TRANSFER_GRACE:
        expired = Message("order.transferExpired")
        change_status(order, OrderStatus.CANCELLED, expired)
        writer.request_stock_release(
            order, Message("saga.transferExpired", {"reason": expired}), SagaLogLevel.WARN
        )
    elif _is_stuck(order, settings):
        _resend(writer, order)
        order.last_reconciliation_attempt_at = utc_now()


def _resend(writer: SagaWriter, order: Order) -> SagaParty:
    """Returns the service the command goes to."""
    if order.status is OrderStatus.PENDING:
        writer.send_stock_reserve(order)
        return SagaParty.PRODUCT_SERVICE
    writer.send_payment_create(order)
    return SagaParty.PAYMENT_SERVICE


def _count_attempt(writer: SagaWriter, order: Order, target: SagaParty) -> None:
    order.reconciliation_attempts += 1
    order.last_reconciliation_attempt_at = utc_now()
    logger.info(
        "Sent the saga command of order %s again (attempt %d)",
        order.id,
        order.reconciliation_attempts,
    )
    writer.log(
        order,
        SagaLogStage.RECONCILIATION_RESENT,
        Message("saga.resent", {"attempt": order.reconciliation_attempts}),
        SagaParty.ORDER_SERVICE,
        target,
        retry_count=order.reconciliation_attempts,
    )


def _give_up(writer: SagaWriter, order: Order, settings: ReconciliationSettingsResponse) -> None:
    """Cancel the order and release its stock: the reservation may exist even if its confirmation
    was lost. A reply that comes later finds a cancelled order and is compensated."""
    order.reconciliation_exhausted = True
    if order.status is not OrderStatus.CANCELLED:
        change_status(order, OrderStatus.CANCELLED, Message("order.retriesExhausted"))
    attempts = {"attempts": settings.max_attempts}
    logger.warning(
        "Cancelled order %s (%s) after %d saga retries, please check it",
        order.id,
        order.order_code,
        settings.max_attempts,
    )
    writer.log(
        order,
        SagaLogStage.RECONCILIATION_EXHAUSTED,
        Message("saga.retriesExhausted", attempts),
        SagaParty.ORDER_SERVICE,
        level=SagaLogLevel.WARN,
        error_detail=Message("saga.retriesExhaustedDetail", attempts),
        retry_count=order.reconciliation_attempts,
    )
    writer.request_stock_release(order)


def _is_stuck(order: Order, settings: ReconciliationSettingsResponse) -> bool:
    """No sign of life for the configured time. An attempt counts as one, so the retries of an
    order follow this threshold, not the interval of the job."""
    last_sign = order.last_reconciliation_attempt_at or order.updated_at
    return last_sign < utc_now() - timedelta(minutes=settings.stuck_threshold_minutes)
