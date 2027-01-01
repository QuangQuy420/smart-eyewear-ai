"""Giving roles to users and taking them away."""
import uuid

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, ErrorCode
from app.db.models import User, UserStatus
from app.db.session import get_db_session
from app.repositories.role_repository import RoleRepository
from app.repositories.user_repository import UserRepository
from app.schemas.user import UserDto
from app.services.role_service import ADMIN_ROLE


class UserRoleService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._users = UserRepository(session)
        self._roles = RoleRepository(session)

    async def assign_role(
        self, caller_id: uuid.UUID, user_id: uuid.UUID, role_id: uuid.UUID
    ) -> UserDto:
        """The caller must hold every permission of the role, or they could give themselves (or a
        friend) more rights than they have."""
        async with self._session.begin():
            await self._require_user(user_id)
            role = await self._roles.get(role_id)
            if role is None:
                raise AppError(ErrorCode.ROLE_NOT_FOUND)
            held = await self._users.list_permission_codes(caller_id)
            if not {permission.code for permission in role.permissions}.issubset(held):
                raise AppError(ErrorCode.ROLE_EXCEEDS_CALLER_PERMISSIONS)

            await self._users.add_role(user_id, role_id)
            return UserDto.from_user(await self._require_user(user_id))

    async def remove_role(self, user_id: uuid.UUID, role_id: uuid.UUID) -> UserDto:
        async with self._session.begin():
            # The lock makes concurrent removals of one role run one after another. Without it, two
            # requests could each see the other administrator and remove both.
            role = await self._roles.get_for_update(role_id)
            if role is None:
                raise AppError(ErrorCode.ROLE_NOT_FOUND)
            user = await self._require_user(user_id)
            if not await self._users.has_role(user_id, role_id):
                raise AppError(ErrorCode.USER_ROLE_NOT_ASSIGNED)
            if (
                role.name == ADMIN_ROLE
                and user.status == UserStatus.ACTIVE
                and await self._users.count_active_with_role(role_id) <= 1
            ):
                raise AppError(ErrorCode.LAST_ADMIN)

            await self._users.remove_role(user_id, role_id)
            return UserDto.from_user(await self._require_user(user_id))

    async def _require_user(self, user_id: uuid.UUID) -> User:
        user = await self._users.get(user_id)
        if user is None:
            raise AppError(ErrorCode.USER_NOT_FOUND)
        return user


def get_user_role_service(session: AsyncSession = Depends(get_db_session)) -> UserRoleService:
    return UserRoleService(session)
