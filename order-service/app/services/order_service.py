"""Reading, cancelling and moving orders."""
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import SagaChaosMode
from app.core.errors import BadRequestError, NotFoundError
from app.core.i18n import Message
from app.core.notes import render_stored
from app.db.enums import OrderStatus
from app.db.models import Order, OrderStatusHistory
from app.db.session import SessionFactory
from app.repositories.order_repository import OrderRepository
from app.schemas.common import PageParams
from app.schemas.order import (
    AdminOrderSummaryResponse,
    OrderItemResponse,
    OrderResponse,
    OrderStatusHistoryResponse,
    OrderSummaryResponse,
)
from app.services.saga_writer import SagaWriter, change_status

# Paid orders. A product in one of them may be reviewed.
_PURCHASED = (
    OrderStatus.CONFIRMED,
    OrderStatus.PROCESSING,
    OrderStatus.SHIPPING,
    OrderStatus.DELIVERED,
    OrderStatus.COMPLETED,
)
# PENDING -> AWAITING_PAYMENT -> CONFIRMED belongs to the saga: an admin can only cancel there.
_TRANSITIONS: dict[OrderStatus, frozenset[OrderStatus]] = {
    OrderStatus.PENDING: frozenset({OrderStatus.CANCELLED}),
    OrderStatus.AWAITING_PAYMENT: frozenset({OrderStatus.CANCELLED}),
    OrderStatus.CONFIRMED: frozenset({OrderStatus.PROCESSING, OrderStatus.CANCELLED}),
    OrderStatus.PROCESSING: frozenset({OrderStatus.SHIPPING}),
    OrderStatus.SHIPPING: frozenset({OrderStatus.DELIVERED}),
    OrderStatus.DELIVERED: frozenset({OrderStatus.COMPLETED}),
    OrderStatus.COMPLETED: frozenset(),
    OrderStatus.CANCELLED: frozenset(),
}


class OrderService:
    def __init__(self, session_factory: SessionFactory, chaos_mode: SagaChaosMode) -> None:
        self._session_factory = session_factory
        self._chaos_mode = chaos_mode

    async def page(
        self, page: PageParams, user_id: UUID | None = None, status: OrderStatus | None = None
    ) -> tuple[list[OrderSummaryResponse], int]:
        async with self._session_factory() as session:
            orders, total = await OrderRepository(session).page(page, user_id, status)
        return [_to_summary(order) for order in orders], total

    async def get(self, order_id: UUID, user_id: UUID | None = None) -> OrderResponse:
        async with self._session_factory() as session:
            order = await _load(session, order_id, user_id)
        return to_response(order)

    async def summary(self) -> AdminOrderSummaryResponse:
        async with self._session_factory() as session:
            counts = await OrderRepository(session).count_by_status()
        return AdminOrderSummaryResponse(
            total_orders=sum(counts.values()),
            orders_by_status={
                status: counts[status] for status in OrderStatus if status in counts
            },
        )

    async def has_purchased(self, user_id: UUID, product_id: UUID) -> bool:
        async with self._session_factory() as session:
            return await OrderRepository(session).has_purchased(user_id, product_id, _PURCHASED)

    async def cancel(self, order_id: UUID, user_id: UUID, reason: str) -> OrderResponse:
        async with self._session_factory.begin() as session:
            order = await _load(session, order_id, user_id)
            cancel_order(SagaWriter(session, self._chaos_mode), order, user_id, reason)
        return to_response(order)

    async def update_status(
        self, order_id: UUID, admin_id: UUID, status: OrderStatus, note: str | None
    ) -> OrderResponse:
        async with self._session_factory.begin() as session:
            order = await _load(session, order_id)
            if status not in _TRANSITIONS[order.status]:
                raise BadRequestError(
                    "order.invalidTransition", current=order.status.value, target=status.value
                )
            if status is OrderStatus.CANCELLED:
                cancel_order(SagaWriter(session, self._chaos_mode), order, admin_id, note)
            else:
                change_status(order, status, note, changed_by=admin_id)
        return to_response(order)


def cancel_order(
    writer: SagaWriter, order: Order, changed_by: UUID, reason: str | None
) -> None:
    """Cancel for the customer or an admin, with the compensation that the current state needs."""
    previous = order.status
    if OrderStatus.CANCELLED not in _TRANSITIONS[previous]:
        raise BadRequestError("order.cannotCancel", status=previous.value)
    change_status(order, OrderStatus.CANCELLED, reason, changed_by=changed_by)
    if previous is OrderStatus.CONFIRMED:
        # Paid, and the stock is no longer only reserved.
        writer.request_refund_and_restock(
            order, reason if reason and reason.strip() else Message("reason.orderCancelled")
        )
    else:
        # Also for PENDING: the stock may be reserved already, with the reply still on its way.
        writer.request_stock_release(order)


async def _load(session: AsyncSession, order_id: UUID, user_id: UUID | None = None) -> Order:
    order = await OrderRepository(session).get(order_id, user_id)
    if order is None:
        raise NotFoundError("order.notFound")
    return order


def to_response(order: Order) -> OrderResponse:
    return OrderResponse(
        id=order.id,
        order_code=order.order_code,
        user_id=order.user_id,
        total_amount=order.total_amount,
        status=order.status,
        payment_id=order.payment_id,
        payment_method=order.payment_method,
        payment_status=order.payment_status,
        payment_deadline=order.payment_deadline,
        receiver_name=order.receiver_name,
        receiver_phone=order.receiver_phone,
        shipping_address=order.shipping_address,
        note=order.note,
        items=[
            OrderItemResponse(
                id=item.id,
                product_id=item.product_id,
                variant_id=item.variant_id,
                product_name=item.product_name,
                sku_variant=item.sku_variant,
                color=item.color,
                color_hex=item.color_hex,
                size=item.size,
                product_image_url=item.product_image_url,
                unit_price=item.unit_price,
                quantity=item.quantity,
                subtotal=item.subtotal,
            )
            for item in order.items
        ],
        status_histories=[_to_history(history) for history in order.status_histories],
        created_at=order.created_at,
        updated_at=order.updated_at,
    )


def _to_history(history: OrderStatusHistory) -> OrderStatusHistoryResponse:
    # A note of a person stays as typed, even if it looks like a stored message. The service
    # itself only writes notes without an author, and the note of a new (PENDING) order.
    typed = history.changed_by is not None and history.status is not OrderStatus.PENDING
    return OrderStatusHistoryResponse(
        id=history.id,
        status=history.status,
        changed_by=history.changed_by,
        note=history.note if typed else render_stored(history.note),
        changed_at=history.changed_at,
    )


def _to_summary(order: Order) -> OrderSummaryResponse:
    return OrderSummaryResponse(
        id=order.id,
        order_code=order.order_code,
        total_amount=order.total_amount,
        status=order.status,
        payment_method=order.payment_method,
        payment_status=order.payment_status,
        receiver_name=order.receiver_name,
        receiver_phone=order.receiver_phone,
        created_at=order.created_at,
    )
