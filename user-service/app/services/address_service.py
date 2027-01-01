"""The caller's address book. A user who has addresses always has exactly one default.

Every change locks the user row first, so two requests of one user cannot both set a default.
"""
import uuid

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, ErrorCode
from app.core.text import collapse_spaces
from app.db.models import Address
from app.db.session import get_db_session
from app.repositories.address_repository import AddressRepository
from app.repositories.user_repository import UserRepository
from app.schemas.address import AddressDto, AddressRequest


class AddressService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._addresses = AddressRepository(session)
        self._users = UserRepository(session)

    async def list_addresses(
        self, user_id: uuid.UUID, offset: int, limit: int
    ) -> tuple[list[AddressDto], int]:
        async with self._session.begin():
            addresses, total = await self._addresses.list_page(user_id, offset, limit)
        return [AddressDto.model_validate(address) for address in addresses], total

    async def create_address(self, user_id: uuid.UUID, request: AddressRequest) -> AddressDto:
        """The first address becomes the default even when the request does not ask for it."""
        async with self._session.begin():
            if not await self._users.lock(user_id):
                raise AppError(ErrorCode.USER_NOT_FOUND)
            is_first = await self._addresses.get_first(user_id) is None
            address = Address(id=uuid.uuid4(), user_id=user_id)
            await self._apply(address, request, is_default=request.is_default or is_first)
            self._addresses.add(address)
        return AddressDto.model_validate(address)

    async def update_address(
        self, user_id: uuid.UUID, address_id: uuid.UUID, request: AddressRequest
    ) -> AddressDto:
        """The default address stays the default; only choosing another one changes that."""
        async with self._session.begin():
            address = await self._lock_and_get(user_id, address_id)
            await self._apply(
                address, request, is_default=request.is_default or address.is_default
            )
        return AddressDto.model_validate(address)

    async def delete_address(self, user_id: uuid.UUID, address_id: uuid.UUID) -> None:
        """After the default is deleted, the newest remaining address becomes the default."""
        async with self._session.begin():
            address = await self._lock_and_get(user_id, address_id)
            await self._addresses.delete(address)
            if address.is_default and (newest := await self._addresses.get_first(user_id)):
                newest.is_default = True

    async def _lock_and_get(self, user_id: uuid.UUID, address_id: uuid.UUID) -> Address:
        await self._users.lock(user_id)
        address = await self._addresses.get(address_id, user_id)
        if address is None:
            raise AppError(ErrorCode.ADDRESS_NOT_FOUND)
        return address

    async def _apply(self, address: Address, request: AddressRequest, *, is_default: bool) -> None:
        if is_default:
            await self._addresses.clear_default(address.user_id, except_id=address.id)
        address.receiver_name = collapse_spaces(request.receiver_name)
        address.receiver_phone = request.receiver_phone
        address.address = collapse_spaces(request.address)
        address.is_default = is_default


def get_address_service(session: AsyncSession = Depends(get_db_session)) -> AddressService:
    return AddressService(session)
