from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ReconciliationSettings


class SettingsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self) -> ReconciliationSettings | None:
        query = select(ReconciliationSettings).order_by(ReconciliationSettings.updated_at.desc())
        return (await self._session.scalars(query.limit(1))).one_or_none()
