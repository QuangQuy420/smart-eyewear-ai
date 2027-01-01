"""Settings of the reconciliation job that admins change at runtime."""
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utc_now
from app.core.errors import NotFoundError
from app.db.models import ReconciliationSettings
from app.db.session import SessionFactory
from app.repositories.settings_repository import SettingsRepository
from app.schemas.order import ReconciliationSettingsResponse, UpdateReconciliationSettingsRequest


class SettingsService:
    def __init__(self, session_factory: SessionFactory) -> None:
        self._session_factory = session_factory

    async def get(self) -> ReconciliationSettingsResponse:
        async with self._session_factory() as session:
            return _to_response(await _load(session))

    async def update(
        self, request: UpdateReconciliationSettingsRequest, updated_by: UUID
    ) -> ReconciliationSettingsResponse:
        async with self._session_factory.begin() as session:
            settings = await _load(session)
            settings.interval_ms = request.interval_ms
            settings.stuck_threshold_minutes = request.stuck_threshold_minutes
            settings.max_attempts = request.max_attempts
            settings.updated_at = utc_now()
            settings.updated_by = updated_by
        return _to_response(settings)


async def _load(session: AsyncSession) -> ReconciliationSettings:
    settings = await SettingsRepository(session).get()
    if settings is None:
        raise NotFoundError("settings.notFound")
    return settings


def _to_response(settings: ReconciliationSettings) -> ReconciliationSettingsResponse:
    return ReconciliationSettingsResponse(
        interval_ms=settings.interval_ms,
        stuck_threshold_minutes=settings.stuck_threshold_minutes,
        max_attempts=settings.max_attempts,
        updated_at=settings.updated_at,
        updated_by=settings.updated_by,
    )
