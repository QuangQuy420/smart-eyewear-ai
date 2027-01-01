"""Access to `roles` and `permissions`. Never commits; services own the transaction."""
import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import Permission, Role


class RoleRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add(self, role: Role) -> None:
        self._session.add(role)

    async def delete(self, role: Role) -> None:
        await self._session.delete(role)

    async def get(self, role_id: uuid.UUID) -> Role | None:
        return await self._session.scalar(
            select(Role).where(Role.id == role_id).options(selectinload(Role.permissions))
        )

    async def get_for_update(self, role_id: uuid.UUID) -> Role | None:
        """Locks the role row until the transaction ends."""
        return await self._session.scalar(
            select(Role).where(Role.id == role_id).with_for_update()
        )

    async def get_by_name(self, name: str) -> Role | None:
        return await self._session.scalar(select(Role).where(Role.name == name))

    async def is_name_taken(self, name: str) -> bool:
        """Ignores case, unlike the unique constraint on the column."""
        found = await self._session.scalar(
            select(Role.id).where(func.lower(Role.name) == name.lower()).limit(1)
        )
        return found is not None

    async def list_page(self, offset: int, limit: int) -> tuple[list[Role], int]:
        total = await self._session.scalar(select(func.count()).select_from(Role))
        roles = await self._session.scalars(
            select(Role)
            .options(selectinload(Role.permissions))
            .order_by(Role.name)
            .offset(offset)
            .limit(limit)
        )
        return list(roles), total or 0

    async def list_permissions_page(
        self, offset: int, limit: int
    ) -> tuple[list[Permission], int]:
        total = await self._session.scalar(select(func.count()).select_from(Permission))
        permissions = await self._session.scalars(
            select(Permission).order_by(Permission.code).offset(offset).limit(limit)
        )
        return list(permissions), total or 0

    async def find_permissions(self, permission_ids: set[uuid.UUID]) -> list[Permission]:
        permissions = await self._session.scalars(
            select(Permission).where(Permission.id.in_(permission_ids)).order_by(Permission.code)
        )
        return list(permissions)
