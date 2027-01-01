"""Access to `addresses`. Never commits; services own the transaction."""
import uuid

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Address

# The id breaks ties so that pages do not overlap.
_LIST_ORDER = (Address.is_default.desc(), Address.created_at.desc(), Address.id.desc())


class AddressRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add(self, address: Address) -> None:
        self._session.add(address)

    async def delete(self, address: Address) -> None:
        await self._session.delete(address)
        await self._session.flush()

    async def get(self, address_id: uuid.UUID, user_id: uuid.UUID) -> Address | None:
        return await self._session.scalar(
            select(Address).where(Address.id == address_id, Address.user_id == user_id)
        )

    async def get_first(self, user_id: uuid.UUID) -> Address | None:
        """The default address, or the newest one when there is no default."""
        return await self._session.scalar(
            select(Address).where(Address.user_id == user_id).order_by(*_LIST_ORDER).limit(1)
        )

    async def list_page(
        self, user_id: uuid.UUID, offset: int, limit: int
    ) -> tuple[list[Address], int]:
        total = await self._session.scalar(
            select(func.count()).select_from(Address).where(Address.user_id == user_id)
        )
        addresses = await self._session.scalars(
            select(Address)
            .where(Address.user_id == user_id)
            .order_by(*_LIST_ORDER)
            .offset(offset)
            .limit(limit)
        )
        return list(addresses), total or 0

    async def clear_default(self, user_id: uuid.UUID, *, except_id: uuid.UUID) -> None:
        await self._session.execute(
            update(Address)
            .where(Address.user_id == user_id, Address.is_default, Address.id != except_id)
            .values(is_default=False)
            .execution_options(synchronize_session=False)
        )
