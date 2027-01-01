from collections.abc import Collection
from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.enums import OutboxStatus
from app.db.models import OutboxEvent


class OutboxRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def lock_due_batch(self, now: datetime, size: int) -> list[OutboxEvent]:
        """Lock the oldest due events until the transaction ends. SKIP LOCKED lets several service
        instances relay at the same time without sending the same event."""
        query = (
            select(OutboxEvent)
            .where(OutboxEvent.status == OutboxStatus.PENDING, OutboxEvent.next_attempt_at <= now)
            .order_by(OutboxEvent.created_at)
            .limit(size)
            .with_for_update(skip_locked=True)
        )
        return list(await self._session.scalars(query))

    async def has_pending(self, aggregate_id: UUID, ignored_routing_keys: Collection[str]) -> bool:
        query = select(OutboxEvent.id).where(
            OutboxEvent.aggregate_id == aggregate_id,
            OutboxEvent.status == OutboxStatus.PENDING,
            OutboxEvent.routing_key.not_in(ignored_routing_keys),
        )
        return bool(await self._session.scalar(select(query.exists())))
