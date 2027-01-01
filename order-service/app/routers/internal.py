"""Service-to-service endpoints, protected by `X-Internal-Key`."""
from uuid import UUID

from fastapi import APIRouter, Depends

from app.core.internal_auth import require_internal_key
from app.routers.dependencies import ServicesDep
from app.schemas.common import ApiResponse
from app.schemas.order import PurchasedProductResponse

router = APIRouter(
    prefix="/internal/v1", tags=["internal"], dependencies=[Depends(require_internal_key)]
)


@router.get("/users/{user_id}/purchased-products/{product_id}")
async def has_purchased(
    user_id: UUID, product_id: UUID, services: ServicesDep
) -> ApiResponse[PurchasedProductResponse]:
    """Whether a paid order of the user has this product. product-service asks before it accepts a
    review."""
    return ApiResponse[PurchasedProductResponse].ok(
        PurchasedProductResponse(purchased=await services.orders.has_purchased(user_id, product_id))
    )
