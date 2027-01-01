"""Profile and password of the caller, and the list of users for administrators."""
import uuid

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, ErrorCode
from app.core.security import hash_password, verify_password
from app.core.text import blank_to_none, collapse_spaces
from app.db.models import User, utc_now
from app.db.session import get_db_session
from app.repositories.user_repository import UserRepository
from app.schemas.user import ChangePasswordRequest, ProfileDto, UpdateProfileRequest, UserDto


class UserService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._users = UserRepository(session)

    async def list_users(self, offset: int, limit: int) -> tuple[list[UserDto], int]:
        async with self._session.begin():
            users, total = await self._users.list_page(offset, limit)
        return [UserDto.from_user(user) for user in users], total

    async def get_profile(self, user_id: uuid.UUID) -> ProfileDto:
        async with self._session.begin():
            user = await self._get_with_profile(user_id)
            return await self._to_profile_dto(user)

    async def update_profile(
        self, user_id: uuid.UUID, request: UpdateProfileRequest
    ) -> ProfileDto:
        async with self._session.begin():
            user = await self._get_with_profile(user_id)
            profile = user.profile
            if request.full_name and request.full_name.strip():
                profile.full_name = collapse_spaces(request.full_name)
            if request.phone is not None:
                profile.phone = blank_to_none(request.phone)
            if request.avatar_url is not None:
                profile.avatar_url = blank_to_none(request.avatar_url)
            if request.address is not None:
                profile.address = blank_to_none(request.address)
            if request.date_of_birth is not None:
                profile.date_of_birth = request.date_of_birth
            return await self._to_profile_dto(user)

    async def change_password(self, user_id: uuid.UUID, request: ChangePasswordRequest) -> None:
        """Revokes every token issued before now, the caller's own included."""
        async with self._session.begin():
            old_hash = await self._users.get_password_hash(user_id)
        if old_hash is None:
            raise AppError(ErrorCode.USER_NOT_FOUND)

        # Outside a transaction: bcrypt is slow and must not hold a connection.
        if not await verify_password(request.current_password, old_hash):
            raise AppError(ErrorCode.CURRENT_PASSWORD_INCORRECT)
        if request.new_password == request.current_password:
            raise AppError(ErrorCode.NEW_PASSWORD_SAME_AS_CURRENT)
        new_hash = await hash_password(request.new_password)

        async with self._session.begin():
            replaced = await self._users.replace_password(
                user_id,
                old_hash=old_hash,
                new_hash=new_hash,
                tokens_valid_after=utc_now().replace(microsecond=0),
            )
        if not replaced:
            # Another request changed the password while bcrypt was running.
            raise AppError(ErrorCode.CURRENT_PASSWORD_INCORRECT)

    async def _get_with_profile(self, user_id: uuid.UUID) -> User:
        user = await self._users.get(user_id)
        if user is None:
            raise AppError(ErrorCode.USER_NOT_FOUND)
        if user.profile is None:
            raise AppError(ErrorCode.PROFILE_NOT_FOUND)
        return user

    async def _to_profile_dto(self, user: User) -> ProfileDto:
        profile = user.profile
        return ProfileDto(
            user_id=user.id,
            email=user.email,
            username=user.username,
            roles=[role.name for role in user.roles],
            permissions=await self._users.list_permission_codes(user.id),
            status=user.status,
            full_name=profile.full_name,
            phone=profile.phone,
            avatar_url=profile.avatar_url,
            address=profile.address,
            date_of_birth=profile.date_of_birth,
        )


def get_user_service(session: AsyncSession = Depends(get_db_session)) -> UserService:
    return UserService(session)
