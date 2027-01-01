"""`/api/v1/addresses`: the caller's address book. An address of another user gives 404."""
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path

from app.core.i18n import t
from app.routers.dependencies import CurrentUserId, PageParams
from app.schemas.address import AddressDto, AddressRequest
from app.schemas.common import ApiResponse, ok, paginated
from app.services.address_service import AddressService, get_address_service

router = APIRouter(prefix="/api/v1/addresses", tags=["addresses"])

AddressId = Annotated[uuid.UUID, Path(alias="id")]


@router.get("")
async def list_addresses(
    user_id: CurrentUserId,
    page: PageParams,
    service: AddressService = Depends(get_address_service),
) -> ApiResponse[list[AddressDto]]:
    """The default address first, then newest first."""
    addresses, total = await service.list_addresses(user_id, page.offset, page.limit)
    return paginated(t("address.list"), addresses, total=total, page=page.page, limit=page.limit)


@router.post("")
async def create_address(
    user_id: CurrentUserId,
    body: AddressRequest,
    service: AddressService = Depends(get_address_service),
) -> ApiResponse[AddressDto]:
    """The first address always becomes the default. Answers 200, not 201."""
    return ok(t("address.create"), await service.create_address(user_id, body))


@router.put("/{id}")
async def update_address(
    user_id: CurrentUserId,
    address_id: AddressId,
    body: AddressRequest,
    service: AddressService = Depends(get_address_service),
) -> ApiResponse[AddressDto]:
    """The default address stays the default, even with `isDefault: false`."""
    return ok(t("address.update"), await service.update_address(user_id, address_id, body))


@router.delete("/{id}")
async def delete_address(
    user_id: CurrentUserId,
    address_id: AddressId,
    service: AddressService = Depends(get_address_service),
) -> ApiResponse[None]:
    """After the default is deleted, the newest remaining address becomes the default."""
    await service.delete_address(user_id, address_id)
    return ok(t("address.delete"))
