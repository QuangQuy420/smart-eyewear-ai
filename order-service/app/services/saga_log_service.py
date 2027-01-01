"""Saga logs for admins, by Vietnam day and by order."""
from datetime import date
from uuid import UUID

from app.core.notes import render_stored
from app.db.enums import SagaLogLevel
from app.db.session import SessionFactory
from app.repositories.saga_log_repository import SagaLogRepository
from app.schemas.common import PageParams
from app.schemas.order import OrderLogSummaryResponse, OrderSagaLogResponse, SagaLogDayResponse


class SagaLogService:
    def __init__(self, session_factory: SessionFactory) -> None:
        self._session_factory = session_factory

    async def days(self, page: PageParams) -> tuple[list[SagaLogDayResponse], int]:
        async with self._session_factory() as session:
            days, total = await SagaLogRepository(session).days(page)
        return [
            SagaLogDayResponse(date=day.day, total_count=day.entries, has_warning=day.has_warning)
            for day in days
        ], total

    async def orders_of_day(
        self, day: date, page: PageParams
    ) -> tuple[list[OrderLogSummaryResponse], int]:
        async with self._session_factory() as session:
            orders, total = await SagaLogRepository(session).orders_of_day(day, page)
        return [
            OrderLogSummaryResponse(
                order_id=order.order_id,
                order_code=order.order_code,
                entry_count=order.entries,
                worst_level=SagaLogLevel.WARN if order.has_warning else SagaLogLevel.INFO,
                last_occurred_at=order.last_occurred_at,
            )
            for order in orders
        ], total

    async def of_order(
        self, order_id: UUID, page: PageParams
    ) -> tuple[list[OrderSagaLogResponse], int]:
        async with self._session_factory() as session:
            logs, total = await SagaLogRepository(session).of_order(order_id, page)
        return [
            OrderSagaLogResponse(
                stage=log.stage,
                level=log.level,
                message=render_stored(log.message) or "",
                source_service=log.source_service,
                target_service=log.target_service,
                error_detail=render_stored(log.error_detail),
                retry_count=log.retry_count,
                occurred_at=log.occurred_at,
            )
            for log in logs
        ], total
