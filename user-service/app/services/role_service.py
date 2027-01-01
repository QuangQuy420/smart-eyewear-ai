"""Roles and the fixed list of permissions."""
import uuid

from fastapi import Depends
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, ErrorCode
from app.core.text import blank_to_none
from app.db.models import Permission, Role
from app.db.session import get_db_session
from app.repositories.role_repository import RoleRepository
from app.repositories.user_repository import UserRepository
from app.schemas.role import PermissionDto, RoleDto, RoleRequest

ADMIN_ROLE = "ADMIN"
# The code looks these roles up by name.
_SYSTEM_ROLES = {ADMIN_ROLE, "CUSTOMER"}
# Without these on ADMIN, nobody could manage roles any more.
_ADMIN_REQUIRED_PERMISSIONS = {"role:manage", "user:manage-roles"}


class RoleService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._roles = RoleRepository(session)
        self._users = UserRepository(session)

    async def list_roles(self, offset: int, limit: int) -> tuple[list[RoleDto], int]:
        async with self._session.begin():
            roles, total = await self._roles.list_page(offset, limit)
        return [RoleDto.model_validate(role) for role in roles], total

    async def list_permissions(self, offset: int, limit: int) -> tuple[list[PermissionDto], int]:
        async with self._session.begin():
            permissions, total = await self._roles.list_permissions_page(offset, limit)
        return [PermissionDto.model_validate(permission) for permission in permissions], total

    async def create_role(self, caller_id: uuid.UUID, request: RoleRequest) -> RoleDto:
        name = request.name.strip()
        try:
            async with self._session.begin():
                if await self._roles.is_name_taken(name):
                    raise AppError(ErrorCode.ROLE_ALREADY_EXISTS)
                permissions = await self._find_permissions(request.permission_ids)
                await self._check_may_grant(caller_id, {item.code for item in permissions})
                role = Role(
                    name=name,
                    description=blank_to_none(request.description),
                    permissions=permissions,
                )
                self._roles.add(role)
        except IntegrityError as exc:
            raise AppError(ErrorCode.ROLE_ALREADY_EXISTS) from exc
        return RoleDto.model_validate(role)

    async def update_role(
        self, caller_id: uuid.UUID, role_id: uuid.UUID, request: RoleRequest
    ) -> RoleDto:
        name = request.name.strip()
        try:
            async with self._session.begin():
                role = await self._require_role(role_id)
                if name.lower() != role.name.lower() and await self._roles.is_name_taken(name):
                    raise AppError(ErrorCode.ROLE_ALREADY_EXISTS)
                if role.name in _SYSTEM_ROLES and name != role.name:
                    raise AppError(ErrorCode.SYSTEM_ROLE_PROTECTED)
                permissions = await self._find_permissions(request.permission_ids)
                codes = {permission.code for permission in permissions}
                if role.name == ADMIN_ROLE and not codes >= _ADMIN_REQUIRED_PERMISSIONS:
                    raise AppError(ErrorCode.ADMIN_ROLE_PERMISSIONS_REQUIRED)
                current = {permission.code for permission in role.permissions}
                await self._check_may_grant(caller_id, codes - current)

                role.name = name
                role.description = blank_to_none(request.description)
                role.permissions = permissions
        except IntegrityError as exc:
            raise AppError(ErrorCode.ROLE_ALREADY_EXISTS) from exc
        return RoleDto.model_validate(role)

    async def delete_role(self, role_id: uuid.UUID) -> None:
        try:
            async with self._session.begin():
                role = await self._require_role(role_id)
                if role.name in _SYSTEM_ROLES:
                    raise AppError(ErrorCode.SYSTEM_ROLE_PROTECTED)
                if await self._users.is_role_in_use(role_id):
                    raise AppError(ErrorCode.ROLE_IN_USE)
                await self._roles.delete(role)
        except IntegrityError as exc:
            # Assigned to a user after the check above.
            raise AppError(ErrorCode.ROLE_IN_USE) from exc

    async def _require_role(self, role_id: uuid.UUID) -> Role:
        role = await self._roles.get(role_id)
        if role is None:
            raise AppError(ErrorCode.ROLE_NOT_FOUND)
        return role

    async def _check_may_grant(self, caller_id: uuid.UUID, codes: set[str]) -> None:
        """Without this rule, the caller could add any permission to a role they hold themselves.
        Administrators are free to grant everything: a permission that was taken off ADMIN by
        mistake would otherwise have no holder left who could give it back."""
        if codes.issubset(await self._users.list_permission_codes(caller_id)):
            return
        admin_role = await self._roles.get_by_name(ADMIN_ROLE)
        if admin_role is None or not await self._users.has_role(caller_id, admin_role.id):
            raise AppError(ErrorCode.ROLE_EXCEEDS_CALLER_PERMISSIONS)

    async def _find_permissions(self, permission_ids: set[uuid.UUID]) -> list[Permission]:
        permissions = await self._roles.find_permissions(permission_ids)
        if len(permissions) != len(permission_ids):
            raise AppError(ErrorCode.PERMISSION_NOT_FOUND)
        return permissions


def get_role_service(session: AsyncSession = Depends(get_db_session)) -> RoleService:
    return RoleService(session)
