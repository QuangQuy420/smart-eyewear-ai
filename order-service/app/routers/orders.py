"""Orders of a user. api-gateway takes the user id from the verified token."""
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, Response, status

from app.routers.dependencies import PageDep, ServicesDep, StatusFilter
from app.schemas.common import ApiResponse, PageResponse
from app.schemas.order import (
    CancelOrderRequest,
    CheckoutRequest,
    CheckoutResponse,
    OrderResponse,
    OrderSummaryResponse,
)

router = APIRouter(prefix="/api/v1/users/{user_id}", tags=["orders"])


@router.post("/checkout", status_code=status.HTTP_201_CREATED)
async def checkout(
    user_id: UUID,
    body: CheckoutRequest,
    response: Response,
    services: ServicesDep,
    idempotency_key: Annotated[str | None, Header()] = None,
) -> ApiResponse[CheckoutResponse]:
    """Create a PENDING order from selected cart items; stock and payment follow in the background.

    409 `CART_CHANGED` when a price or the availability is not what the user saw. A repeated
    `Idempotency-Key` returns the first response with `Idempotent-Replayed: true`.
    """
    result = await services.checkout.checkout(user_id, idempotency_key, body)
    if result.replayed:
        response.headers["Idempotent-Replayed"] = "true"
    return ApiResponse[CheckoutResponse].ok(result.response)


@router.get("/orders")
async def list_orders(
    user_id: UUID, page: PageDep, services: ServicesDep, status: StatusFilter = None
) -> PageResponse[OrderSummaryResponse]:
    """Newest first."""
    orders, total = await services.orders.page(page, user_id=user_id, status=status)
    return PageResponse[OrderSummaryResponse].of(orders, total, page)


@router.get("/orders/{order_id}")
async def get_order(
    user_id: UUID, order_id: UUID, services: ServicesDep
) -> ApiResponse[OrderResponse]:
    return ApiResponse[OrderResponse].ok(await services.orders.get(order_id, user_id=user_id))


@router.post("/orders/{order_id}/cancel")
async def cancel_order(
    user_id: UUID, order_id: UUID, body: CancelOrderRequest, services: ServicesDep
) -> ApiResponse[OrderResponse]:
    """Possible until the shop starts to process the order. A paid order is refunded."""
    return ApiResponse[OrderResponse].ok(
        await services.orders.cancel(order_id, user_id, body.reason)
    )
