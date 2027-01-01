"""Registration, login and the forgotten-password flow.

bcrypt always runs between two transactions, never inside one: it takes tens of milliseconds, and a
burst of logins would otherwise use up the connection pool.
"""
import logging
from datetime import timedelta

from fastapi import Depends
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.errors import AppError, ErrorCode
from app.core.security import (
    create_access_token,
    generate_reset_token,
    hash_password,
    hash_reset_token,
    verify_password,
)
from app.core.text import blank_to_none, collapse_spaces
from app.db.models import PasswordResetToken, Profile, User, UserStatus, utc_now
from app.db.session import get_db_session
from app.repositories.reset_token_repository import ResetTokenRepository
from app.repositories.role_repository import RoleRepository
from app.repositories.user_repository import UserRepository
from app.schemas.auth import (
    ForgotPasswordRequest,
    LoginDto,
    LoginRequest,
    RegisterRequest,
    ResetPasswordRequest,
)
from app.schemas.user import UserDto

logger = logging.getLogger(__name__)

_DEFAULT_ROLE = "CUSTOMER"
_RESET_TOKEN_LIFETIME = timedelta(minutes=15)


class AuthService:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self._session = session
        self._settings = settings
        self._users = UserRepository(session)
        self._roles = RoleRepository(session)
        self._reset_tokens = ResetTokenRepository(session)

    async def register(self, request: RegisterRequest) -> UserDto:
        email = request.email.strip().lower()
        username = request.username.strip().lower()

        async with self._session.begin():
            if await self._users.find_id_by_email(email):
                raise AppError(ErrorCode.EMAIL_ALREADY_EXISTS)
            if await self._users.find_id_by_username(username):
                raise AppError(ErrorCode.USERNAME_ALREADY_EXISTS)

        password_hash = await hash_password(request.password)

        try:
            async with self._session.begin():
                role = await self._roles.get_by_name(_DEFAULT_ROLE)
                if role is None:
                    raise AppError(ErrorCode.ROLE_NOT_FOUND)
                user = User(
                    email=email,
                    username=username,
                    password_hash=password_hash,
                    status=UserStatus.ACTIVE,
                    roles=[role],
                    profile=Profile(
                        full_name=collapse_spaces(request.full_name),
                        phone=blank_to_none(request.phone),
                    ),
                )
                self._users.add(user)
        except IntegrityError as exc:
            # Another request took the email or username after the check above.
            if "uk_users_username" in str(exc.orig):
                raise AppError(ErrorCode.USERNAME_ALREADY_EXISTS) from exc
            raise AppError(ErrorCode.EMAIL_ALREADY_EXISTS) from exc
        return UserDto.from_user(user)

    async def login(self, request: LoginRequest) -> LoginDto:
        async with self._session.begin():
            user = await self._users.find_by_login(request.identifier.strip().lower())

        # The same error in every case, so that it does not tell which part was wrong.
        if (
            user is None
            or not await verify_password(request.password, user.password_hash)
            or user.status != UserStatus.ACTIVE
        ):
            raise AppError(ErrorCode.INVALID_CREDENTIALS)

        return LoginDto(
            access_token=create_access_token(
                self._settings, user_id=user.id, username=user.username, email=user.email
            ),
            expires_in=int(self._settings.jwt_lifetime.total_seconds()),
            user=UserDto.from_user(user),
        )

    async def forgot_password(self, request: ForgotPasswordRequest) -> None:
        """Succeeds for an unknown email too, so that it does not tell who has an account."""
        token = generate_reset_token()
        token_hash = hash_reset_token(token)

        async with self._session.begin():
            user_id = await self._users.find_id_by_email(request.email.strip().lower())
            if user_id is None:
                return
            await self._reset_tokens.replace_for_user(
                user_id, token_hash=token_hash, expires_at=utc_now() + _RESET_TOKEN_LIFETIME
            )
        # No email is sent. For local use, LOG_LEVEL=DEBUG shows the token.
        logger.debug("Password reset token for user %s: %s", user_id, token)

    async def reset_password(self, request: ResetPasswordRequest) -> None:
        token_hash = hash_reset_token(request.token.strip())

        async with self._session.begin():
            reset_token = await self._reset_tokens.get(token_hash)
        if reset_token is None:
            raise AppError(ErrorCode.RESET_TOKEN_INVALID)
        _check_usable(reset_token)

        user = reset_token.user
        if user.status != UserStatus.ACTIVE:
            raise AppError(ErrorCode.RESET_TOKEN_INVALID)
        if await verify_password(request.new_password, user.password_hash):
            raise AppError(ErrorCode.NEW_PASSWORD_SAME_AS_CURRENT)
        new_hash = await hash_password(request.new_password)

        async with self._session.begin():
            now = utc_now()
            if not await self._reset_tokens.mark_used(reset_token.id, now):
                # Another request used or replaced the token while bcrypt was running.
                raise AppError(ErrorCode.RESET_TOKEN_USED)
            replaced = await self._users.replace_password(
                user.id,
                old_hash=user.password_hash,
                new_hash=new_hash,
                tokens_valid_after=now.replace(microsecond=0),
            )
            if not replaced:
                raise AppError(ErrorCode.RESET_TOKEN_INVALID)


def _check_usable(reset_token: PasswordResetToken) -> None:
    if reset_token.used_at is not None:
        raise AppError(ErrorCode.RESET_TOKEN_USED)
    if reset_token.expires_at <= utc_now():
        raise AppError(ErrorCode.RESET_TOKEN_EXPIRED)


def get_auth_service(
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> AuthService:
    return AuthService(session, settings)
