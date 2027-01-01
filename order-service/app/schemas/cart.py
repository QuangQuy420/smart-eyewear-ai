from decimal import Decimal
from enum import StrEnum
from typing import Annotated
from uuid import UUID

from pydantic import Field

from app.schemas.common import CamelModel, LocalDateTime, Money

ItemQuantity = Annotated[int, Field(ge=1)]


class CartItemUnavailableReason(StrEnum):
    PRODUCT_UNAVAILABLE = "PRODUCT_UNAVAILABLE"
    VARIANT_REMOVED = "VARIANT_REMOVED"
    OUT_OF_STOCK = "OUT_OF_STOCK"
    INSUFFICIENT_STOCK = "INSUFFICIENT_STOCK"


class AddCartItemRequest(CamelModel):
    product_id: UUID
    variant_id: UUID
    quantity: ItemQuantity


class UpdateCartItemRequest(CamelModel):
    quantity: ItemQuantity


class CartItemResponse(CamelModel):
    product_id: UUID
    variant_id: UUID
    product_name: str | None
    sku_variant: str | None
    color: str | None
    color_hex: str | None
    size: str | None
    product_image_url: str | None
    base_price: Money
    extra_price: Money
    unit_price: Money
    quantity: int
    subtotal: Money
    available: bool
    unavailable_reason: CartItemUnavailableReason | None
    available_stock: int | None


class CartResponse(CamelModel):
    user_id: UUID
    items: list[CartItemResponse]
    # Totals count available items only.
    total_quantity: int
    total_amount: Money
    created_at: LocalDateTime
    updated_at: LocalDateTime


class CartRefreshResponse(CamelModel):
    cart: CartResponse
    # Variants whose price or availability changed during this refresh.
    changed_variant_ids: list[UUID]


class CartChangedItem(CamelModel):
    """One entry of `error.details` of a 409 `CART_CHANGED`."""

    product_id: UUID
    variant_id: UUID
    product_name: str | None
    cart_unit_price: Money | None
    current_unit_price: Money | None
    available: bool
    unavailable_reason: CartItemUnavailableReason | None


ExpectedPrice = Annotated[Decimal, Field(max_digits=30)]
