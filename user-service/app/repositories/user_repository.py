"""Access to `users`, with their profile and roles. Never commits; services own the transaction."""
import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import Permission, User, UserStatus, role_permissions, user_roles


@dataclass(frozen=True)
class AccountState:
    status: UserStatus
    tokens_valid_after: datetime | None


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add(self, user: User) -> None:
        self._session.add(user)

    async def get(self, user_id: uuid.UUID) -> User | None:
        """The user with roles and profile, always as they are in the database now."""
        return await self._session.scalar(
            select(User)
            .where(User.id == user_id)
            .options(selectinload(User.roles), selectinload(User.profile))
            .execution_options(populate_existing=True)
        )

    async def exists(self, user_id: uuid.UUID) -> bool:
        return await self._session.scalar(select(User.id).where(User.id == user_id)) is not None

    async def find_by_login(self, identifier: str) -> User | None:
        # A username cannot contain "@" and an email must, so at most one row matches.
        return await self._session.scalar(
            select(User)
            .where(or_(User.email == identifier, User.username == identifier))
            .options(selectinload(User.roles))
        )

    async def find_id_by_email(self, email: str) -> uuid.UUID | None:
        return await self._session.scalar(select(User.id).where(User.email == email))

    async def find_id_by_username(self, username: str) -> uuid.UUID | None:
        return await self._session.scalar(select(User.id).where(User.username == username))

    async def list_page(self, offset: int, limit: int) -> tuple[list[User], int]:
        """Newest first; the id breaks ties so that pages do not overlap."""
        total = await self._session.scalar(select(func.count()).select_from(User))
        users = await self._session.scalars(
            select(User)
            .options(selectinload(User.roles))
            .order_by(User.created_at.desc(), User.id.desc())
            .offset(offset)
            .limit(limit)
        )
        return list(users), total or 0

    async def lock(self, user_id: uuid.UUID) -> bool:
        """Locks the user row until the transaction ends. False when there is no such user."""
        locked = await self._session.scalar(
            select(User.id).where(User.id == user_id).with_for_update(key_share=True)
        )
        return locked is not None

    async def get_password_hash(self, user_id: uuid.UUID) -> str | None:
        return await self._session.scalar(select(User.password_hash).where(User.id == user_id))

    async def replace_password(
        self, user_id: uuid.UUID, *, old_hash: str, new_hash: str, tokens_valid_after: datetime
    ) -> bool:
        """False when the password is no longer `old_hash` (changed by another request)."""
        result = await self._session.execute(
            update(User)
            .where(User.id == user_id, User.password_hash == old_hash)
            .values(password_hash=new_hash, tokens_valid_after=tokens_valid_after)
            .execution_options(synchronize_session=False)
        )
        return result.rowcount == 1

    async def get_account_state(self, user_id: uuid.UUID) -> AccountState | None:
        row = (
            await self._session.execute(
                select(User.status, User.tokens_valid_after).where(User.id == user_id)
            )
        ).one_or_none()
        return AccountState(row.status, row.tokens_valid_after) if row else None

    async def list_permission_codes(self, user_id: uuid.UUID) -> list[str]:
        codes = await self._session.scalars(
            select(Permission.code)
            .distinct()
            .join(role_permissions, role_permissions.c.permission_id == Permission.id)
            .join(user_roles, user_roles.c.role_id == role_permissions.c.role_id)
            .where(user_roles.c.user_id == user_id)
            .order_by(Permission.code)
        )
        return list(codes)

    async def has_role(self, user_id: uuid.UUID, role_id: uuid.UUID) -> bool:
        found = await self._session.scalar(
            select(user_roles.c.role_id).where(
                user_roles.c.user_id == user_id, user_roles.c.role_id == role_id
            )
        )
        return found is not None

    async def add_role(self, user_id: uuid.UUID, role_id: uuid.UUID) -> None:
        """Does nothing when the user already has the role."""
        await self._session.execute(
            insert(user_roles).values(user_id=user_id, role_id=role_id).on_conflict_do_nothing()
        )

    async def remove_role(self, user_id: uuid.UUID, role_id: uuid.UUID) -> None:
        await self._session.execute(
            delete(user_roles).where(
                user_roles.c.user_id == user_id, user_roles.c.role_id == role_id
            )
        )

    async def is_role_in_use(self, role_id: uuid.UUID) -> bool:
        found = await self._session.scalar(
            select(user_roles.c.role_id).where(user_roles.c.role_id == role_id).limit(1)
        )
        return found is not None

    async def count_active_with_role(self, role_id: uuid.UUID) -> int:
        count = await self._session.scalar(
            select(func.count())
            .select_from(User)
            .join(user_roles, user_roles.c.user_id == User.id)
            .where(user_roles.c.role_id == role_id, User.status == UserStatus.ACTIVE)
        )
        return count or 0
