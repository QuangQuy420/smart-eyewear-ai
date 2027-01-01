"""Who is calling, and what they may do."""
import uuid
from calendar import timegm
from datetime import datetime

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.errors import AppError, ErrorCode
from app.core.security import InvalidTokenError, read_access_token
from app.db.models import UserStatus
from app.db.session import get_db_session
from app.repositories.user_repository import AccountState, UserRepository
from app.schemas.user import AuthorizationStateDto

_BEARER_PREFIX = "Bearer "


def _epoch_seconds(value: datetime | None) -> int | None:
    return None if value is None else timegm(value.timetuple())


def accepts_token(account: AccountState, issued_at: int) -> bool:
    """A token from the same second as the password change is accepted, so that a login right after
    the change works."""
    if account.status != UserStatus.ACTIVE:
        return False
    valid_after = _epoch_seconds(account.tokens_valid_after)
    return valid_after is None or issued_at >= valid_after


class AuthorizationService:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self._session = session
        self._settings = settings
        self._users = UserRepository(session)

    async def authenticate(self, authorization: str | None) -> uuid.UUID:
        """The user id behind an `Authorization` header."""
        if authorization is None or not authorization.startswith(_BEARER_PREFIX):
            raise AppError(ErrorCode.INVALID_TOKEN)
        try:
            token = read_access_token(
                self._settings, authorization.removeprefix(_BEARER_PREFIX)
            )
        except InvalidTokenError as exc:
            raise AppError(ErrorCode.INVALID_TOKEN) from exc

        async with self._session.begin():
            account = await self._users.get_account_state(token.user_id)
        if account is None or not accepts_token(account, token.issued_at):
            raise AppError(ErrorCode.INVALID_TOKEN)
        return token.user_id

    async def require_permission(self, user_id: uuid.UUID, permission: str) -> None:
        async with self._session.begin():
            permissions = await self._users.list_permission_codes(user_id)
        if permission not in permissions:
            raise AppError(ErrorCode.FORBIDDEN)

    async def get_state(self, user_id: uuid.UUID) -> AuthorizationStateDto:
        async with self._session.begin():
            account = await self._users.get_account_state(user_id)
            if account is None:
                raise AppError(ErrorCode.USER_NOT_FOUND)
            permissions = await self._users.list_permission_codes(user_id)
        return AuthorizationStateDto(
            permissions=permissions,
            status=account.status,
            tokens_valid_after=_epoch_seconds(account.tokens_valid_after),
        )


def get_authorization_service(
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> AuthorizationService:
    return AuthorizationService(session, settings)
