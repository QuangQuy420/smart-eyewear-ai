"""Messages this service consumes."""
from typing import Any
from uuid import UUID

from app.schemas.common import CamelModel


class SagaReply(CamelModel):
    """Any reply of product-service or payment-service. Which optional fields are set depends on
    the routing key, see `infra/contracts/order-checkout-saga.md`."""

    order_id: UUID
    reason: str | None = None
    reason_code: str | None = None
    # Checked when it is used: a reason of an unexpected shape must not fail the whole reply.
    reason_params: Any = None
    payment_id: UUID | None = None
    transaction_code: str | None = None


class ProductChanged(CamelModel):
    product_id: UUID | None = None
