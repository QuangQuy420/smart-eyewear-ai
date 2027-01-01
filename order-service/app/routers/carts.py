"""Cart of a user. api-gateway takes the user id from the verified token."""
from uuid import UUID

from fastapi import APIRouter, status

from app.routers.dependencies import ServicesDep
from app.schemas.cart import (
    AddCartItemRequest,
    CartRefreshResponse,
    CartResponse,
    UpdateCartItemRequest,
)
from app.schemas.common import ApiResponse

router = APIRouter(prefix="/api/v1/carts/{user_id}", tags=["carts"])


@router.get("")
async def get_cart(user_id: UUID, services: ServicesDep) -> ApiResponse[CartResponse]:
    """An empty cart when the user has none."""
    return ApiResponse[CartResponse].ok(await services.carts.get(user_id))


@router.post("/refresh")
async def refresh_cart(user_id: UUID, services: ServicesDep) -> ApiResponse[CartRefreshResponse]:
    """Update prices and availability from product-service and report what changed."""
    return ApiResponse[CartRefreshResponse].ok(await services.carts.refresh(user_id))


@router.post("/items", status_code=status.HTTP_201_CREATED)
async def add_item(
    user_id: UUID, body: AddCartItemRequest, services: ServicesDep
) -> ApiResponse[CartResponse]:
    """Add a variant, or raise its quantity when it is in the cart already."""
    return ApiResponse[CartResponse].ok(await services.carts.add_item(user_id, body))


@router.put("/items/{variant_id}")
async def update_item(
    user_id: UUID, variant_id: UUID, body: UpdateCartItemRequest, services: ServicesDep
) -> ApiResponse[CartResponse]:
    """Set the quantity of a variant."""
    return ApiResponse[CartResponse].ok(
        await services.carts.update_item(user_id, variant_id, body.quantity)
    )


@router.delete("/items/{variant_id}")
async def remove_item(
    user_id: UUID, variant_id: UUID, services: ServicesDep
) -> ApiResponse[CartResponse]:
    return ApiResponse[CartResponse].ok(await services.carts.remove_item(user_id, variant_id))


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
async def clear_cart(user_id: UUID, services: ServicesDep) -> None:
    await services.carts.clear(user_id)
