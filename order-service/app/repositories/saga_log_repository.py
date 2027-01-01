from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID

from sqlalchemy import Date, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import LOCAL_ZONE, local_day_bounds
from app.db.enums import SagaLogLevel
from app.db.models import Order, OrderSagaLog, UtcDateTime
from app.schemas.common import PageParams


@dataclass(frozen=True)
class LogDay:
    day: date
    entries: int
    has_warning: bool


@dataclass(frozen=True)
class OrderLogSummary:
    order_id: UUID
    order_code: str
    entries: int
    has_warning: bool
    last_occurred_at: datetime


_HAS_WARNING = func.bool_or(OrderSagaLog.level == SagaLogLevel.WARN)


class SagaLogRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def days(self, page: PageParams) -> tuple[list[LogDay], int]:
        """Vietnam days that have entries, newest first. The column holds UTC, so a plain date cast
        would put an entry from 02:00 on the day before."""
        day = cast(
            func.timezone(LOCAL_ZONE.key, func.timezone("UTC", OrderSagaLog.occurred_at)), Date
        )
        days = select(day.label("day"), func.count().label("entries"), _HAS_WARNING.label("warn"))
        grouped = days.group_by("day").subquery()
        total = await self._session.scalar(select(func.count()).select_from(grouped))
        rows = await self._session.execute(
            select(grouped).order_by(grouped.c.day.desc()).offset(page.offset).limit(page.limit)
        )
        return [LogDay(*row) for row in rows], total or 0

    async def orders_of_day(
        self, day: date, page: PageParams
    ) -> tuple[list[OrderLogSummary], int]:
        """Orders with entries on that Vietnam day, the last active one first."""
        start, end = local_day_bounds(day)
        in_day = (OrderSagaLog.occurred_at >= start, OrderSagaLog.occurred_at < end)
        total = await self._session.scalar(
            select(func.count(OrderSagaLog.order_id.distinct())).where(*in_day)
        )
        last = func.max(OrderSagaLog.occurred_at, type_=UtcDateTime)
        rows = await self._session.execute(
            select(Order.id, Order.order_code, func.count(), _HAS_WARNING, last)
            .join(OrderSagaLog, OrderSagaLog.order_id == Order.id)
            .where(*in_day)
            .group_by(Order.id)
            .order_by(last.desc(), Order.id)
            .offset(page.offset)
            .limit(page.limit)
        )
        return [OrderLogSummary(*row) for row in rows], total or 0

    async def of_order(self, order_id: UUID, page: PageParams) -> tuple[list[OrderSagaLog], int]:
        """Oldest first."""
        of_order = OrderSagaLog.order_id == order_id
        total = await self._session.scalar(select(func.count(OrderSagaLog.id)).where(of_order))
        logs = await self._session.scalars(
            select(OrderSagaLog)
            .where(of_order)
            .order_by(OrderSagaLog.occurred_at, OrderSagaLog.id)
            .offset(page.offset)
            .limit(page.limit)
        )
        return list(logs), total or 0
