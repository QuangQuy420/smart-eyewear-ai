"""Admin endpoints. api-gateway checks the permissions (`order:manage`, `saga-settings:manage`);
this service trusts it."""
from datetime import date
from uuid import UUID

from fastapi import APIRouter

from app.routers.dependencies import ActingUserId, PageDep, ServicesDep, StatusFilter
from app.schemas.common import ApiResponse, PageResponse
from app.schemas.order import (
    AdminOrderSummaryResponse,
    OrderLogSummaryResponse,
    OrderResponse,
    OrderSagaLogResponse,
    OrderSummaryResponse,
    ReconciliationSettingsResponse,
    SagaLogDayResponse,
    UpdateOrderStatusRequest,
    UpdateReconciliationSettingsRequest,
)

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


@router.get("/orders")
async def list_orders(
    page: PageDep, services: ServicesDep, status: StatusFilter = None
) -> PageResponse[OrderSummaryResponse]:
    """Newest first."""
    orders, total = await services.orders.page(page, status=status)
    return PageResponse[OrderSummaryResponse].of(orders, total, page)


@router.get("/orders/summary")
async def orders_summary(services: ServicesDep) -> ApiResponse[AdminOrderSummaryResponse]:
    return ApiResponse[AdminOrderSummaryResponse].ok(await services.orders.summary())


@router.get("/orders/{order_id}")
async def get_order(order_id: UUID, services: ServicesDep) -> ApiResponse[OrderResponse]:
    return ApiResponse[OrderResponse].ok(await services.orders.get(order_id))


@router.patch("/orders/{order_id}/status")
async def update_order_status(
    order_id: UUID, admin_id: ActingUserId, body: UpdateOrderStatusRequest, services: ServicesDep
) -> ApiResponse[OrderResponse]:
    """Move an order one step further, or cancel it with the same effects as for the customer."""
    return ApiResponse[OrderResponse].ok(
        await services.orders.update_status(order_id, admin_id, body.status, body.note)
    )


@router.get("/saga-logs/days")
async def saga_log_days(page: PageDep, services: ServicesDep) -> PageResponse[SagaLogDayResponse]:
    """Vietnam days that have saga logs, newest first."""
    days, total = await services.saga_logs.days(page)
    return PageResponse[SagaLogDayResponse].of(days, total, page)


@router.get("/saga-logs/days/{date}")
async def saga_log_orders(
    date: date, page: PageDep, services: ServicesDep
) -> PageResponse[OrderLogSummaryResponse]:
    """Orders with saga logs on that day, the last active one first."""
    orders, total = await services.saga_logs.orders_of_day(date, page)
    return PageResponse[OrderLogSummaryResponse].of(orders, total, page)


@router.get("/saga-logs/orders/{order_id}")
async def order_saga_logs(
    order_id: UUID, page: PageDep, services: ServicesDep
) -> PageResponse[OrderSagaLogResponse]:
    """Saga logs of one order, oldest first."""
    logs, total = await services.saga_logs.of_order(order_id, page)
    return PageResponse[OrderSagaLogResponse].of(logs, total, page)


@router.get("/saga-settings")
async def get_saga_settings(services: ServicesDep) -> ApiResponse[ReconciliationSettingsResponse]:
    return ApiResponse[ReconciliationSettingsResponse].ok(await services.settings.get())


@router.put("/saga-settings")
async def update_saga_settings(
    admin_id: ActingUserId, body: UpdateReconciliationSettingsRequest, services: ServicesDep
) -> ApiResponse[ReconciliationSettingsResponse]:
    """The reconciliation job uses the new values from its next wake-up on."""
    return ApiResponse[ReconciliationSettingsResponse].ok(
        await services.settings.update(body, admin_id)
    )
