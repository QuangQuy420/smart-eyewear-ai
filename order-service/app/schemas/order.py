from datetime import date, datetime
from typing import Annotated
from uuid import UUID

from pydantic import Field, PlainSerializer

from app.db.enums import OrderStatus, PaymentStatus, SagaLogLevel, SagaLogStage, SagaParty
from app.schemas.cart import ExpectedPrice
from app.schemas.common import CamelModel, LocalDateTime, Money
from app.schemas.validation import NotBlank

Note = Annotated[str, Field(max_length=1000)]


class CheckoutRequest(CamelModel):
    receiver_name: Annotated[str, Field(max_length=150), NotBlank]
    receiver_phone: Annotated[str, NotBlank, Field(pattern=r"^(0|\+84)[0-9]{9,10}$")]
    shipping_address: Annotated[str, Field(max_length=500), NotBlank]
    note: Note | None = None
    payment_method: Annotated[str, Field(max_length=30), NotBlank]
    variant_ids: Annotated[list[UUID], Field(min_length=1)]
    # variantId -> unit price the user saw on the checkout page. The background cart sync can
    # change the cart in Redis, so this is the only reliable record of what the user agreed to
    # pay. A missing entry falls back to the price in the cart.
    expected_unit_prices: dict[UUID, ExpectedPrice | None] | None = None


class CheckoutResponse(CamelModel):
    order_id: UUID
    order_code: str
    total_amount: Money
    order_status: OrderStatus
    payment_id: UUID | None
    payment_status: PaymentStatus
    payment_url: str | None


class CancelOrderRequest(CamelModel):
    reason: Annotated[str, Field(max_length=1000), NotBlank]


class UpdateOrderStatusRequest(CamelModel):
    status: OrderStatus
    note: Note | None = None


class OrderSummaryResponse(CamelModel):
    id: UUID
    order_code: str
    total_amount: Money
    status: OrderStatus
    payment_method: str | None
    payment_status: PaymentStatus
    receiver_name: str
    receiver_phone: str
    created_at: LocalDateTime


class OrderItemResponse(CamelModel):
    id: UUID
    product_id: UUID
    variant_id: UUID
    product_name: str
    sku_variant: str | None
    color: str | None
    color_hex: str | None
    size: str | None
    product_image_url: str | None
    unit_price: Money
    quantity: int
    subtotal: Money


class OrderStatusHistoryResponse(CamelModel):
    id: UUID
    status: OrderStatus
    changed_by: UUID | None
    note: str | None
    changed_at: LocalDateTime


class OrderResponse(CamelModel):
    id: UUID
    order_code: str
    user_id: UUID
    total_amount: Money
    status: OrderStatus
    payment_id: UUID | None
    payment_method: str | None
    payment_status: PaymentStatus
    # Bank transfers only. In UTC with a `Z`, so the browser can count down in any time zone.
    payment_deadline: (
        Annotated[
            datetime,
            PlainSerializer(
                lambda value: value.isoformat().replace("+00:00", "Z"), return_type=str
            ),
        ]
        | None
    )
    receiver_name: str
    receiver_phone: str
    shipping_address: str
    note: str | None
    items: list[OrderItemResponse]
    status_histories: list[OrderStatusHistoryResponse]
    created_at: LocalDateTime
    updated_at: LocalDateTime


class AdminOrderSummaryResponse(CamelModel):
    total_orders: int
    # Only statuses that have orders.
    orders_by_status: dict[OrderStatus, int]


class PurchasedProductResponse(CamelModel):
    purchased: bool


class SagaLogDayResponse(CamelModel):
    date: date
    total_count: int
    has_warning: bool


class OrderLogSummaryResponse(CamelModel):
    order_id: UUID
    order_code: str
    entry_count: int
    worst_level: SagaLogLevel
    last_occurred_at: LocalDateTime


class OrderSagaLogResponse(CamelModel):
    stage: SagaLogStage
    level: SagaLogLevel
    message: str
    source_service: SagaParty
    target_service: SagaParty | None
    error_detail: str | None
    retry_count: int | None
    occurred_at: LocalDateTime


class ReconciliationSettingsResponse(CamelModel):
    interval_ms: int
    stuck_threshold_minutes: int
    max_attempts: int
    updated_at: LocalDateTime
    updated_by: UUID | None


class UpdateReconciliationSettingsRequest(CamelModel):
    interval_ms: Annotated[int, Field(ge=10_000, le=2_147_483_647)]
    stuck_threshold_minutes: Annotated[int, Field(ge=1, le=2_147_483_647)]
    max_attempts: Annotated[int, Field(ge=1, le=20)]
