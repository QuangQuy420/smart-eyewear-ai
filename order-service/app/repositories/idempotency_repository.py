from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import CheckoutIdempotencyKey


class IdempotencyRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def find(self, user_id: UUID, key: str) -> CheckoutIdempotencyKey | None:
        query = select(CheckoutIdempotencyKey).where(
            CheckoutIdempotencyKey.user_id == user_id,
            CheckoutIdempotencyKey.idempotency_key == key,
        )
        return (await self._session.scalars(query)).one_or_none()

    async def delete(self, key_id: UUID) -> None:
        await self._session.execute(
            delete(CheckoutIdempotencyKey).where(CheckoutIdempotencyKey.id == key_id)
        )

    async def delete_expired(self, now: datetime) -> int:
        result = await self._session.execute(
            delete(CheckoutIdempotencyKey).where(CheckoutIdempotencyKey.expires_at < now)
        )
        return result.rowcount
