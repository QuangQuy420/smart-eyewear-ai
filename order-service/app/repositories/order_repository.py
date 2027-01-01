from collections.abc import Collection
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.enums import OrderStatus
from app.db.models import Order, OrderItem
from app.schemas.common import PageParams


class OrderRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, order_id: UUID, user_id: UUID | None = None) -> Order | None:
        """The order with its items and status history; only when it belongs to `user_id`, if
        given."""
        query = (
            select(Order)
            .where(Order.id == order_id)
            .options(selectinload(Order.items), selectinload(Order.status_histories))
        )
        if user_id is not None:
            query = query.where(Order.user_id == user_id)
        return (await self._session.scalars(query)).one_or_none()

    async def exists(self, order_id: UUID) -> bool:
        query = select(Order.id).where(Order.id == order_id)
        return await self._session.scalar(query) is not None

    async def page(
        self, page: PageParams, user_id: UUID | None, status: OrderStatus | None
    ) -> tuple[list[Order], int]:
        """Newest first, with the total count."""
        conditions = []
        if user_id is not None:
            conditions.append(Order.user_id == user_id)
        if status is not None:
            conditions.append(Order.status == status)
        total = await self._session.scalar(select(func.count(Order.id)).where(*conditions))
        orders = await self._session.scalars(
            select(Order)
            .where(*conditions)
            .order_by(Order.created_at.desc(), Order.id)
            .offset(page.offset)
            .limit(page.limit)
        )
        return list(orders), total or 0

    async def count_by_status(self) -> dict[OrderStatus, int]:
        rows = await self._session.execute(
            select(Order.status, func.count(Order.id)).group_by(Order.status)
        )
        return {status: count for status, count in rows}

    async def has_purchased(
        self, user_id: UUID, product_id: UUID, statuses: Collection[OrderStatus]
    ) -> bool:
        query = (
            select(OrderItem.id)
            .join(OrderItem.order)
            .where(
                Order.user_id == user_id,
                OrderItem.product_id == product_id,
                Order.status.in_(statuses),
            )
        )
        return bool(await self._session.scalar(select(query.exists())))

    async def ids_in_saga(self, statuses: Collection[OrderStatus]) -> list[UUID]:
        """Orders in one of `statuses` that the reconciliation job has not given up on."""
        query = select(Order.id).where(
            Order.status.in_(statuses), Order.reconciliation_exhausted.is_(False)
        )
        return list(await self._session.scalars(query))

    async def ids_with_pending_stock_release(self) -> list[UUID]:
        return list(
            await self._session.scalars(
                select(Order.id).where(Order.stock_release_pending.is_(True))
            )
        )
