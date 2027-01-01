"""Builders and fakes shared by the tests."""
from datetime import timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from app.core.clock import utc_now
from app.core.errors import NotFoundError
from app.db.enums import OrderStatus, PaymentStatus
from app.db.models import Order, OrderItem, OrderSagaLog, OutboxEvent
from app.messaging.broker import PublishFailed
from app.schemas.product import Product

USER_ID = UUID("00000000-0000-4000-8000-000000000001")
ADMIN_ID = UUID("00000000-0000-4000-8000-000000000009")
PRODUCT_ID = UUID("00000000-0000-4000-8000-000000000101")
VARIANT_ID = UUID("00000000-0000-4000-8000-000000000111")


def make_product(
    product_id: UUID = PRODUCT_ID,
    variant_id: UUID = VARIANT_ID,
    *,
    price: Any = 1_000_000,
    extra_price: Any = 50_000,
    stock: int | None = 10,
    **fields: Any,
) -> Product:
    return Product.model_validate(
        {
            "id": product_id,
            "name": "Round frame",
            "basePrice": price,
            "status": "PUBLISHED",
            "variants": [
                {
                    "id": variant_id,
                    "color": "black",
                    "extraPrice": extra_price,
                    "skuVariant": "RF-1",
                    "stock": stock,
                }
            ],
            **fields,
        }
    )


def make_order(
    status: OrderStatus = OrderStatus.PENDING,
    payment_status: PaymentStatus = PaymentStatus.UNPAID,
    *,
    age: timedelta = timedelta(),
    **fields: Any,
) -> Order:
    """An order with one item, last changed `age` ago."""
    changed_at = utc_now() - age
    order_id = uuid4()
    return Order(
        **{
            "id": order_id,
            "order_code": f"ORD-{order_id.hex[:12]}",
            "user_id": USER_ID,
            "total_amount": Decimal(2_100_000),
            "status": status,
            "payment_status": payment_status,
            "payment_method": "CARD",
            "receiver_name": "An",
            "receiver_phone": "0912345678",
            "shipping_address": "1 Le Loi",
            "reconciliation_attempts": 0,
            "reconciliation_exhausted": False,
            "stock_release_pending": False,
            "created_at": changed_at,
            "updated_at": changed_at,
            "items": [
                OrderItem(
                    id=uuid4(),
                    product_id=PRODUCT_ID,
                    variant_id=VARIANT_ID,
                    product_name="Round frame",
                    unit_price=Decimal(1_050_000),
                    quantity=2,
                    subtotal=Decimal(2_100_000),
                )
            ],
            **fields,
        }
    )


class RecordingUnitOfWork:
    """Stands in for the database session and keeps what the saga writes."""

    def __init__(self) -> None:
        self.added: list[object] = []

    def add(self, instance: object) -> None:
        self.added.append(instance)

    @property
    def events(self) -> list[OutboxEvent]:
        return [item for item in self.added if isinstance(item, OutboxEvent)]

    @property
    def sent(self) -> list[str]:
        return [event.routing_key for event in self.events]

    @property
    def logs(self) -> list[OrderSagaLog]:
        return [item for item in self.added if isinstance(item, OrderSagaLog)]

    @property
    def stages(self) -> list[str]:
        return [log.stage.value for log in self.logs]


class FakeProducts:
    """Stands in for `ProductClient`. A missing product answers 404."""

    def __init__(self, *products: Product) -> None:
        self.products = {product.id: product for product in products}
        self.error: Exception | None = None

    async def get(self, product_id: UUID) -> Product:
        if self.error is not None:
            raise self.error
        if product_id not in self.products:
            raise NotFoundError("product.notFound", productId=str(product_id))
        return self.products[product_id]

    async def get_all(self, product_ids: Any) -> dict[UUID, Product | None]:
        if self.error is not None:
            raise self.error
        return {product_id: self.products.get(product_id) for product_id in product_ids}


class FakeBroker:
    """Stands in for `Broker`. Routing keys in `failing` are refused; "*" refuses everything."""

    def __init__(self, *failing: str) -> None:
        self.failing = set(failing)
        self.published: list[tuple[str, str, bytes, str]] = []

    async def wait_connected(self, timeout: float) -> bool:
        return "*" not in self.failing

    async def publish(
        self, exchange: str, routing_key: str, body: bytes, message_id: str, timeout: float
    ) -> None:
        if self.failing & {"*", routing_key}:
            raise PublishFailed("no broker")
        self.published.append((exchange, routing_key, body, message_id))
